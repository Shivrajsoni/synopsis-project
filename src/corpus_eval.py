"""Evaluate PU retrieval against reviewed source and passage expectations."""

import argparse
import json
import re
from functools import partial
from pathlib import Path
from urllib.parse import unquote, urlsplit

from src.config import CHUNKS_FILE, PROJECT_ROOT
from src.evidence import is_usable_source
from src.processors.cleaner import normalize_unicode
from src.retriever import HybridRetriever
from src.router import classify_query

CASES_FILE = PROJECT_ROOT / "evals" / "pu_cases.jsonl"


def source_identity(url: str) -> tuple[str, str, str, str]:
    """Keep query parameters since PU uses them as document identifiers."""
    parsed = urlsplit(url)
    return (
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        unquote(parsed.path) or "/",
        parsed.query,
    )


def normalize_passage(text: str) -> str:
    visible = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    visible = visible.replace("*", "").replace("`", "")
    return " ".join(normalize_unicode(visible).casefold().split())


def evidence_matches(hit: dict, evidence: dict) -> bool:
    metadata = hit["metadata"]
    if source_identity(metadata.get("source_url", "")) != source_identity(evidence["url"]):
        return False
    expected_page = evidence.get("page")
    if expected_page and metadata.get("page") != expected_page and not re.search(
        r"\bpage\s+" + str(expected_page) + r"\b", metadata.get("breadcrumb", ""), re.I
    ):
        return False
    passage = normalize_passage(hit["text"])
    return all(
        re.search(rf"(?<!\w){re.escape(normalize_passage(marker))}(?!\w)", passage)
        for marker in evidence["markers"]
    )


def evaluate_cases(cases, search, top_k: int) -> tuple[int, int, float]:
    ranks = []
    for case in cases:
        if case["behavior"] != "answer":
            print(f"SKIP {case['id']} · {case['behavior']} requires answer evaluation")
            continue
        hits = search(case["question"], top_k=top_k)
        rank = next(
            (
                position
                for position, hit in enumerate(hits, 1)
                if evidence_matches(hit, case["evidence"])
            ),
            0,
        )
        ranks.append(rank)
        if rank:
            print(f"PASS {case['id']} · rank {rank}")
        else:
            candidates = ", ".join(
                f"{hit['chunk_id']} ({hit['metadata'].get('source_url') or 'missing source'})"
                for hit in hits
            )
            print(f"MISS {case['id']} · expected {case['evidence']['url']} · {candidates or 'no candidates'}")

    return sum(bool(rank) for rank in ranks), len(ranks), (
        sum(1 / rank for rank in ranks if rank) / len(ranks) if ranks else 0.0
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chunks", type=Path, default=CHUNKS_FILE)
    parser.add_argument("--cases", type=Path, default=CASES_FILE)
    parser.add_argument("--top-k", type=int, help="Result limit (default 3, or 5 in serving mode)")
    parser.add_argument("--hybrid", action="store_true", help="Use the app's existing Chroma collection")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--unpruned", action="store_true", help="Measure the fused ranking before context pruning")
    mode.add_argument("--serving", action="store_true", help="Apply the same per-query context limit as web chat")
    parser.add_argument("--index-dir", type=Path, help="Chroma directory matching --chunks for hybrid evaluation")
    args = parser.parse_args()
    if (args.unpruned or args.serving) and not args.hybrid:
        parser.error("--unpruned and --serving require --hybrid")
    top_k = args.top_k if args.top_k is not None else (5 if args.serving else 3)
    if top_k < 1:
        parser.error("--top-k must be positive")
    if not args.chunks.is_file() or not args.cases.is_file():
        parser.error("--chunks and --cases must point to existing JSONL files")
    if args.index_dir and (not args.hybrid or not (args.index_dir / "chroma.sqlite3").is_file()):
        parser.error("--index-dir requires --hybrid and a built Chroma index")
    if args.hybrid and not args.index_dir and args.chunks.resolve() != CHUNKS_FILE.resolve():
        parser.error("candidate hybrid evaluation requires its matching --index-dir")

    with args.cases.open(encoding="utf-8") as handle:
        cases = [json.loads(line) for line in handle if line.strip()]
    retriever = (HybridRetriever(args.chunks, index_dir=args.index_dir)
                 if args.index_dir else HybridRetriever(args.chunks))
    if args.serving:
        def search(query, top_k):
            return retriever.retrieve(
                query, top_k=min(top_k, classify_query(query).top_k), candidate_filter=is_usable_source,
            )

        label = "web context"
    elif args.hybrid:
        search = partial(retriever.retrieve, dynamic_prune=not args.unpruned)
        label = "hybrid before pruning" if args.unpruned else "hybrid after pruning"
    else:
        search = retriever._sparse_search
        label = "sparse"
    print(f"Corpus: {args.chunks} ({retriever.total_docs} chunks) · {label}")
    passed, total, mrr = evaluate_cases(cases, search, top_k)
    metric = f"Web context pass (request cap {top_k})" if args.serving else f"Pass@{top_k}"
    print(f"{metric}: {passed}/{total} · MRR: {mrr:.3f}")
    return 0 if total and passed == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
