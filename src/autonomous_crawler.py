"""
Autonomous Recursive Multi-Site Crawler for Panjab University & UIET Portals.
Crawls all PU subdomains and portals recursively:
- puchd.ac.in, uiet.puchd.ac.in, exams.puchd.ac.in, hostels.puchd.ac.in, payonline.puchd.ac.in,
  admissions.puchd.ac.in, cetug.puchd.ac.in, cetpg.puchd.ac.in, jacchd.admissions.nic.in, puleet.puchd.ac.in.
Tracks per-site status, processed documents, queued URLs, and completed count in terminal.
Extracts HTML content and downloads all relevant PDFs, generating clean Markdown and metadata.
"""
import json
import logging
import re
import ssl
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple
from urllib.parse import urljoin, urlparse

# Ensure project root is in sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from bs4 import BeautifulSoup

from src.config import CHUNKS_FILE, PROCESSED_MD_DIR, PROCESSED_META_DIR, RAW_HTML_DIR, RAW_PDF_DIR
from src.extractors.html_extractor import extract_html_to_markdown, is_blocked_or_poisoned
from src.extractors.pdf_extractor import extract_pdf_to_markdown
from src.processors.chunker import hierarchical_chunk_markdown
from src.processors.cleaner import compute_content_hash, is_content_poisoned
from src.vector_store import build_vector_index

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("AutonomousCrawler")

SSL_CONTEXT = ssl.create_default_context()
SSL_CONTEXT.check_hostname = False
SSL_CONTEXT.verify_mode = ssl.CERT_NONE

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/pdf,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "Connection": "close"
}

SEEDS = [
    {"url": "https://puchd.ac.in", "category": "PU_Main", "name": "PU Main Portal"},
    {"url": "https://uiet.puchd.ac.in", "category": "UIET_Main", "name": "UIET Portal"},
    {"url": "https://admissions.puchd.ac.in", "category": "Admissions_UG_PG", "name": "PU Admissions"},
    {"url": "https://exams.puchd.ac.in", "category": "Examinations", "name": "Exams & Results"},
    {"url": "https://hostels.puchd.ac.in", "category": "Hostels", "name": "Hostels & Residence"},
    {"url": "https://payonline.puchd.ac.in", "category": "Fee_Portals", "name": "Online Fee Desk"},
    {"url": "https://cetug.puchd.ac.in", "category": "Admissions_UG", "name": "CET UG Entrance"},
    {"url": "https://cetpg.puchd.ac.in", "category": "Admissions_PG", "name": "CET PG Entrance"},
    {"url": "https://puleet.puchd.ac.in", "category": "Lateral_Entry", "name": "PULEET Portal"},
    {"url": "https://pumeet.puchd.ac.in", "category": "Lateral_Entry", "name": "PUMEET Portal"},
    {"url": "https://sports.puchd.ac.in", "category": "Campus_Life", "name": "PU Sports Desk"},
    {"url": "https://library.puchd.ac.in", "category": "Campus_Life", "name": "PU Central Library"},
]

ALLOWED_DOMAINS = ["puchd.ac.in", "puexam.in", "admissions.nic.in"]

KEYWORD_RE = re.compile(
    r"(admission|prospectus|syllabus|scheme|fee|hostel|scholarship|placement|counselling|cutoff|seat|rule|notice|calendar|puleet|pumeet|cet|handbook|guideline|eligib|exam|result|datesheet|department|faculty|course)",
    re.IGNORECASE
)


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[-\s]+", "_", text)[:55]


def fetch_url(url: str, timeout: int = 12) -> Optional[Tuple[bytes, str]]:
    try:
        req = urllib.request.Request(url, headers=HEADERS)
        with urllib.request.urlopen(req, timeout=timeout, context=SSL_CONTEXT) as resp:
            content = resp.read()
            ct = resp.headers.get("Content-Type", "")
            return content, ct
    except Exception as e:
        logger.debug(f"Failed to fetch {url}: {e}")
        return None


def extract_internal_and_doc_links(html_text: str, base_url: str) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(html_text, "html.parser")
    discovered = []
    seen = set()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        link_text = a.get_text().strip()
        if not href or href.startswith("javascript:") or href.startswith("mailto:") or href.startswith("tel:"):
            continue

        abs_url = urljoin(base_url, href)
        clean_url = abs_url.split("#")[0]

        if clean_url in seen:
            continue
        seen.add(clean_url)

        domain = urlparse(clean_url).netloc.lower()
        if not any(d in domain for d in ALLOWED_DOMAINS):
            continue

        is_pdf = clean_url.lower().endswith(".pdf") or ".pdf?" in clean_url.lower()
        is_relevant = bool(KEYWORD_RE.search(clean_url) or KEYWORD_RE.search(link_text) or "page_id=" in clean_url)

        if is_pdf or is_relevant:
            discovered.append({
                "url": clean_url,
                "title": link_text if link_text else "University Document",
                "is_pdf": is_pdf
            })

    return discovered


class AutonomousCrawler:
    def __init__(self, max_total_docs: int = 60):
        self.max_total_docs = max_total_docs
        self.visited_urls: Set[str] = set()
        self.processed_count: int = 0
        self.site_status: Dict[str, Dict[str, int]] = defaultdict(lambda: {"processed": 0, "queued": 0, "failed": 0, "pdfs": 0})
        self.new_chunks: List[Dict[str, Any]] = []

    def get_site_key(self, url: str) -> str:
        netloc = urlparse(url).netloc.lower()
        return netloc if netloc else "pu_main"

    def print_terminal_dashboard(self, current_url: str, remaining_queue: int):
        print("\033[H\033[J", end="")  # Clear screen in terminal
        print("=" * 80)
        print("    PANJAB UNIVERSITY & UIET AUTONOMOUS RECURSIVE KNOWLEDGE HARVESTER    ")
        print("=" * 80)
        print(f"Overall Progress: {self.processed_count}/{self.max_total_docs} Documents Processed | Queue Depth: {remaining_queue}")
        print(f"Current Target  : {current_url[:75]}...")
        print("-" * 80)
        print(f"{'Target Portal / Subdomain':<35} | {'Processed':<10} | {'PDFs':<6} | {'Queued':<8} | {'Status'}")
        print("-" * 80)
        for site, stats in sorted(self.site_status.items()):
            status_str = "ACTIVE" if stats["queued"] > 0 else "COMPLETED"
            print(f"{site:<35} | {stats['processed']:<10} | {stats['pdfs']:<6} | {stats['queued']:<8} | {status_str}")
        print("=" * 80 + "\n")

    def run(self):
        queue: List[Dict[str, Any]] = []
        for s in SEEDS:
            site_key = self.get_site_key(s["url"])
            self.site_status[site_key]["queued"] += 1
            queue.append({
                "url": s["url"],
                "title": s["name"],
                "category": s["category"],
                "is_pdf": False,
                "depth": 0
            })

        while queue and self.processed_count < self.max_total_docs:
            item = queue.pop(0)
            url = item["url"]
            depth = item["depth"]
            site_key = self.get_site_key(url)

            if url in self.visited_urls:
                self.site_status[site_key]["queued"] = max(0, self.site_status[site_key]["queued"] - 1)
                continue
            self.visited_urls.add(url)
            self.site_status[site_key]["queued"] = max(0, self.site_status[site_key]["queued"] - 1)

            self.print_terminal_dashboard(url, len(queue))

            fetched = fetch_url(url)
            if not fetched:
                self.site_status[site_key]["failed"] += 1
                continue

            content_bytes, content_type = fetched
            is_pdf = item["is_pdf"] or content_bytes.startswith(b"%PDF") or "application/pdf" in content_type.lower()
            doc_slug = slugify(item["title"] if item["title"] else url)
            doc_id = f"{slugify(item['category'])}_{doc_slug}"

            markdown_content = ""
            extractor_info = {}

            try:
                if is_pdf:
                    self.site_status[site_key]["pdfs"] += 1
                    pdf_path = RAW_PDF_DIR / f"{doc_id}.pdf"
                    pdf_path.write_bytes(content_bytes)
                    ext = extract_pdf_to_markdown(pdf_path)
                    markdown_content = ext["markdown"]
                    extractor_info = {"extractor": ext.get("extractor"), "pages": ext.get("total_pages")}
                else:
                    html_text = content_bytes.decode("utf-8", errors="ignore")
                    html_path = RAW_HTML_DIR / f"{doc_id}.html"
                    html_path.write_text(html_text, encoding="utf-8")
                    ext = extract_html_to_markdown(html_text, url=url)
                    markdown_content = ext["markdown"]
                    extractor_info = {"extractor": ext.get("extractor_used"), "title": ext.get("title")}
            except Exception as e:
                logger.debug(f"Processing error on {url}: {e}")
                self.site_status[site_key]["failed"] += 1
                continue

            if not markdown_content or len(markdown_content.strip()) < 80:
                continue

            if is_content_poisoned(markdown_content) or is_blocked_or_poisoned(markdown_content):
                continue

            doc_meta = {
                "doc_id": doc_id,
                "source_name": item["title"],
                "source_url": url,
                "category": item["category"],
                "doc_type": "pdf" if is_pdf else "html",
                "academic_session": "2026-27",
                "content_hash": compute_content_hash(markdown_content),
                "extractor_info": extractor_info,
                "char_count": len(markdown_content)
            }

            md_file = PROCESSED_MD_DIR / f"{doc_id}.md"
            meta_file = PROCESSED_META_DIR / f"{doc_id}.json"
            frontmatter = (
                f"---\n"
                f"title: \"{item['title']}\"\n"
                f"source_url: \"{url}\"\n"
                f"category: \"{item['category']}\"\n"
                f"session: \"2026-27\"\n"
                f"---\n\n"
            )
            md_file.write_text(frontmatter + markdown_content, encoding="utf-8")
            meta_file.write_text(json.dumps(doc_meta, indent=2), encoding="utf-8")

            chunks = hierarchical_chunk_markdown(markdown_content, doc_meta)
            self.new_chunks.extend(chunks)
            self.processed_count += 1
            self.site_status[site_key]["processed"] += 1

            # Recursively crawl internal links and PDFs
            if not is_pdf and depth < 2:
                child_links = extract_internal_and_doc_links(content_bytes.decode("utf-8", errors="ignore"), base_url=url)
                for cl in child_links:
                    if cl["url"] not in self.visited_urls and len(queue) < 150:
                        child_site = self.get_site_key(cl["url"])
                        self.site_status[child_site]["queued"] += 1
                        queue.append({
                            "url": cl["url"],
                            "title": cl["title"],
                            "category": item["category"],
                            "is_pdf": cl["is_pdf"],
                            "depth": depth + 1
                        })

            time.sleep(0.1)

        print("\n\n✓ Recursive Multi-Site Extraction Completed!")
        print(f"Total Documents Harvested: {self.processed_count}")
        print(f"Total New Chunks Generated: {len(self.new_chunks)}")

        # Re-index chunks and ChromaDB
        if self.new_chunks:
            logger.info("Appending chunks to persistent storage and rebuilding vector index...")
            existing_ids = set()
            if CHUNKS_FILE.exists():
                with open(CHUNKS_FILE, "r", encoding="utf-8") as f:
                    for line in f:
                        if line.strip():
                            existing_ids.add(json.loads(line).get("chunk_id"))

            with open(CHUNKS_FILE, "a", encoding="utf-8") as f:
                for c in self.new_chunks:
                    if c["chunk_id"] not in existing_ids:
                        f.write(json.dumps(c, ensure_ascii=False) + "\n")
                        existing_ids.add(c["chunk_id"])

            logger.info("Rebuilding vector store...")
            build_vector_index(force_rebuild=True)
            logger.info("ChromaDB vector store successfully updated!")


if __name__ == "__main__":
    crawler = AutonomousCrawler(max_total_docs=45)
    crawler.run()
