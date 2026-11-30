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
