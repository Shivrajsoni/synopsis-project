# Running PU Assistant

Use this guide to run the signed-in examiner demo, validate a corpus update, and embed the widget. For the architecture and repository map, see [README.md](README.md).

## 1. Set up the local environment

Use Python 3.10 or later and Git. Node.js is needed for the JavaScript syntax check. Optional public image uploads require Tesseract with the English language data.

From the repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
test -f .env || cp .env.example .env
```

Edit the existing `.env` file and restart the server after changes. Git ignores `.env` and generated corpus data. Keep provider keys on the server.

| Setting | Value for the Groq demo |
| --- | --- |
| `PU_LLM_PROVIDER` | `groq` |
| `GROQ_API_KEY` | Your Groq API key |
| `SUPABASE_URL` | URL of the dedicated PU Assistant project |
| `SUPABASE_PUBLISHABLE_KEY` | The project’s `sb_publishable_…` key |
| `PU_ENABLE_IMAGE_UPLOADS` | `1` to enable public image uploads |
| `PU_PILOT_HOST`, `PU_PILOT_PORT` | `127.0.0.1` and `8000` for the local demo |
| `PU_CORPUS_SNAPSHOT` | Optional path to a complete corpus snapshot. Leave it unset to use the baseline index |

Apply all [Supabase migrations](supabase/migrations) in filename order in the dedicated PU Assistant project, including the feedback check fix. Add the exact widget URL, `http://127.0.0.1:8000/widget` for the default local setup, to the project’s email confirmation redirect allowlist. Saved text chats and feedback use the signed-in account’s token and Supabase row-level security.

## 2. Start and check the examiner demo

```bash
PU_PILOT_MODE=1 python -m src.run_pilot
```

In another terminal, check the server and corpus:

```bash
curl -fsS http://127.0.0.1:8000/api/health
curl -fsS http://127.0.0.1:8000/api/stats
```

Open the [local preview](http://127.0.0.1:8000/), open **Ask PU**, and sign in. Health reports the selected provider and its configuration or local model availability. Verify a cloud model key and quota by sending a question that uses generation.

1. Ask “Can you give me the UIET B.E. CSE 7th sem syllabus for the 2023–2027 batch?” Confirm the source opens the official PDF at page 18. Follow up with “yes give me the PDF link”.
2. Ask “Who is Dr Preeti Aggarwal?” or “Who teaches in UIET CSE?” Check the cited public faculty directory.
3. On a saved reply, mark it helpful or report an issue. The report menu closes on selection, and the status confirms whether feedback saved.
4. Close and reopen the widget to check that the current conversation and draft are still there. **New chat** clears the visible conversation. A full page reload starts a new widget view. Saved text turns remain in Supabase.
5. If image uploads are enabled, attach a public class timetable and ask whether it matches the official schedule. For a dense timetable, crop the relevant region and keep the heading, day labels and time columns visible.

### Endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /`, `GET /widget` | Integration preview and embeddable chat |
| `GET /api/health`, `GET /api/stats` | Provider readiness and corpus counts |
| `GET /api/chat/config` | Widget sign-in, provider and feature configuration |
| `POST /api/chat` | Single-turn JSON response |
| `POST /api/chat/stream` | Server-Sent Events for chat, with the final answer and verified citations |
| `POST /api/chat/image` | Signed-in analysis of a public image when enabled |
| `PATCH /api/chat/turns/{turn_id}/feedback` | Feedback on an owned, saved turn |

Signed-in mode requires a bearer token for the chat endpoints. Groq and Ollama return a complete structured answer for evidence validation. The signed-in widget buffers generated text until the server verifies the citations.

## 3. Choose a model provider

| `PU_LLM_PROVIDER` | Setup | Public image model |
| --- | --- | --- |
| `groq` | Set `GROQ_API_KEY`. Text uses `openai/gpt-oss-20b`. | `qwen/qwen3.8-27b` |
| `gemini` | Set `GEMINI_API_KEY`. `GEMINI_MODEL` defaults to `gemini-3.1-flash-lite`. An eligible distinct `GEMINI_FALLBACK_MODEL` can handle retryable failures. | Configured Gemini model |
| `ollama` | Start Ollama on loopback. `PU_OLLAMA_MODEL` defaults to `qwen2.5:3b`. | Gemini when enabled and configured |

For Ollama, run each command in a separate terminal and then start the pilot with `PU_LLM_PROVIDER=ollama`:

```bash
OLLAMA_NO_CLOUD=1 ollama serve
```

```bash
ollama pull qwen2.5:3b
```

Groq logs prompt, completion and total token counts for successful calls. Its text prompts use up to 6,600 characters of evidence excerpts and include one shortened prior turn for recognized follow-ups. Reviewed lookups skip inference. Provider quotas still apply separately from the app’s request limits.

## 4. Use or refresh the corpus

A fresh checkout can serve reviewed lookups. Full retrieval requires a corpus and its Chroma index. For the baseline, place the chunk file at `data/chunks/rag_chunks.jsonl` and the matching index in `data/chroma_db/`. If approved baseline chunks are available without an index, build the index:

```bash
python -m src.vector_store
```

To collect public sources into a separate candidate snapshot:

```bash
python -m src.collect_corpus --limit 90 --depth 2
python -m src.build_corpus_snapshot
```

The collector reads [the seed inventory](config/pu_sources.json), resumes from the manifest, and accepts `--refresh` for revisiting sources. Add exact official document URLs to the seed inventory to prioritize them.

| Location | Contents |
| --- | --- |
| `data/corpus/manifest.json` | Source URLs, discovery, hashes, timestamps, and extraction status |
| `data/corpus/originals/` | Downloaded public originals, including images |
| `data/corpus/clean/` | Extracted Markdown with source structure and PDF page markers |
| `config/pu_reviewed/` | Reviewed Markdown corrections keyed by original file hash |
| `data/corpus/snapshots/` | Candidate chunks, Chroma index and build summary |

Check session labels, tables, and page numbers against the originals before promoting a candidate. Archived images and unreviewed OCR do not become searchable evidence automatically. Use the exact snapshot path printed by the builder.

## 5. Test and promote changes

Run the code checks:

```bash
python -m pip install -r requirements-dev.txt
PU_LLM_PROVIDER=gemini python -m pytest -q
ruff check src tests
node --check src/static/chat.js
```

Evaluate retrieval on both the baseline and the candidate. Set `pu_snapshot` to the actual directory printed by the snapshot builder.

```bash
pu_snapshot=data/corpus/snapshots/REPLACE_WITH_BUILT_SNAPSHOT
python -m src.corpus_eval --cases evals/pu_heldout.jsonl --hybrid --serving
python -m src.corpus_eval --cases evals/pu_heldout.jsonl --hybrid --serving \
  --chunks "$pu_snapshot/rag_chunks.jsonl" --index-dir "$pu_snapshot/chroma"
```

Use `evals/pu_cases.jsonl` for the broader retrieval suite. Use `--unpruned` in place of `--serving` to diagnose whether evidence was ranked but dropped before generation. Review failures by question, evidence URL and page.

Start the signed-in candidate on a separate port:

```bash
PU_PILOT_MODE=1 PU_PILOT_PORT=8001 PU_CORPUS_SNAPSHOT="$pu_snapshot" python -m src.run_pilot
```

With a short-lived test account token in `PU_EVAL_ACCESS_TOKEN`, run:

```bash
python -m src.answer_eval --base-url http://127.0.0.1:8001 --stream
```

The runner checks expected outcomes, answer text patterns, source URLs and exact PDF pages. Use the local tester quota for a full run and leave headroom for shared provider quotas. A quota failure appears as HTTP 429. Review whether the cited passage actually supports the claim and whether the reply is useful. Verify sign-in, mobile layout, Stop and Retry, source links and feedback before inviting users.

To promote, set `PU_CORPUS_SNAPSHOT` in the serving environment and restart. To roll back, restore the previous path and restart. Removing the setting restores the baseline.

## 6. Quotas, privacy, and troubleshooting

The pilot stores its durable quota counters in SQLite. Use a persistent `PU_QUOTA_DB` shared by server processes on one host. Use a centralized store before running on multiple hosts. Limits use fixed minute and UTC-day windows.

| Signed-in pilot scope | Default per minute | Default per UTC day |
| --- | ---: | ---: |
| Client IP | 10 | 60 |
| Account | 4 | 20 |
| Shared model calls, including retries and fallbacks | 8 | 100 |
| Image uploads per account | — | 4 |

The per-process limits also apply, with defaults of 12 chat requests per IP per sliding minute, 60 total per sliding minute and four concurrent chat requests. `PU_LOCAL_TEST_ACCOUNT_EMAIL` raises the verified tester’s limits to at least 8 chats per minute, 100 per UTC day and 12 image uploads per UTC day on a direct loopback connection with no trusted proxies configured. Shared model and per-process limits still apply. Leave this setting empty for deployments.

| Symptom | Check |
| --- | --- |
| Sign-in or conversation saving fails | Check the Supabase project URL, publishable key, redirect allowlist and repository migrations. |
| Image button is missing | Check signed-in mode, `PU_ENABLE_IMAGE_UPLOADS=1`, `tesseract --list-langs` for `eng`, and the required provider key. Restart after configuration changes. |
| The widget reports a chat limit | Check the account, network or shared limit named in the message. For HTTP 429, use `Retry-After` when present. A provider busy reply calls for checking upstream quotas and logs. |
| A reply is temporarily unavailable | Check provider HTTP status and model logs. Use a reviewed lookup to check the widget independently of generation, then send an indexed question that needs the model. |
| An official answer is missing | Check the active corpus in `/api/stats`, then confirm that the exact campus, programme, session, and document are present and retrieved. |

**Public images.** Upload one public JPEG, PNG or WebP up to 3 MiB and 12 megapixels. The server normalizes the image, strips original metadata and runs local OCR for common private-record patterns. OCR can miss sensitive text, so use only public materials. Upload consent names the external provider. A reviewed timetable match can return directly from the local OCR result. Other image requests can send the normalized image and question to the selected provider. The application does not store image turns in Supabase or in the retrieval corpus.

**Feedback metrics.** Use aggregate counts for saved chat feedback and use server logs for provider failures. The app saves completed text interactions, including clarifications and abstentions, while interrupted and fallback turns are skipped. In the dedicated project’s SQL editor:

```sql
select
  model,
  count(*) as saved_turns,
  count(*) filter (where feedback = 1) as helpful_votes,
  count(*) filter (where feedback_reason = 'answer') as answer_reports,
  count(*) filter (where feedback_reason = 'evidence') as source_reports,
  count(*) filter (where feedback_reason = 'interface') as interface_reports,
  round(avg(latency_ms)) as average_latency_ms
from public.conversation_turns
where created_at >= now() - interval '7 days'
group by model
order by saved_turns desc;
```

## 7. Embed on the university site

Deploy the assistant over HTTPS. Set `PU_WIDGET_PARENT_ORIGINS` to the exact approved host origins, separated by commas, and add the deployed `/widget` URL to the Supabase redirect allowlist. The host’s Content Security Policy must permit the assistant origin for the script, stylesheet and frame.

```html
<script defer src="https://assistant.example.edu/static/embed.js"></script>
```

The script adds the **Ask PU** launcher. Add `data-pu-assistant-open` to an existing host button to open the same widget. For public PU pages only, put `data-page-context` on the script tag to send the current origin and path. The widget omits query parameters and fragments, and the server reads the indexed public copy when available. Leave page context off private portals. In a client-side router, dispatch `document.dispatchEvent(new Event('pu-assistant:page-changed'))` after navigation.

Leave `PU_TRUSTED_PROXIES` empty for direct connections. Behind a reverse proxy, set it to the exact trusted proxy IPs or CIDRs and verify the forwarded client address before opening access.
