"""
FastAPI Server for Panjab University & UIET RAG Chatbot.
Provides real-time SSE token streaming from Gemini,
metadata citations, knowledge base analytics, and static web UI hosting.
"""
import json
import sys
import time
from pathlib import Path
from typing import Any, AsyncGenerator, Dict, List, Optional

# Ensure project root is in sys.path so script can run directly as `python src/...`
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from src import gemini
from src.cache import SemanticCache
from src.config import PROCESSED_MD_DIR
from src.retriever import HybridRetriever
from src.router import classify_query
from src.vector_store import COLLECTION_NAME, get_chroma_client

STATIC_DIR = PROJECT_ROOT / "src" / "static"

retriever = HybridRetriever()
cache = SemanticCache()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # On startup: clean slate or fresh reload
    cache.clear()
    yield
    # On shutdown (cutting connection / Ctrl+C / kill): clean cache
    cache.clear()

app = FastAPI(
    title="Panjab University RAG Chatbot API",
    description="Intelligent RAG assistant for PU & UIET admissions and campus life",
    version="2.0.0",
    lifespan=lifespan
)

# Enable CORS for external frontends or dev servers
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/api/cache/clear")
def clear_cache_endpoint():
    """Manual endpoint to clear cache at any time."""
    cache.clear()
    return {"status": "ok", "message": "Semantic cache reset successfully."}

class ChatRequest(BaseModel):
    message: str
    top_k: Optional[int] = 5

SYSTEM_PROMPT = """You are the official Panjab University & UIET Academic, Admissions, and Campus Life AI Assistant.
Answer the student's question accurately, thoroughly, and politely based ONLY on the provided Context.

Strict Reasoning Guidelines:
1. Grounding: Answer strictly using verified facts stated in the context. Do not invent fees, cutoffs, dates, or regulations.
2. Category Disambiguation: Carefully read section headers and breadcrumbs. Do NOT confuse special category rules (such as Sports Quota, Foreign National, or PwD) with General Admission or General Hostel allotment. If a requirement (like ground attendance or sports trials) applies only to sports quota candidates, explicitly state that it applies to sports category only, not general students.
3. Faculty & People: When asked about a professor, faculty member, or university official, provide their full designation, department, administrative responsibilities (such as TPO in-charge or Warden), research areas, and contact information if available in context.
4. Structure: Format lists, procedures, and tables cleanly using Markdown.
5. Department Roles & Co-ordinators: When asked about the coordinator or head of an academic department (such as UIET CSE Coordinator), identify the official Department Coordinator / Head of Department (HOD). Clearly distinguish this from the Training & Placement Cell (TPO) In-Charge.
6. Unknown Facts: If the specific answer is not found in the context, politely clarify what is known and advise the student to contact the official PU helpline: 1800-180-2065 or visit puchd.ac.in."""

def build_context(query: str, chunks: List[Dict[str, Any]]) -> str:
    documents = []
    for index, chunk in enumerate(chunks, 1):
        source = chunk["metadata"].get("source_url", "PU records")
        section = chunk["metadata"].get("breadcrumb", "")
        documents.append(f"[Document {index} | Source: {source} | Section: {section}]\n{chunk['text']}")
    return "Context:\n" + "\n\n".join(documents) + f"\n\nStudent question:\n{query}"


@app.get("/api/health")
def health_check():
    """Reports local configuration without sending a model request."""
    configured = bool(gemini.api_key())
    return {
        "status": "online" if configured else "degraded",
        "provider": "gemini",
        "model": gemini.model_name(),
        "api_key_configured": configured,
    }


@app.get("/api/stats")
def get_stats():
    """Returns vector database analytics, cache stats, and document counts."""
    try:
        client = get_chroma_client()
        col = client.get_collection(COLLECTION_NAME)
        vector_count = col.count()
    except Exception:
        vector_count = None

    doc_count = sum(1 for _ in PROCESSED_MD_DIR.glob("*.md"))
    chunks = retriever.chunks
    official_count = sum(chunk.get("authority_tier") == "official_primary" for chunk in chunks)

    return {
        "vector_count": vector_count,
        "processed_documents": doc_count,
        "active_model": gemini.model_name(),
        "embedding_model": "all-MiniLM-L6-v2 (ONNX)",
        "database": "ChromaDB (Persistent)",
        "retrieval_method": "Hybrid Reciprocal Rank Fusion (Dense + Sparse)",
        "cache_telemetry": cache.stats(),
        "official_authority_ratio": f"{official_count / len(chunks):.0%}" if chunks else None
    }

def prepare_chat(req: ChatRequest):
    route = classify_query(req.message)
    target_top_k = min(req.top_k or 5, route.top_k)

    chunks = retriever.retrieve(
        query=req.message,
        top_k=target_top_k,
        dynamic_prune=True,
        min_score_ratio=0.82
    )

    citations = []
    for c in chunks:
        meta = c.get("metadata", {})
        breadcrumb = meta.get("breadcrumb", "")
        specific_label = meta.get("title") or meta.get("source_name")
        if not specific_label or specific_label == "None" or "Document" in specific_label:
            specific_label = breadcrumb.split(" > ")[-1].strip() or meta.get("category", "Official Source")

        citations.append({
            "source_url": meta.get("source_url", "https://puchd.ac.in"),
            "title": specific_label,
            "category": meta.get("category"),
            "authority_tier": meta.get("authority_tier"),
            "breadcrumb": breadcrumb,
            "score": c.get("rrf_score")
        })

    payload = {
        "systemInstruction": {"parts": [{"text": f"{SYSTEM_PROMPT}\n{route.instruction}"}]},
        "contents": [{"role": "user", "parts": [{"text": build_context(req.message, chunks)}]}],
        "generationConfig": {"temperature": 0.1},
    }
    return route, chunks, citations, payload


def generation_fallback(chunks):
    if chunks:
        return "The model is unavailable. Here is a retrieved excerpt:\n\n" + chunks[0]["text"]
    return "The model is unavailable and no source excerpts were found."


@app.post("/api/chat")
def chat_sync(req: ChatRequest):
    """Synchronous chat endpoint with Semantic Cache, Dynamic Pruning, and Query Routing."""
    t0 = time.time()

    # 1. Strategy 2: Check Semantic Cache first (< 5ms)
    model = gemini.model_name()
    key = gemini.api_key()
    cached_hit = cache.get(req.message, model=model) if key else None
    if cached_hit:
        latency = round(time.time() - t0, 3)
        return {
            "answer": cached_hit["answer"],
            "citations": cached_hit["citations"],
            "latency_seconds": latency,
            "model": model,
            "cached": True,
            "cache_similarity": cached_hit.get("similarity"),
            "cached_query": cached_hit.get("cached_query")
        }

    route, chunks, citations, payload = prepare_chat(req)
    try:
        answer = gemini.generate_answer(payload, model, key)
    except (httpx.HTTPError, ValueError):
        answer = ""
    if answer:
        cache.set(req.message, answer, citations, model=model)
    else:
        answer = generation_fallback(chunks)

    latency = round(time.time() - t0, 2)
    return {
        "answer": answer,
        "citations": citations,
        "latency_seconds": latency,
        "model": model,
        "cached": False,
        "complexity": route.complexity
    }

@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    """
    Streaming chat endpoint using Server-Sent Events (SSE).
    Incorporates Semantic Cache, Dynamic Pruning, and Progressive Citations.
    """
    # 1. Strategy 2: Check Semantic Cache first
    model = gemini.model_name()
    key = gemini.api_key()
    cached_hit = await run_in_threadpool(cache.get, req.message, model=model) if key else None
    if cached_hit:
        async def cached_generator():
            yield f"data: {json.dumps({'type': 'citations', 'citations': cached_hit['citations'], 'cached': True})}\n\n"
            yield f"data: {json.dumps({'type': 'token', 'token': cached_hit['answer'], 'done': True, 'cached': True})}\n\n"
            yield f"data: {json.dumps({'type': 'done'})}\n\n"
        return StreamingResponse(cached_generator(), media_type="text/event-stream")

    route, chunks, citations, payload = await run_in_threadpool(prepare_chat, req)

    async def event_generator() -> AsyncGenerator[str, None]:
        # Strategy 3: Progressive Citation Dispatch (render in ~30ms)
        yield f"data: {json.dumps({'type': 'citations', 'citations': citations, 'complexity': route.complexity})}\n\n"

        collected_tokens = []
        try:
            if not key:
                raise ValueError("Missing Gemini API key")
            finish_reason = None
            async with httpx.AsyncClient(timeout=90.0) as client:
                async with client.stream(
                    "POST",
                    f"{gemini.API_ROOT}/models/{model}:streamGenerateContent",
                    params={"alt": "sse"},
                    headers={"x-goog-api-key": key},
                    json=payload,
                ) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        token, reason = gemini.answer_parts(json.loads(line[5:]))
                        finish_reason = reason or finish_reason
                        if token:
                            collected_tokens.append(token)
                            yield f"data: {json.dumps({'type': 'token', 'token': token, 'done': False})}\n\n"
            full_answer = "".join(collected_tokens).strip()
            if not full_answer or finish_reason not in {"STOP", "MAX_TOKENS"}:
                raise ValueError("Incomplete generation")
            if finish_reason == "STOP":
                await run_in_threadpool(cache.set, req.message, full_answer, citations, model=model)
        except (httpx.HTTPError, ValueError):
            fallback = "The model response was interrupted." if collected_tokens else generation_fallback(chunks)
            fallback = "\n\n" + fallback
            yield f"data: {json.dumps({'type': 'token', 'token': fallback, 'done': True})}\n\n"

        yield f"data: {json.dumps({'type': 'done'})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")

# Mount Static Files for Web UI
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

@app.get("/", response_class=HTMLResponse)
def serve_index():
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return HTMLResponse(content=index_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Frontend loading...</h1>")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.server:app", host="0.0.0.0", port=8000, reload=True)
