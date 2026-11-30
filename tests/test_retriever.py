"""Tests for Hybrid Retriever (Dense + Sparse BM25 + RRF)."""
import json

import pytest

from src.retriever import HybridRetriever


@pytest.fixture
def retriever(tmp_path, monkeypatch):
    chunk = {
        "chunk_id": "placement-fixture",
        "text": "The UIET placements report lists the highest package.",
        "source_url": "https://uiet.puchd.ac.in/",
    }
    path = tmp_path / "chunks.jsonl"
    path.write_text(json.dumps(chunk) + "\n", encoding="utf-8")
    instance = HybridRetriever(path)
    monkeypatch.setattr(instance, "_dense_search", lambda *args, **kwargs: [])
    return instance


def test_hybrid_retriever_initialization(retriever):
    assert len(retriever.chunks) == 1
    assert len(retriever.doc_freqs) > 0
    assert retriever.total_docs == 1
    assert retriever.avg_doc_len > 0


def test_hybrid_retriever_query(retriever):
    hits = retriever.retrieve("UIET placements highest package", top_k=3)
    assert hits[0]["chunk_id"] == "placement-fixture"
    assert hits[0]["rrf_score"] > 0
