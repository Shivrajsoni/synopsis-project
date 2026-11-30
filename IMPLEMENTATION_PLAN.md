# Panjab University assistant implementation plan

The first release should answer a narrow set of admissions and examination questions from exact PU sources. A student should be able to confirm the answer on the cited page and see which academic session, campus, programme, and category it applies to.

## 1. Verify the Gemini baseline

- Set `GEMINI_API_KEY` in `.env`, start the server using [RUNNING.md](RUNNING.md), and run one regular chat request and one streamed request. Record the configured model, time to first text, completion time, and any rate-limit errors. The health route checks local configuration. The answer request checks access to Gemini.
- Use the lateral entry question as the first baseline. The local demo retrieved two passages with neither “PULEET” nor “lateral,” even though the existing benchmark passed a near-equivalent question. Capture the retrieved source IDs alongside the answer so a model change and a search change can be evaluated independently.

## 2. Inventory and grow the corpus in small batches

1. Export the URLs already represented in the chunk store. Compare them with links on official PU index pages, and track each candidate in one manifest with status, exact URL, publisher, document type, session, last checked date, and content hash. Start from the existing local source list in `data/sources.csv`.
2. Prioritize admissions prospectuses, counselling notices and revisions, fee schedules, and exam date sheets. Add branch-specific curricula, hostel notices, scholarships, and contacts after establishing coverage for the first topics. Inspect the document linked by an index page even when the index page is already represented in the corpus.
3. Reuse the existing pipeline and HTML/PDF extractors. Fetch public, permitted URLs at a modest rate. Store the original, extract pages and table rows with their headers, and review a sample before indexing. Use OCR when a scan lacks usable text. Preserve original and revised versions and mark which revision supersedes the other.
4. Deduplicate by normalized URL and content hash. Keep the exact source URL and page or section on every chunk. Label authored summaries explicitly and prefer primary documents for dates, fees, eligibility, and seat counts.
5. Build a candidate index, run the reviewed cases, then promote that snapshot. Keep the previous index available for rollback. Track added, unchanged, superseded, and failed documents on each refresh.

| Verified discovery point | First action |
| --- | --- |
| [PULEET portal](https://puleet.puchd.ac.in/) and [revised UIET Chandigarh seat matrix](https://puleet.puchd.ac.in/pdf/26-L-PUMEET%20%26%20PULEET-UIET%20Chd0708.pdf) | The revised PDF URL was absent from the current chunk inventory. Inspect its seat table page and preserve its headings before indexing. |
| [PU admissions](https://admissions.puchd.ac.in/) | Admission Notice 2 already appears by exact URL. Compare the remaining handbook, notices, and counselling links against the corpus and look for revisions. |
| [PU examinations](https://exams.puchd.ac.in/) | The date sheet listing already appears by URL. Compare the linked programme-specific PDFs and their revision dates. |
| [UIET first-year notices](https://uiet.puchd.ac.in/?page_id=3128) | The parent page is indexed by URL. Verify that its timetable and syllabus attachments were extracted with dates and table structure. |

**Acceptance:** Each seed topic has a current, inspectable primary document or an explicit gap. A second run with identical input produces the same document versions.

## 3. Keep one small, owned set of test questions

Start with about 20 reviewed cases in a JSONL file tracked in Git and a tiny fixture corpus for CI. Use one row per question with an ID, question, expected behavior, source URL and page or section, required facts, and optional session or category. Keep real questions anonymous. Store evidence with review dates so updating a notice also triggers review of the relevant cases.

| Starter question | Expected behavior |
| --- | --- |
| Which test is for lateral engineering entry at PU? | Find the official PULEET page and identify PULEET. |
| Is that the same as PUMEET? | Use the prior turn and explain the difference only when both official sources support it. |
| Which revised seat matrix applies to UIET Chandigarh for 2026–27? | Cite the Chandigarh PDF directly. For any seat count, verify the branch and category on the scanned table. |
| What is my B.E. exam date? | Ask for the programme or branch, semester, and exam session needed to resolve the timetable. |
| What is the next session’s application deadline? | When that session has no verified notice in the fixture corpus, say so and link to the relevant official portal. |
| Do sports quota trial rules apply to general admission? | Keep the two categories distinct and cite the applicable rule if the source contains it. |

Run three checks from the same cases.

- **Retrieval:** Did the required passage appear in the top three? Treat a generic keyword match as insufficient. Report case IDs and candidate passages on misses.
- **Answer and citation:** With the expected passage supplied, check the required facts and source. Then run the whole pipeline. Score abstentions and clarification requests explicitly. Have a person review disputed answers.
- **Application:** Use `pytest` with a Gemini stub for API success, missing evidence, provider errors, and incomplete streams. Add a small browser smoke suite for mobile, retry, and source links. Run real-model evaluations when the corpus, prompt, retrieval, or model changes.

**Acceptance:** The initial lateral-entry case and its paraphrases retrieve the evidence. Every reviewed high-impact date, fee, or eligibility answer either matches its exact notice or abstains.

## 4. Improve one student journey at a time

1. **Grounded text chat.** Use source dates and academic attributes to rank evidence. Show passage-level citations. Store real conversation turns and retain the programme, campus, and session for follow-ups. Add stop, retry, and mobile accessibility.
2. **Read-only agent tool.** Add a notice search with explicit programme, campus, session, and date filters. Let it ask for missing information and disclose the notices it checked. Bound the tool calls and handle timeouts.
3. **Images and audio.** Pilot a timetable screenshot and verify that the extracted row matches the branch. Pilot push-to-talk with an editable transcript and test English, Hindi, Punjabi, and campus acronyms. Keep attachments scoped to the conversation. Add spoken playback after transcript quality is acceptable.
4. **Multi-user pilot.** Keep new conversations independent from the shared cache. Include model and corpus version in cache invalidation, then measure first citation, first text, completion, rate-limit errors, cost per answer, and answer quality under peak traffic. Add a capped request queue and monitoring before opening the pilot to more users.

The first milestone is a student finding the correct lateral-entry notice for their programme and opening the supporting passage on a phone. Use that journey as the first release check.

## First collection checkpoint

On 30 November 2026, two passes attempted 165 URLs across 24 hosts and archived 77 distinct PDFs, 66 HTML pages, and seven images. Six URLs led to scanned documents marked for review. Four distinct scanned PDFs have local OCR drafts. The candidate built from this inventory indexes 3,084 passages. It excludes 73 passages from identified authored guides and preserves the original index for comparison.

The 20-case set measures 16 retrieval questions and records four future answer-behavior checks. At top three, the candidate improved sparse evidence retrieval from 8/16 to 11/16. Hybrid retrieval dropped from 10/16 to 9/16. Keep the candidate in preview while investigating misses for lateral-entry paraphrases, the exact seat-matrix variant, the admission-notice form deadline, and the date-sheet index. A live Gemini smoke check answered the direct lateral-entry and Mechanical Engineering seat-matrix questions and linked the official evidence.

The local manifest and versioned snapshots are under `data/corpus/`. See [RUNNING.md](RUNNING.md) for collection, evaluation, and preview commands.

## Next milestone · reliable admissions answers

On the expanded snapshot, hybrid evidence coverage was 9/16 before pruning at top three, 9/16 after pruning, and 9/16 with the web route’s context limits. Four expected passages ranked in the keyword top three and were pushed below the hybrid cutoff. In a local experiment, doubling and tripling the keyword weight raised the expanded snapshot to 11/16 and 12/16 in web context. The original index scored 10/16 at each weight. Treat those results as a hypothesis for a separate held-out set.

1. Add a held-out set spanning admissions, exams, hostels, and scholarships. Review the latest source, dated variants, eligibility category, and expected behavior. Include paraphrases written independently of the source and distinguish annual notice updates from changes to policy.
2. Compare keyword, hybrid, and one reranking method. Save exact supporting passage ranks at shortlist and web-context stages. Use the results to decide whether explicit session/programme metadata or ranking changes solve each miss.
3. Exercise answers through the chat endpoint. Check required claims and exact citations. Use the four existing behavior cases to check that ambiguous requests lead to a clarifying question and missing evidence leads to an explicit uncertainty response.
4. Release a snapshot when it improves held-out evidence retrieval, preserves the reviewed high-impact cases, and meets an agreed latency and cost budget. Use a limited pilot before expanding topics and adding a read-only current-notice tool.

## Delivery order from the current implementation

The web app has text chat, streaming citations, user-owned Supabase history, feedback, and a reproducible candidate-corpus workflow. The first request safeguards are in code. General PU questions and public university materials define the product scope. Personal agents, student records, and university account integrations are outside the planned pilot.

| Order | Work and dependency | Acceptance check |
| --- | --- | --- |
| **1. Finish safeguards and the release gate** | Review privacy and out-of-scope examples. Add an approved adversarial test set for pasted credentials, fabricated citations, and instruction-like text inside source pages. Confirm proxy handling, configure per-account and per-IP limits in a shared store, set free-tier provider request quotas, and record aggregate rejection and latency metrics. | A second account cannot read another user's data. Concurrent streams and retry bursts stay within budget. Rejected inputs never reach retrieval, storage, or Gemini. Compare model behavior on the adversarial cases before a pilot. |
| **2. Make admissions answers trustworthy** | Extend the held-out evaluation across PULEET, PUMEET, exams, hostels, and scholarships. Store required facts, exact passages and dates, and clarify/abstain examples. Diagnose search and generation separately, check replacement notices, and compare improved rankings against the original corpus. | Reviewed fee, seat, eligibility, and deadline cases answer with matching evidence, ask one focused clarification, or explicitly say what remains unknown. |
| **3. Improve the text UI and run a small pilot** | Keep the existing signed-in history, then add stop and retry, clear error states, a readable mobile history panel, a source drawer with page links, and keyboard and screen-reader checks. Review aggregate fallback, missed evidence, feedback, and latency before broadening access. | A student can ask, stop, retry, reopen the thread on a phone, and verify a cited page. A busy-state response explains when to retry. |
| **4. Add public image and PDF handling** | Start with a published timetable or notice. Review provider data rules, then add type and size checks and an explicit public-file check. Preserve page and table structure and expose the exact row used. Define retention and review rules before storing an upload. | A cropped screenshot, scanned notice, and multi-column PDF return the correct programme row or flag unreadable evidence. Upload analysis respects the same budgets and evidence tests as text chat. |
| **5. Add voice input** | After text and uploads pass their release checks, pilot Deepgram push-to-talk with short clips, an editable transcript, and a separate usage budget. Check English, Hindi, and Punjabi model coverage and test local names such as PULEET and UIET before advertising language support. Consider spoken playback after transcription quality is measured. | The user reviews the text before sending. Dates and campus identifiers survive noisy recordings. The feature handles a denied microphone permission and provider timeouts. |
| **6. Consider a public notice tool** | If the pilot reveals a need for fresher notices, pilot a bounded read-only query over approved public PU sources. Record the revision and link the supporting notice. | The tool finds the correct campus and session, detects a superseded document, and remains usable when an official site is unavailable. |

## Local pilot checkpoint · 30 November 2026

The private preview verified Stop, Retry, and a source panel linking to the hostel handbook’s exact PDF page. The first held-out set tests the revised PULEET matrix, a PUMEET fee, the hostel manual, the scholarships directory, an ambiguous exam date, and an unsupported admissions session. The original and candidate indexes each found 2 of the 4 required evidence passages in web context. The candidate’s live endpoint passed 3 of 6 answer checks. The PUMEET fee, exam clarification, and future-session abstention passed. The matrix and scholarship cases missed their expected evidence, and the hostel answer fell back after the provider timed out.

Keep the original corpus active. Before inviting students, verify the single-host free-tier quotas in the deployment and rerun the answer gate. Keep the held-out cases as regression checks and use new independent questions when tuning ranking. The pilot feedback categories distinguish source, answer, and interface problems. See [RUNNING.md](RUNNING.md) for the aggregate report and launch settings.
