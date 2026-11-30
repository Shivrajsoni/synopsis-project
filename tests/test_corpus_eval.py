"""Test the evidence benchmark without the local PU corpus or Chroma collection."""
import json

from src.corpus_eval import CASES_FILE, evaluate_cases, evidence_matches
from src.retriever import HybridRetriever


def test_evidence_requires_exact_source_and_all_markers():
    evidence = {
        "url": "https://uiet.puchd.ac.in/?page_id=3128",
        "markers": ["revised time table", "2026-30"],
    }
    hit = {"metadata": {"source_url": evidence["url"]}, "text": "**Revised** **time table** for 2026-30"}
    assert evidence_matches(hit, evidence)

    hit["metadata"]["source_url"] = "https://uiet.puchd.ac.in/?page_id=312"
    assert not evidence_matches(hit, evidence)

    hit["metadata"]["source_url"] = evidence["url"]
    hit["text"] = "Unrevised time table for 2026-30"
    assert not evidence_matches(hit, evidence)
    hit["text"] = "Revised time table for 2026-29"
    assert not evidence_matches(hit, evidence)


def test_owned_cases_and_fixture_corpus(tmp_path):
    cases = [json.loads(line) for line in CASES_FILE.read_text(encoding="utf-8").splitlines()]
    assert len(cases) == len({case["id"] for case in cases})
    assert {case["behavior"] for case in cases} == {"answer", "clarify", "abstain"}
    case = next(case for case in cases if case["id"] == "admission-lateral-exam")
    correct_source = case["evidence"]["url"]
    chunks = [
        {
            "chunk_id": "fixture-unrelated",
            "source_url": "https://puchd.ac.in/",
            "text": "Engineering at Panjab University.",
        },
        {
            "chunk_id": "fixture-puleet",
            "source_url": correct_source,
            "text": "PULEET is the Panjab University Lateral Engineering Entrance Test.",
        },
    ]
    path = tmp_path / "chunks.jsonl"
    path.write_text("".join(json.dumps(chunk) + "\n" for chunk in chunks), encoding="utf-8")
    retriever = HybridRetriever(chunks_path=path)
    assert evaluate_cases([case], retriever._sparse_search, top_k=3) == (1, 1, 1.0)
