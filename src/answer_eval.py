"""Check answers and source metadata returned by a running PU Assistant."""

import argparse
import json
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import httpx

from src.config import PROJECT_ROOT
from src.corpus_eval import source_identity


def failures(case: dict, result: dict) -> list[str]:
    outcome = result.get("outcome")
    if case["behavior"] == "answer":
        expected_outcome = "complete"
    else:
        expected_outcome = case["behavior"]
    errors = [] if outcome == expected_outcome else [f"expected {expected_outcome}, got {outcome}"]
    for pattern in case["answer_patterns"]:
        if not re.search(pattern, result.get("answer", ""), re.I | re.S):
            errors.append(f"missing answer pattern {pattern!r}")
    if evidence := case.get("evidence"):
        page = evidence.get("page")
        matches = []
        for citation in result.get("citations", []):
            url = citation["source_url"]
            if source_identity(url) == source_identity(evidence["url"]):
                matches.append(not page or (
                    citation.get("page") == page
                    and parse_qs(urlsplit(url).fragment).get("page") == [str(page)]
                ))
        if not any(matches):
            errors.append("expected source or exact PDF page missing")
    elif result.get("citations"):
        errors.append("unexpected citations for clarification or abstention")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--cases", type=Path, default=PROJECT_ROOT / "evals" / "pu_heldout.jsonl")
    args = parser.parse_args()
    token = os.getenv("PU_EVAL_ACCESS_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    cases = [json.loads(line) for line in args.cases.read_text().splitlines() if line.strip()]
    passed = 0
    with httpx.Client(base_url=args.base_url, timeout=65, headers=headers) as client:
        for case in cases:
            try:
                response = client.post("/api/chat", json={"message": case["question"]})
                response.raise_for_status()
                errors = failures(case, response.json())
            except httpx.HTTPStatusError as exc:
                errors = [f"HTTP {exc.response.status_code}"]
            except (httpx.RequestError, ValueError) as exc:
                errors = [type(exc).__name__]
            if errors:
                print(f"MISS {case['id']} · {'; '.join(errors)}", flush=True)
            else:
                passed += 1
                print(f"PASS {case['id']}", flush=True)
    print(f"Answer checks: {passed}/{len(cases)}", flush=True)
    return int(passed != len(cases))


if __name__ == "__main__":
    raise SystemExit(main())
