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
    answer = result.get("answer", "").translate(str.maketrans("‐‑‒–—−\u00a0\u202f", "------  "))
    for pattern in case["answer_patterns"]:
        if not re.search(pattern, answer, re.I | re.S):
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



def read_stream(lines) -> dict:
    result = {}
    citations = []
    for line in lines:
        if not line.startswith("data: "):
            continue
        event = json.loads(line[6:])
        if event.get("type") == "citations":
            citations = event.get("citations", [])
        elif event.get("type") == "done":
            result = event
    if not result:
        raise ValueError("Chat stream ended without a final answer.")
    return {**result, "citations": citations}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--cases", type=Path, default=PROJECT_ROOT / "evals" / "pu_heldout.jsonl")
    parser.add_argument("--stream", action="store_true", help="Check the widget’s streaming endpoint.")
    args = parser.parse_args()
    token = os.getenv("PU_EVAL_ACCESS_TOKEN")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    cases = [json.loads(line) for line in args.cases.read_text().splitlines() if line.strip()]
    passed = 0
    with httpx.Client(base_url=args.base_url, timeout=65, headers=headers) as client:
        for case in cases:
            try:
                payload = {"message": case["question"]}
                if args.stream:
                    with client.stream("POST", "/api/chat/stream", json=payload) as response:
                        response.raise_for_status()
                        result = read_stream(response.iter_lines())
                else:
                    response = client.post("/api/chat", json=payload)
                    response.raise_for_status()
                    result = response.json()
                errors = failures(case, result)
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
