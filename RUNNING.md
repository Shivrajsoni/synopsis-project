# Quickstart & Execution Guide: Panjab University RAG Assistant

This guide provides step-by-step instructions to set up, build, test, and run all components of the Panjab University & UIET RAG Assistant.

---

## 1. Environment Setup

### Prerequisites
- **Python**: Version `3.10` or `3.11` (Python 3.11 recommended).
- **Git**: Installed and configured.
- **Ollama (optional for local CLI queries)**: Download from [ollama.com](https://ollama.com).

### Step 1: Create and Activate Virtual Environment
```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate
```

### Step 2: Install Dependencies
```bash
# Install core runtime dependencies
pip install -r requirements.txt

# Install development & test dependencies
pip install -r requirements-dev.txt
```

### Step 3: Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Set `GEMINI_API_KEY` in the repository-root `.env` for web chat and the Gemini CLI. `GEMINI_MODEL` defaults to `gemini-3.6-flash`. Restart the server after changing the file. Keep the key in your local environment.

---

## 2. Knowledge Base & Vector Store Operations

The local corpus lives in `data/`, which Git ignores. A fresh checkout needs an approved corpus snapshot or a pipeline run before you can build the index.

### Index Chunks into ChromaDB
```bash
python -m src.vector_store
```
*Output*: `✓ Successfully indexed 660 vectors into 'panjab_university_rag'.`

### (Optional) Run Crawlers & Harvesters
To fetch live data from university portals:
```bash
# 1. Harvest expanded UIET pages & official handbooks
python src/deep_harvester.py

# 2. Extract full faculty profiles & fee schedules
python src/extract_full_faculty_and_institutes.py

# 3. Recursive multi-perspective deep crawler
python src/deep_crawler.py

# 4. Rebuild chunks and re-index vector store
python src/rebuild_all_chunks.py
```

### Preview Search Keywords Without Vector DB
To verify chunk keywords and breadcrumbs directly against `rag_chunks.jsonl`:
```bash
python src/search_preview.py "PULEET entrance test eligibility"
```

---

## 3. Running the Web Application & Server

The server provides a modern dark-mode single-page UI, Server-Sent Events (SSE) streaming, and REST APIs.

### Start the Server
```bash
python -m uvicorn src.server:app --host 0.0.0.0 --port 8000 --reload
```
Open your browser and navigate to:
```text
http://localhost:8000
```

### API Endpoints
- `GET /` — Web interface
- `GET /api/stats` — Vector and document counts
- `GET /api/health` — Gemini configuration status. A configured key still needs a chat request to verify provider access.
- `POST /api/chat` — Synchronous chat endpoint
- `POST /api/chat/stream` — SSE token streaming endpoint

---

## 4. Running CLI Query Sessions

The CLI engine (`src/rag_engine.py`) supports 4 switchable backends:

### Backend 1: Local Ollama (optional)
Ensure Ollama is running and has the model installed:
```bash
ollama run llama3.2:3b
```
Run query:
```bash
python -m src.rag_engine --backend ollama "What is the highest package in UIET placements?"
```

### Backend 2: Google Gemini Cloud
```bash
# Set GEMINI_API_KEY in the repository-root .env
python -m src.rag_engine --backend gemini "What are the eligibility criteria for EWS freeship?"
```

### Backend 3: Groq Cloud (Ultra-Fast Llama 3.3 70B)
```bash
export GROQ_API_KEY="your-groq-key"
python -m src.rag_engine --backend groq "How is admission conducted via JAC Chandigarh?"
```

### Backend 4: Deterministic Grounded Offline Mode (No LLM required)
Works 100% offline with zero external API calls:
```bash
python -m src.rag_engine --backend offline "What is Shraman Foundation scholarship at UIET?"
```

### Interactive CLI Shell
```bash
python -m src.rag_engine
```
Type your queries at the prompt. Type `exit` or `quit` to exit.

---

## 5. Testing & Quality Verification

### Run Linter (Ruff)
```bash
ruff check src tests
```

### Run Unit & Integration Tests (Pytest)
```bash
pytest -v
```

### Run RAG Retrieval Evaluation Benchmark
Evaluates Hit Rate @ K and Mean Reciprocal Rank (MRR) across real student queries:
```bash
python -m src.evaluator 3
```

## 6. Collect and validate a PU corpus snapshot

Run from the repository root with the virtual environment active. The collector starts from the tracked `config/pu_sources.json` inventory. It follows permitted PU links and redirects up to the requested depth. Each run has a request budget and resumes from the manifest. `--refresh` revisits discovered URLs in crawl order. Add exact document URLs to the seed list to prioritize them.

```bash
python -m src.collect_corpus --limit 90 --depth 2
python -m src.build_corpus_snapshot
```

| Location | Contents |
| --- | --- |
| `data/corpus/manifest.json` | URL, discovery page, timestamps, publisher, content hash, academic session when detected, extraction status, and prior versions |
| `data/corpus/originals/` | Content-addressed HTML, PDFs, documents, and images |
| `data/corpus/clean/` | Extracted Markdown with section headings and PDF page markers |
| `config/pu_reviewed/` | Manual Markdown corrections named by the original file’s SHA-256. A revised original requires a fresh review. |
| `data/corpus/snapshots/` | Independently built candidate chunk files, vectors, and counts |

Use the exact snapshot path printed by the build command in the following checks.

```bash
python -m src.corpus_eval --hybrid
python -m src.corpus_eval --hybrid --chunks SNAPSHOT/rag_chunks.jsonl --index-dir SNAPSHOT/chroma
```

The retrieval runner measures 16 evidence lookups and lists four clarification/abstention cases for future generation checks. Run hybrid evaluation with `--unpruned` to inspect ranking before the score cutoff, or `--serving` to apply web chat’s per-question context limit. These report whether a miss comes from the ranking or the passages actually shown to Gemini. Its nonzero exit means at least one required evidence passage missed the configured result window. Compare case-level outcomes as well as the overall score.

For a candidate preview, start a separate server using the candidate snapshot path.

```bash
PU_CORPUS_SNAPSHOT=SNAPSHOT python -m uvicorn src.server:app --host 127.0.0.1 --port 8001
```

Set `PU_CORPUS_SNAPSHOT` in `.env` and restart the normal server when the reviewed candidate is ready. Point the setting at the previous snapshot for rollback, or remove it to load the original index.

Archived images keep their source and discovery URLs. Scanned PDFs flagged for review and draft OCR output stay outside retrieval. Verify category headers, dates, and table cells against the original before supplying a corrected Markdown file.

## 7. Private saved chats

Set `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` in `.env` for a dedicated Supabase project. Apply the migration under `supabase/migrations`, then restart the server. Add the local demo origin and the deployed app origin under **Authentication → URL Configuration → Redirect URLs** for signup confirmation. The browser uses a publishable key and the signed-in user's token. Both conversation tables enforce ownership with database row-level security.

In the web UI, create an account or sign in, ask a question, and reopen the chat under **Chat History**. Signed-in chats retain complete answers and their citations. Follow-ups can use the three most recent completed turns for context. Feedback is optional and can be changed afterward. New Chat starts a separate conversation.

To see where the assistant needs work, run an aggregate query in the dedicated project's SQL Editor. The result includes latency, fallback counts, and student feedback without showing conversation text.

```sql
select
  model,
  count(*) as turns,
  count(*) filter (where outcome = 'fallback') as fallback_turns,
  count(*) filter (where feedback = -1) as needs_improvement_votes,
  count(*) filter (where feedback = 1) as helpful_votes,
  round(avg(latency_ms)) as average_latency_ms
from public.conversation_turns
where created_at >= now() - interval '7 days'
group by model
order by turns desc;
```

## 8. Chat safeguards

Both chat endpoints share a sliding one-minute limit of 12 requests per client IP, a process-wide limit of 60 requests per minute, and four concurrent requests by default. Oversized chat bodies receive HTTP 413. Rate exhaustion returns HTTP 429 with `Retry-After`. A full concurrency budget returns HTTP 503. An active stream occupies its slot until completion or disconnect.

Use the environment settings in `.env.example` to tune a local or single-worker pilot. The limiter keys on the ASGI client address. Configure trusted proxy handling explicitly when deploying behind a proxy. Use a shared rate store and a gateway spend cap before using multiple workers or public replicas.

The public answer cache and its reset endpoint were removed. The chat service rejects recognizable pasted secrets before retrieval or saved-chat creation. When retrieval has no passages, it asks for scope directly. This check is a first layer for common cases. Retrieved passages and prior turns are treated as untrusted text in the model prompt. Run the full-corpus evaluator separately from CI, which uses checked-in code and small fixtures without requiring the private local index.
