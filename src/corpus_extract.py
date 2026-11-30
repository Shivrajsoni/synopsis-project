"""Extract structured text from verified public corpus downloads."""

import re
from pathlib import PurePosixPath
from urllib.parse import unquote, urlsplit

import pymupdf
from bs4 import BeautifulSoup, UnicodeDammit

from src.extractors.html_extractor import extract_html_to_markdown
from src.extractors.pdf_extractor import extract_pdf_to_markdown

PAGE_HEADING = re.compile(r"^#{1,6}\s+Page\s+\d+\s*$", re.MULTILINE)


def extract_document(body: bytes, kind: str, url: str) -> tuple[str, str]:
    """Return the title and Markdown, or raise ValueError for quarantine."""
    if kind == "html":
        html = UnicodeDammit(body, is_html=True).unicode_markup or ""
        doc = extract_html_to_markdown(html, url)
        if not doc["is_valid"]:
            raise ValueError("HTML extraction produced no readable public page content")
        markdown = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", doc["markdown"])
        markdown = re.sub(
            r"(?m)^[ \t]*\*\*([^*\n]{3,120}?)\s*:\s*\*\*[ \t]*$", r"## \1", markdown
        )
        # A heading with only a link still carries evidence even without a section body.
        markdown = re.sub(
            r"(?m)^#{1,6} +(?:\*\*)?(\[[^\n]+\]\([^\n]+\))(?:\*\*)?[ \t]*$", r"\1", markdown
        )
        markdown = re.sub(r"(?m)^(?:Powered By EmbedPress|-->)[ \t]*$", "", markdown)
        # PU entrance portals place the expanded exam name in a separate masthead.
        masthead = BeautifulSoup(html, "html.parser").select_one("#header-wrapper h1 + p + center")
        if masthead:
            heading = masthead.get_text(" ", strip=True)
            if heading and heading.casefold() not in markdown.casefold():
                markdown = f"# {doc['title']}\n\n{heading}\n\n{markdown}"
        return doc["title"], markdown

    if kind != "pdf":
        raise ValueError(f"Unsupported text document format: {kind}")

    # Validate the container before the extractors try text or table recovery.
    try:
        with pymupdf.open(stream=body, filetype="pdf") as pdf:
            if not pdf.is_pdf:
                raise ValueError("Response was not a readable PDF")
            if pdf.needs_pass:
                raise ValueError("PDF is password-protected")
            title = ((pdf.metadata or {}).get("title") or "").removeprefix("Microsoft Word - ").strip()
    except (pymupdf.FileDataError, pymupdf.EmptyFileError) as exc:
        raise ValueError("Response was not a readable PDF") from exc

    # The shared extractor preserves 1-based page headings and detected tables.
    extracted = extract_pdf_to_markdown(body)
    if extracted["extractor"] == "failed":
        raise ValueError("Response was not a readable PDF")
    markdown = extracted["markdown"]
    if not any(char.isalnum() for char in PAGE_HEADING.sub("", markdown)):
        raise ValueError("PDF has no readable text and requires OCR or manual review")
    if not title:
        path = unquote(urlsplit(url).path)
        title = PurePosixPath(path).stem or "Panjab University PDF"
    return title, markdown
