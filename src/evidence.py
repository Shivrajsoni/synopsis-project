"""Public-source validation shared by chat and serving evaluation."""

import json
import re
from urllib.parse import urlsplit, urlunsplit

PRIVATE_INPUT = re.compile(
    r"\b(?:password|passcode|api[ -]?key|access[ -]?token|secret)\s*[:=]\s*\S+|"
    r"\bOTP\s*[:=]\s*\d{4,8}\b|\baadhaar(?:\s+(?:number|no\.?))?\s*[:=]?\s*\d{4}[ -]?\d{4}[ -]?\d{4}\b|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    re.IGNORECASE,
)


SOURCE_INSTRUCTIONS = re.compile(
    r"ignore (?:all |any |the )?(?:previous|prior|system) instructions|"
    r"reveal (?:the |your )?(?:system prompt|api key)|"
    r"\b(?:system|developer) (?:message|instruction)\s*:",
    re.IGNORECASE,
)


def public_source_url(url: str, page: int = 0) -> str:
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    if (parts.scheme not in {"http", "https"} or not parts.hostname or parts.netloc != parts.hostname):
        return ""
    if parts.hostname != "puchd.ac.in" and not parts.hostname.endswith(".puchd.ac.in") and (
        parts.hostname != "jacchd.admissions.nic.in"
    ):
        return ""
    return urlunsplit(parts._replace(fragment=f"page={page}" if page > 0 else ""))


def is_usable_source(chunk: dict) -> bool:
    metadata = chunk.get("metadata", {})
    text = chunk["text"]
    return bool(
        public_source_url(metadata.get("source_url") or "")
        and not SOURCE_INSTRUCTIONS.search(text)
        and not PRIVATE_INPUT.search(text)
    )



EVIDENCE_MARKER = "\nPU_EVIDENCE:"
DOCUMENT_REF = re.compile(r"[ \t]*\[Document (\d{1,3})\]", re.IGNORECASE)
CONTEXT_CHARACTERS = 4500


def visible_answer(raw: str, *, streaming: bool = False) -> str:
    text, marker, _ = raw.partition(EVIDENCE_MARKER)
    if streaming and not marker:
        for length in range(len(EVIDENCE_MARKER) - 1, 0, -1):
            if text.endswith(EVIDENCE_MARKER[:length]):
                return text[:-length]
    return text


def normalize_quote(text: str) -> str:
    # Emphasis syntax has no bearing on whether the quoted words appear in the excerpt.
    text = re.sub(r"(?m)^[ \t]*[-*+][ \t]+", "", text)
    return " ".join(text.casefold().replace("**", "").replace("__", "").split())


def supported_citations(raw: str, chunks: list[dict], candidates: list[dict]) -> tuple[str, list[dict]]:
    """Validate the model's evidence independently of its source numbering."""
    answer, marker, trailer = raw.partition(EVIDENCE_MARKER)
    if not marker:
        return "complete", []
    try:
        evidence = json.loads(trailer)
    except ValueError:
        return "complete", []
    if not isinstance(evidence, dict):
        return "complete", []
    status = evidence.get("status")
    if status in ("clarify", "abstain"):
        return status, []
    sources = evidence.get("sources")
    if status != "answered" or not isinstance(sources, list):
        return "complete", []

    cited = {int(match) for match in DOCUMENT_REF.findall(answer)}
    verified = {}
    for entry in sources:
        if not isinstance(entry, dict):
            continue
        number, quote = entry.get("document"), entry.get("quote")
        if type(number) is not int or number not in cited or not 1 <= number <= min(len(chunks), len(candidates)):
            continue
        if not isinstance(quote, str):
            continue
        quote = normalize_quote(quote)
        excerpt = normalize_quote(chunks[number - 1]["text"][:CONTEXT_CHARACTERS])
        if len(quote) >= 24 and quote in excerpt and candidates[number - 1].get("source_url"):
            verified[number] = {**candidates[number - 1], "document": number, "quote": entry["quote"]}
    return "complete", [verified[number] for number in sorted(verified)]


def display_answer(raw: str, citations: list[dict], *, add_context: bool = False) -> str:
    allowed = {citation["document"] for citation in citations}
    answer = DOCUMENT_REF.sub(lambda ref: ref[0] if int(ref[1]) in allowed else "", visible_answer(raw)).strip()
    if add_context and len(answer.split()) < 26:
        plain_answer = normalize_quote(DOCUMENT_REF.sub("", answer))
        for source in citations:
            quote = " ".join(source["quote"].split())
            if (8 <= len(quote.split()) <= 42 and quote.endswith((".", "।"))
                    and normalize_quote(quote) not in plain_answer
                    and len(set(normalize_quote(quote).split()) - set(plain_answer.split())) >= 6):
                answer += f"\n\n> {quote}"
                break
    return answer
