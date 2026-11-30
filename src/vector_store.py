"""
Vector Store Indexer for University RAG.
Uses ChromaDB with Persistent Client and default all-MiniLM-L6-v2 ONNX embeddings.
Indexes chunks from data/chunks/rag_chunks.jsonl and enables metadata-filtered search.
"""
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional

import chromadb

logger = logging.getLogger("VectorStore")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CHUNKS_FILE = PROJECT_ROOT / "data" / "chunks" / "rag_chunks.jsonl"
CHROMA_DIR = PROJECT_ROOT / "data" / "chroma_db"
COLLECTION_NAME = "panjab_university_rag"

def get_chroma_client(index_dir: Path = CHROMA_DIR) -> chromadb.PersistentClient:
    """Returns persistent ChromaDB client."""
    index_dir.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(index_dir))

def build_vector_index(
    force_rebuild: bool = False, *,
    chunks_file: Path = CHUNKS_FILE,
    index_dir: Path = CHROMA_DIR,
    reuse_dir: Optional[Path] = None,
):
    """
    Reads data/chunks/rag_chunks.jsonl and indexes into ChromaDB collection.
    """
    if not chunks_file.exists():
        logger.error(f"Chunks file missing at {chunks_file}. Run pipeline first.")
        return

    client = get_chroma_client(index_dir)

    if force_rebuild:
        try:
            client.delete_collection(COLLECTION_NAME)
            logger.info(f"Deleted existing collection '{COLLECTION_NAME}' for rebuild.")
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=COLLECTION_NAME,
        metadata={"description": "Panjab University & UIET RAG Knowledge Base"}
    )

    # Check if already populated
    current_count = collection.count()
    if current_count > 0 and not force_rebuild:
        logger.info(f"Collection '{COLLECTION_NAME}' already contains {current_count} vectors. Skipping re-indexing.")
        return collection

    logger.info(f"Indexing chunks from {chunks_file} into ChromaDB...")

    ids = []
    documents = []
    metadatas = []

    with open(chunks_file, "r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            chunk = json.loads(line)

            ids.append(chunk["chunk_id"])
            documents.append(chunk["text"])

            # ChromaDB metadata must be primitive types (str, int, float, bool)
            meta = {
                "doc_id": str(chunk.get("doc_id", "")),
                "source_url": str(chunk.get("source_url", "")),
                "title": str(chunk.get("title", "")),
                "category": str(chunk.get("category", "")),
                "academic_session": str(chunk.get("academic_session", "")),
                "authority_tier": str(chunk.get("authority_tier", "official_primary")),
                "is_stale": bool(chunk.get("is_stale", False)),
                "breadcrumb": str(chunk.get("breadcrumb", "")),
                "page": int(chunk.get("page", 0)),
                "content_hash": str(chunk.get("content_hash", "")),
                "token_estimate": int(chunk.get("token_estimate", 0)),
            }
            metadatas.append(meta)

    previous = None
    if reuse_dir is not None and (reuse_dir / "chroma.sqlite3").is_file():
        previous = get_chroma_client(reuse_dir).get_collection(COLLECTION_NAME)

    batch_size = 100
    reused = 0
    for i in range(0, len(ids), batch_size):
        batch_ids = ids[i:i+batch_size]
        batch_documents = documents[i:i+batch_size]
        batch_metadata = metadatas[i:i+batch_size]
        cached = {}
        if previous is not None:
            prior = previous.get(ids=batch_ids, include=["documents", "embeddings"])
            cached = dict(zip(prior["ids"], zip(prior["documents"], prior["embeddings"])))

        matches = [
            j for j, (chunk_id, document) in enumerate(zip(batch_ids, batch_documents))
            if chunk_id in cached and cached[chunk_id][0] == document
        ]
        if matches:
            collection.add(
                ids=[batch_ids[j] for j in matches],
                documents=[batch_documents[j] for j in matches],
                metadatas=[batch_metadata[j] for j in matches],
                embeddings=[cached[batch_ids[j]][1].tolist() for j in matches],
            )
            reused += len(matches)

        matched = set(matches)
        changed = [j for j in range(len(batch_ids)) if j not in matched]
        if changed:
            collection.add(
                ids=[batch_ids[j] for j in changed],
                documents=[batch_documents[j] for j in changed],
                metadatas=[batch_metadata[j] for j in changed],
            )

    if previous is not None:
        logger.info("Reused %s vectors with identical chunk IDs and text.", reused)
    logger.info(f"✓ Successfully indexed {collection.count()} vectors into '{COLLECTION_NAME}'.")
    return collection

def query_vector_store(
    query_text: str,
    top_k: int = 5,
    filter_category: Optional[str] = None,
    official_only: bool = False,
    *,
    index_dir: Path = CHROMA_DIR,
) -> Dict[str, Any]:
    """
    Performs vector similarity search with optional metadata filtering.
    """
    client = get_chroma_client(index_dir)
    collection = client.get_or_create_collection(COLLECTION_NAME)

    where_clause = {}
    conditions = []
    if official_only:
        conditions.append({"authority_tier": "official_primary"})
    if filter_category:
        conditions.append({"category": filter_category})

    if len(conditions) == 1:
        where_clause = conditions[0]
    elif len(conditions) > 1:
        where_clause = {"$and": conditions}

    results = collection.query(
        query_texts=[query_text],
        n_results=top_k,
        where=where_clause if where_clause else None
    )
    return results

if __name__ == "__main__":
    build_vector_index(force_rebuild=True)
