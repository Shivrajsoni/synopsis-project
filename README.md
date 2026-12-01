# PU Assistant

PU Assistant is an embeddable chatbot for public Panjab University and UIET Chandigarh information. Students can ask about admissions, courses, examinations, public faculty directories and campus services. Replies link to the official evidence when available, including the relevant PDF page.

## Run the demo

Use Python 3.10 or later. The signed-in pilot requires a dedicated Supabase project and a configured model provider. Public image uploads also require Tesseract with English language data.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Set these values in the local `.env` file:

| Setting | Purpose |
| --- | --- |
| `PU_LLM_PROVIDER=groq` | Uses Groq for text and public images |
| `GROQ_API_KEY` | Server-side Groq credential |
| `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` | URL and publishable key for the dedicated PU Assistant project |
| `PU_ENABLE_IMAGE_UPLOADS=1` | Enables the optional signed-in public image flow |
| `PU_CORPUS_SNAPSHOT` | Optional directory with a validated `rag_chunks.jsonl` and `chroma/` index |

Apply the [Supabase migrations](supabase/migrations) to the PU Assistant database and configure its authentication redirect URLs for the demo origin. Follow [RUNNING.md](RUNNING.md) to build or install the corpus. Git excludes generated corpus files and `.env`. A fresh checkout can answer reviewed lookups, and full retrieval needs the built corpus.

```bash
PU_PILOT_MODE=1 python -m src.run_pilot
```

Open the [local preview](http://127.0.0.1:8000/) and sign in. Try asking:

- Which entrance test is used for B.E. lateral entry at Panjab University?
- Who is Dr Preeti Aggarwal?
- Can you give me the B.E. CSE seventh-semester syllabus for the 2023–2027 batch?
- What is the total area of the PU campus?

## Website widget

`/` previews the widget on a host page. `/widget` is the embedded chat. Load the embed script on an approved host and set `PU_WIDGET_PARENT_ORIGINS` to its HTTPS origin. Add `data-page-context` on public PU pages to let the widget use the host page URL when a student asks about that page. Page evidence comes from the indexed public corpus.

```html
<script src="https://assistant.example.edu/static/embed.js" defer></script>
```

The widget keeps the current conversation when closed and reopened. **New chat** clears the visible conversation. Signed-in text conversations and feedback are stored in Supabase with per-account access policies. Feedback appears on saved replies. Image uploads use a separate request and the image is not stored by the application. Voice and student-specific workflows are outside the current pilot.

## How answers are produced

1. The app checks scope, authentication and quotas. Reviewed lookups handle cases such as official faculty directories, cohort-specific syllabus links and campus facts directly.
2. The retrieval pipeline indexes public HTML and PDF passages with source and page metadata. Retrieval combines BM25 keyword matching and Chroma vector search. Evidence is filtered for trusted university domains and unsafe embedded instructions.
3. One serving pipeline sends excerpts to the configured provider. In signed-in mode, generated text answers are buffered for citation validation. The server checks that quoted evidence appears in the supplied excerpts and shows the corresponding source links. Missing evidence produces a clarification or an abstention.
4. Optional public image analysis validates the file and checks locally extracted text for common private-record patterns. Recognized academic labels can guide retrieval for verification questions. For a matching timetable screenshot, the app can link to the relevant university PDF. Image content and supported claims from official sources are attributed separately.

| Mode | Text model | Public image analysis |
| --- | --- | --- |
| Groq | `openai/gpt-oss-20b` | `qwen/qwen3.8-27b` |
| Gemini | `GEMINI_MODEL`, default `gemini-3.1-flash-lite` | Gemini API |
| Ollama | `PU_OLLAMA_MODEL`, default `qwen2.5:3b` | Gemini API if image uploads are enabled and configured |

Groq logs actual token counts. Its text path caps retrieved excerpts at 6,600 characters and includes a shortened previous turn only for follow-ups. Reviewed responses skip generation. The pilot applies per-account, per-IP and shared model-call limits. A verified local tester can receive higher account limits by setting `PU_LOCAL_TEST_ACCOUNT_EMAIL`. See [RUNNING.md](RUNNING.md) for quota, proxy and deployment settings.

## Checks and repository map

```bash
pip install -r requirements-dev.txt
PU_LLM_PROVIDER=gemini pytest -q
ruff check src tests
node --check src/static/chat.js
python -m src.corpus_eval --hybrid --serving
```

The last command requires the local corpus and Chroma index. `python -m src.answer_eval` checks generated answers against held-out cases in a local evaluation server. See [RUNNING.md](RUNNING.md) for the setup and [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) for the rollout sequence.

| Path | Responsibility |
| --- | --- |
| `src/server.py`, `src/public_answers.py` | Chat, image and feedback routes, plus reviewed public lookups |
| `src/retriever.py`, `src/evidence.py` | Retrieval, evidence checks and source links |
| `src/llm.py`, `src/groq.py`, `src/gemini.py` | Provider adapters |
| `src/pilot.py`, `src/conversations.py` | Signed-in quotas and Supabase conversation storage |
| `src/static/`, `src/templates/` | Embedded widget and preview |
| `tests/`, `evals/` | Regression checks and held-out questions |

The current deployment is a single-host pilot. Before public rollout, verify authorization and retention policies, corpus coverage, widget embedding and rate limits under expected traffic.
