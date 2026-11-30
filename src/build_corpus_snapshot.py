"""Build an isolated candidate index from collected PU text and the current baseline."""

import argparse
import hashlib
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from src.collect_corpus import ACCOUNT_HOSTS, CORPUS_DIR, PRIVATE_PATH
from src.config import CHUNKS_FILE, PROJECT_ROOT
from src.corpus_extract import extract_document
from src.processors.chunker import hierarchical_chunk_markdown
from src.vector_store import CHROMA_DIR, build_vector_index

AUTHORED_GUIDES = PROJECT_ROOT / "config" / "pu_authored_guides.json"
PAGE_NUMBER = re.compile(r"\bPage\s+(\d+)\b", re.IGNORECASE)


def source_identity(url: str) -> tuple:
    parts = urlsplit(url)
    return parts.hostname, unquote(parts.path).rstrip("/"), parts.query


def build_snapshot(
    corpus: Path, baseline: Path, *, build_vectors: bool = True, reuse_index: Path = CHROMA_DIR,
) -> Path:
    records = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    unique_documents = set()
    replaced_sources = set()
    new_chunks = []
    for record in records.values():
        if record["status"] != "extracted" or record["sha256"] in unique_documents:
            continue
        if record["publisher"] in ACCOUNT_HOSTS:
            continue
        url = record["source_url"]
        digest = record["sha256"]
        metadata = {
            "doc_id": "pu_" + digest[:20],
            "title": record["title"],
            "academic_session": record["academic_session"],
            "source_url": url,
            "publisher": record["publisher"],
            "source_format": record["format"],
            "category": record.get("category", "University Information"),
        }
        reviewed = PROJECT_ROOT / "config" / "pu_reviewed" / (digest + ".md")
        if reviewed.is_file():
            markdown = reviewed.read_text(encoding="utf-8")
        elif record["format"] == "html":
            _, markdown = extract_document((corpus / record["original"]).read_bytes(), "html", url)
        else:
            markdown = (corpus / record["markdown"]).read_text(encoding="utf-8")
            description = " ".join((record["title"], record["label"], markdown[:900]))
            if re.search(r"seat[ -]*matrix", description, re.I) and "| ---" not in markdown:
                continue
        chunks = hierarchical_chunk_markdown(markdown, metadata)
        if not chunks:
            continue
        for chunk in chunks:
            page = PAGE_NUMBER.search(chunk["breadcrumb"]) if record["format"] == "pdf" else None
            chunk["page"] = int(page.group(1)) if page else 0
            chunk["content_hash"] = digest
        new_chunks.extend(chunks)
        unique_documents.add(digest)
        replaced_sources.add(source_identity(url))

    if not new_chunks:
        raise SystemExit("No extracted documents are available for the candidate snapshot.")
    with baseline.open(encoding="utf-8") as stream:
        legacy = [json.loads(line) for line in stream if line.strip()]
    authored = set(json.loads(AUTHORED_GUIDES.read_text(encoding="utf-8")))
    retained = [
        chunk for chunk in legacy
        if chunk.get("doc_id") not in authored
        and not PRIVATE_PATH.search(chunk.get("doc_id", ""))
        and source_identity(chunk.get("source_url", "")) not in replaced_sources
    ]
    chunks = retained + new_chunks
    serialized = "".join(json.dumps(chunk, ensure_ascii=False, sort_keys=True) + "\n" for chunk in chunks)
    digest = hashlib.sha256(serialized.encode()).hexdigest()[:16]
    directory = corpus / "snapshots"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (digest if build_vectors else f"{digest}-text")
    if not target.exists():
        with TemporaryDirectory(dir=directory) as temp:
            staging = Path(temp) / "snapshot"
            staging.mkdir()
            chunk_file = staging / "rag_chunks.jsonl"
            chunk_file.write_text(serialized, encoding="utf-8")
            if build_vectors:
                collection = build_vector_index(chunks_file=chunk_file, index_dir=staging / "chroma", reuse_dir=reuse_index)
                if collection.count() != len(chunks):
                    raise RuntimeError("Candidate vector count does not match its chunk inventory.")
            (staging / "summary.json").write_text(json.dumps({
                "baseline_chunks": len(legacy), "retained_baseline_chunks": len(retained),
                "authored_baseline_chunks_excluded": sum(chunk.get("doc_id") in authored for chunk in legacy),
                "collected_documents": len(unique_documents), "collected_chunks": len(new_chunks),
                "total_chunks": len(chunks), "vectors_built": build_vectors,
            }, indent=2) + "\n", encoding="utf-8")
            staging.rename(target)
    return target


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, default=CORPUS_DIR)
    parser.add_argument("--baseline", type=Path, default=CHUNKS_FILE)
    parser.add_argument("--text-only", action="store_true")
    parser.add_argument("--reuse-index", type=Path, default=CHROMA_DIR)
    args = parser.parse_args()
    print(build_snapshot(args.corpus, args.baseline, build_vectors=not args.text_only, reuse_index=args.reuse_index))


if __name__ == "__main__":
    main()
