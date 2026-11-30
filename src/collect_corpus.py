"""Collect public PU pages and their linked documents and images into a local corpus."""

import argparse
import hashlib
import json
import re
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from src.config import DATA_DIR, PROJECT_ROOT
from src.corpus_extract import extract_document

CORPUS_DIR = DATA_DIR / "corpus"
SEEDS_FILE = PROJECT_ROOT / "config" / "pu_sources.json"
USER_AGENT = "PUCorpusBot"
MAX_BYTES = 30 * 1024 * 1024
INDEPENDENT_HOSTS = {"jacchd.admissions.nic.in"}
ACCOUNT_HOSTS = {"pumail.puchd.ac.in", "campus.pu.ac.in"}
PRIVATE_PATH = re.compile(r"(?:^|[/_-])(login|logout|register|signin|password|admitcard|results?|merit[-_]?list|wp-admin)(?:[./_-]|$)", re.I)
DOCUMENTS = {".pdf", ".docx"}
IMAGES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg"}
OTHER_DOWNLOADS = {".zip", ".doc", ".xls", ".xlsx", ".ppt", ".pptx", ".mp4", ".mp3", ".css", ".js", ".xml", ".woff", ".ico", ".json", ".csv"}


def public_url(url: str, base: str = "") -> str | None:
    try:
        parts = urlsplit(urljoin(base, url.strip()))
    except ValueError:
        return None
    host = parts.hostname or ""
    if parts.scheme not in {"http", "https"} or not (
        host == "puchd.ac.in" or host.endswith(".puchd.ac.in") or host in INDEPENDENT_HOSTS
    ):
        return None
    if host in ACCOUNT_HOSTS or parts.netloc.lower() != host or PRIVATE_PATH.search(unquote(parts.path)):
        return None
    params = [(key, value) for key, value in parse_qsl(parts.query) if not key.lower().startswith(("utm_", "fbclid"))]
    if any(key.lower() in {"token", "session", "sessionid", "password", "rollno"} for key, _ in params):
        return None
    if PurePosixPath(parts.path.lower()).suffix in OTHER_DOWNLOADS:
        return None
    return urlunsplit((parts.scheme, host, quote(parts.path or "/", safe="/%:@!$&'()*+,;=-._~"), urlencode(sorted(params)), ""))


def discover_links(body: bytes, url: str) -> list[dict]:
    soup = BeautifulSoup(body, "html.parser")
    for element in soup.select("nav, header, footer, script, style"):
        element.decompose()
    links = {}
    for element in soup.select("a[href], iframe[src], embed[src], object[data], img[src], img[data-src]"):
        value = element.get("href") or element.get("data-src") or element.get("src") or element.get("data")
        target = public_url(value or "", url)
        if target and element.name in {"iframe", "embed", "object"}:
            attachment = dict(parse_qsl(urlsplit(target).query)).get("file")
            direct = public_url(attachment, target) if attachment else None
            if direct and PurePosixPath(urlsplit(direct).path.lower()).suffix in DOCUMENTS:
                target = direct
        if not target or target == url:
            continue
        suffix = PurePosixPath(urlsplit(target).path.lower()).suffix
        kind = "image" if suffix in IMAGES or element.name == "img" else "document" if suffix in DOCUMENTS else "page"
        label = (element.get("alt") or element.get("title") or element.get_text(" ", strip=True))[:200]
        if re.search(r"\b(merit list|list of candidates|shortlisted candidates|roll numbers?)\b", label, re.I):
            continue
        if kind == "image" and re.search(r"logo|favicon|icon|avatar|tracking|placeholder", urlsplit(target).path, re.I):
            continue
        links.setdefault(target, {"url": target, "kind": kind, "label": label})
    return list(links.values())


class PublicFetcher:
    def __init__(self, client: httpx.Client):
        self.client = client
        self.robots = {}
        self.next_request = {}

    def request(self, url: str, delay: float = 1.5) -> tuple[int, httpx.Headers, bytes]:
        host = urlsplit(url).hostname
        time.sleep(max(0, self.next_request.get(host, 0) - time.monotonic()))
        with self.client.stream("GET", url) as response:
            self.next_request[host] = time.monotonic() + delay
            if response.status_code != 200:
                return response.status_code, response.headers, b""
            body = bytearray()
            for piece in response.iter_bytes():
                if len(body) + len(piece) > MAX_BYTES:
                    raise ValueError("Response exceeds download size limit")
                body.extend(piece)
            return response.status_code, response.headers, bytes(body)

    def policy(self, url: str) -> RobotFileParser:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self.robots:
            parser = RobotFileParser(origin + "/robots.txt")
            try:
                robots_url = origin + "/robots.txt"
                status, headers, body = self.request(robots_url)
                if status in {301, 302, 307, 308} and headers.get("location"):
                    target = public_url(headers["location"], robots_url)
                    if target and urlsplit(target).path == "/robots.txt":
                        status, _, body = self.request(target)
                lines = body.decode("utf-8", errors="replace").splitlines()
                if status == 200 and not body.lstrip().startswith(b"<"):
                    parser.parse(lines)
                elif status in {404, 410}:
                    parser.parse([])
                else:
                    parser.disallow_all = True
            except (httpx.HTTPError, ValueError):
                parser.disallow_all = True
            self.robots[origin] = parser
        return self.robots[origin]

    def fetch(self, url: str) -> tuple[str, httpx.Headers, bytes]:
        for _ in range(6):
            robots = self.policy(url)
            if not robots.can_fetch(USER_AGENT, url):
                raise ValueError("robots.txt disallows the URL or could not be verified")
            rate = robots.request_rate(USER_AGENT)
            requests_delay = rate.seconds / rate.requests if rate and rate.requests else 0
            delay = max(1.5, robots.crawl_delay(USER_AGENT) or 0, requests_delay)
            status, headers, body = self.request(url, delay)
            if status in {301, 302, 303, 307, 308} and headers.get("location"):
                target = public_url(headers["location"], url)
                if not target:
                    raise ValueError("Redirect leaves the collection scope")
                url = target
                continue
            if status != 200:
                raise ValueError(f"HTTP {status}")
            return url, headers, body
        raise ValueError("Too many redirects")


def save_manifest(path: Path, records: dict) -> None:
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(path)


def collect_item(fetcher: PublicFetcher, item: dict, output: Path, known: dict) -> dict:
    url = item["url"]
    record = {**item, "last_checked": datetime.now(timezone.utc).isoformat()}
    try:
        effective, headers, body = fetcher.fetch(url)
        mime = headers.get("content-type", "").split(";", 1)[0].lower()
        suffix = PurePosixPath(urlsplit(effective).path.lower()).suffix
        if body.startswith(b"%PDF-"):
            kind, extension = "pdf", ".pdf"
        elif body.startswith(b"PK") and suffix == ".docx":
            kind, extension = "docx", ".docx"
        elif mime.startswith("image/"):
            kind, extension = "image", suffix if suffix in IMAGES else ".img"
        elif mime in {"text/html", "application/xhtml+xml"}:
            kind, extension = "html", ".html"
        else:
            raise ValueError(f"Unsupported content type: {mime or 'unknown'}")

        if kind == "html" and item["kind"] in {"document", "image"}:
            raise ValueError("Expected a file but received an HTML page")
        digest = hashlib.sha256(body).hexdigest()
        raw = Path("originals") / kind / (digest + extension)
        (output / raw).parent.mkdir(parents=True, exist_ok=True)
        if not (output / raw).exists():
            (output / raw).write_bytes(body)
        publisher = urlsplit(effective).hostname
        category = {
            "admissions": "Admissions", "puleet": "Admissions", "pumeet": "Admissions",
            "exams": "Examinations", "hostels": "Hostels", "library": "Library", "uiet": "UIET",
        }.get(publisher.split(".")[0], "University Information")
        record.update(source_url=effective, content_type=mime, format=kind, sha256=digest, original=str(raw),
                      publisher=publisher, category=category)
        if digest in known:
            record["duplicate_of"] = known[digest]
        if kind == "html":
            record["links"] = discover_links(body, effective)
        if kind == "image":
            record.update(status="image_archived")
        else:
            title, markdown = extract_document(body, kind, effective)
            file = Path("clean") / (digest + ".md")
            (output / file).parent.mkdir(parents=True, exist_ok=True)
            (output / file).write_text(markdown, encoding="utf-8")
            session = re.search(r"\b(20\d{2})\s*[-–/]\s*(20\d{2}|\d{2})\b", title + "\n" + markdown[:1800])
            record.update(status="extracted", title=title, markdown=str(file),
                          academic_session="-".join(session.groups()) if session else "")
    except (httpx.HTTPError, ValueError) as exc:
        record.update(status="needs_review" if "original" in record else "unavailable", reason=str(exc))
    return record


def crawl(seeds: list[str], output: Path, limit: int, depth: int, refresh: bool = False) -> None:
    output.mkdir(parents=True, exist_ok=True)
    path = output / "manifest.json"
    records = json.loads(path.read_text()) if path.is_file() else {}
    known = {record["sha256"]: url for url, record in records.items() if "sha256" in record}
    seed_items = []
    for seed in seeds:
        url = public_url(seed)
        if url:
            suffix = PurePosixPath(urlsplit(url).path.lower()).suffix
            kind = "document" if suffix in DOCUMENTS else "image" if suffix in IMAGES else "page"
            seed_items.append({"url": url, "kind": kind, "label": ""})
    queue = deque((item, 0, None) for item in seed_items)
    visited = set()
    attempts = 0

    with httpx.Client(headers={"User-Agent": USER_AGENT + "/1.0 (public campus information index)"}, timeout=12) as client:
        fetcher = PublicFetcher(client)
        while queue:
            item, level, parent = queue.popleft()
            url = item["url"]
            if url in visited:
                continue
            visited.add(url)
            previous = records.get(url)
            if previous is None or refresh:
                if attempts >= limit:
                    break
                record = collect_item(fetcher, item, output, known)
                record["discovered_on"] = parent
                if previous and previous.get("original") and record["status"] == "unavailable":
                    previous["refresh_error"] = {"last_checked": record["last_checked"], "reason": record["reason"]}
                    record = previous
                elif previous:
                    history = previous.get("previous_versions", [])
                    if previous.get("sha256") and previous.get("sha256") != record.get("sha256"):
                        history.append({key: value for key, value in previous.items() if key not in {"links", "previous_versions"}})
                    if history:
                        record["previous_versions"] = history
                records[url] = record
                if "sha256" in record:
                    known.setdefault(record["sha256"], url)
                save_manifest(path, records)
                attempts += 1
                print(f"{attempts}/{limit} {record['status']} {url}", flush=True)
            if level < depth:
                links = records[url].get("links", [])
                for link in sorted(links, key=lambda link: {"document": 0, "image": 1, "page": 2}[link["kind"]]):
                    queue.append((link, level + 1, url))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=Path, default=SEEDS_FILE)
    parser.add_argument("--output", type=Path, default=CORPUS_DIR)
    parser.add_argument("--limit", type=int, default=75)
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    if args.limit < 1 or args.depth < 0:
        parser.error("--limit must be positive and --depth must be non-negative")
    crawl(json.loads(args.seeds.read_text()), args.output, args.limit, args.depth, args.refresh)


if __name__ == "__main__":
    main()
