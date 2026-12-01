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
Set `GEMINI_API_KEY` in the repository-root `.env` for web chat and the Gemini CLI. `GEMINI_MODEL` defaults to `gemini-3.1-flash-lite`. Restart the server after changing the file. Keep the key in your local environment.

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

The retrieval runner measures 16 evidence lookups and lists four clarification/abstention cases for future generation checks. Run hybrid evaluation with `--unpruned` to inspect ranking before the score cutoff, or `--serving` to apply web chat’s per-question context limit. These report whether a miss comes from the ranking or the passages actually shown to the model. Its nonzero exit means at least one required evidence passage missed the configured result window. Compare case-level outcomes as well as the overall score.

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

Use the environment settings in `.env.example` to tune a local or single-worker pilot. The limiter keys on the ASGI client address. Configure trusted proxy handling explicitly when deploying behind a proxy. The signed-in deployment adds durable quotas shared by workers on one host.

The public answer cache and its reset endpoint were removed. The chat service rejects recognizable pasted secrets before retrieval or saved-chat creation. When retrieval has no passages, it asks for scope directly. This check is a first layer for common cases. Retrieved passages and prior turns are treated as untrusted text in the model prompt. Run the full-corpus evaluator separately from CI, which uses checked-in code and small fixtures without requiring the private local index.

## 9. Signed-in free usage and release checks

With the dedicated Supabase project and a Gemini free-tier key configured, run:

```bash
PU_PILOT_MODE=1 python -m src.run_pilot
```

Supabase verifies the account. The single-host deployment uses SQLite transactions to enforce quotas across processes. Keep all workers on the same host and point them to the same persistent `PU_QUOTA_DB` file. A failed quota write stops the request. Use a centralized store before deploying on multiple machines.

| Scope | Per minute | Per UTC day |
| --- | ---: | ---: |
| Client IP | 10 | 60 |
| Verified account | 4 | 20 |
| Shared model calls, including fallback attempts | 8 | 100 |

These are application limits. The model provider enforces its own quotas. Groq logs actual prompt, completion, and total tokens per successful request. Each Groq text prompt uses up to 6,600 characters of source excerpts and includes a shortened prior turn only for a follow-up. Reviewed answers skip model generation. Application windows reset on the minute and at midnight UTC. The per-process safeguards still cap concurrent requests and body size.

For local testing, `PU_LOCAL_TEST_ACCOUNT_EMAIL` grants one confirmed account at least 8 chats per minute, 100 chats per UTC day and 12 images per UTC day. This applies over a direct loopback connection with trusted proxy handling disabled. Shared model and per-process limits still apply.

The default model is `gemini-3.1-flash-lite` for both text and image understanding. Set `GEMINI_FALLBACK_MODEL` to a different supported model to allow one fallback on a retryable provider error before any answer text has streamed. Duplicate model names are tried once. Auth failures and safety responses end the request without switching models. Both models use the same key, public evidence, and provider quota. The server records the model that produced the result.

For direct connections, leave `PU_TRUSTED_PROXIES` empty. Behind a proxy, list only the trusted proxy addresses or subnets and ensure the proxy supplies the correct forwarding chain. The launcher rejects wildcard networks.

Apply the pilot feedback migration before testing saved history with this build. Users can report a source, answer, or interface problem. Track these separately from provider fallback and ungrounded turns.

```sql
select
  count(*) filter (where feedback = -1 and feedback_reason = 'evidence') as source_reports,
  count(*) filter (where feedback = -1 and feedback_reason = 'answer') as answer_reports,
  count(*) filter (where feedback = -1 and feedback_reason = 'interface') as interface_reports,
  count(*) filter (where outcome = 'fallback') as provider_fallbacks,
  count(*) filter (where outcome = 'complete' and jsonb_array_length(citations) = 0) as no_source_turns
from public.conversation_turns
where created_at >= now() - interval '7 days';
```

Run the held-out retrieval evaluation on both snapshots with `--cases evals/pu_heldout.jsonl --hybrid --serving`, plus the appropriate candidate `--chunks` and `--index-dir`. Then run `python -m src.answer_eval --base-url http://127.0.0.1:8002` against a private candidate server. A signed-in pilot can use a short-lived test account token through `PU_EVAL_ACCESS_TOKEN`. The answer runner scores expected terms, outcome, and the exact PDF page. Human review is still needed to judge whether each citation actually supports the sentence.

Before inviting students, walk through a saved chat on mobile, stop and retry a slow answer, open the PDF source, and submit one issue category. Review the aggregate counts and the case-level report before promoting a corpus snapshot.

## 10. Embed the PU Assistant in the university site

The root URL is an integration preview. The host page loads a small launcher, and the assistant itself loads inside an iframe when a visitor opens it. Add this script once to the university site template, using the HTTPS origin where the assistant is deployed.

```html
<script defer src="https://assistant.example.edu/static/embed.js"></script>
```

The floating **Ask PU** button is provided by the script. An existing site button can open the same widget with the `data-pu-assistant-open` attribute. Use `PU_WIDGET_PARENT_ORIGINS` to list the exact HTTPS host origins permitted to embed `/widget`. The preview works from the assistant’s own origin without extra configuration. Add the assistant’s HTTPS `/widget` URL to the dedicated Supabase project's redirect allowlist for email confirmation. A same-site deployment, such as an assistant subdomain of the university site, is recommended for dependable browser session storage.

On public PU pages, add `data-page-context` to the script tag. The widget passes the current PU origin and path, omitting query parameters and URL fragments. It uses the indexed copy of the page when available and never fetches the browser-supplied URL. For client-side navigation that uses `pushState`, dispatch `document.dispatchEvent(new Event('pu-assistant:page-changed'))` after each route change. Leave this feature off on student accounts, results portals, and staff pages.

Closing the widget hides its iframe and preserves the current conversation and draft. New chat starts with a blank composer and clears the conversation on screen. A page reload or full navigation resets the widget. The widget has no history drawer. Signed-in text turns still go to Supabase under the existing access rules.

The launcher uses a shadow root so host styles do not change its controls. The iframe isolates the chat from host markup, and its frame policy restricts which sites can embed it. Host CSP must allow the assistant origin for the embed script, stylesheet and frame. The widget serves pinned local builds of Marked 18.3.0, DOMPurify 3.5.0, and Supabase JS 2.120.0, with licenses in `src/static/vendor/`. Review these pins during dependency updates.

## 11. Public-image pilot

Install Tesseract with the English language data and set `PU_ENABLE_IMAGE_UPLOADS=1` in the signed-in pilot. Attach one public JPEG, PNG, or WebP up to 3 MiB and 12 megapixels, confirm the image is public, and ask an image-specific question. Crop the relevant region for a dense timetable. The app does not accept PDF, SVG, animated images, or remote image URLs through this flow.

The server checks actual image bytes, normalizes orientation, bounds decoded dimensions, strips original metadata by re-encoding, and runs a short local OCR check for common private-record labels. A failed OCR operation blocks the request. OCR is a first-pass screen and can miss personal information, particularly in scans, handwriting, and other languages. Only submit public, non-sensitive materials. The provider named in the consent row receives the normalized image and question after these checks. Groq serves image analysis when selected. Gemini serves image analysis when Gemini or Ollama serves text. The app does not save the image, OCR text, question, or image-analysis reply to Supabase or its public index. Check the Gemini terms for provider-side processing.

The image route is signed-in only. It uses the same IP, account, request-size and concurrency controls, adds four image analyses per verified account per UTC day, and counts every model attempt against the same inference quota. The widget labels image answers. For questions about published rules or requirements, it may also retrieve official excerpts. The source panel shows only documents cited by the answer with a verified quote from an indexed excerpt. A student asking if a private internship certificate qualifies should remove the attachment and ask which documents UIET accepts. Configure the feature separately from the staged text release.

## 12. Run the pilot with Ollama

Start the local Ollama service and install the text model.

```sh
OLLAMA_NO_CLOUD=1 ollama serve
ollama pull qwen2.5:3b
```

Run those commands in separate terminals. Set `PU_LLM_PROVIDER=ollama` and `PU_OLLAMA_MODEL=qwen2.5:3b` for the signed-in pilot. Text requests go to Ollama on `127.0.0.1:11434`. Image analysis, when enabled, continues to use Gemini and requires a Gemini API key. The widget and server still apply account and IP quotas, public-image consent, OCR screening, and cited-evidence validation.

The first answer after the model loads may take longer than subsequent answers. `/api/health` checks that the selected model is installed and reachable without running generation. Keep the Ollama port bound to loopback on the pilot host.

Ollama selects evidence before composing the answer using a constrained response schema. The app validates each quote against its numbered excerpt and displays the reply after the complete structured object arrives. Gemini continues to stream text as it is generated.

## Groq pilot

Set `PU_LLM_PROVIDER=groq` and keep `GROQ_API_KEY` in the local environment. The pilot uses `openai/gpt-oss-20b` for evidence-checked text and `qwen/qwen3.8-27b` for public images. The vision model is a preview model. Monitor the Groq organization quota and keep the signed-in pilot throttles enabled. Replace the image model or re-evaluate its availability before a public release. For Gemini-specific regression tests, run `PU_LLM_PROVIDER=gemini python -m pytest -q`.
