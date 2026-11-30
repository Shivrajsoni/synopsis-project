from src.collect_corpus import discover_links, public_url
from src.corpus_extract import extract_document


def test_discovery_keeps_embedded_files_and_skips_nonscope_links():
    page = b"""
    <main>
      <iframe src="/viewer.html?file=%2Fdocs%2Fx.pdf"></iframe>
      <img data-src="/library.jpg" alt="Library">
      <a href="/today.pdf">New merit list</a>
      <a href="/login.php">Log in</a>
      <a href="https://puchd.ac.in.example.com/shadow.pdf">External PDF</a>
      <a href="/?page_id=3128&utm_source=example">Timetable</a>
    </main>
    """
    links = discover_links(page, "https://uiet.puchd.ac.in/")
    assert [(link["kind"], link["url"]) for link in links] == [
        ("document", "https://uiet.puchd.ac.in/docs/x.pdf"),
        ("image", "https://uiet.puchd.ac.in/library.jpg"),
        ("page", "https://uiet.puchd.ac.in/?page_id=3128"),
    ]
    assert public_url("https://uiet.puchd.ac.in:443/docs/x.pdf") is None


def test_portal_extraction_preserves_exam_name_from_masthead():
    page = b"""<html><head><title>PULEET 2026</title></head><body>
    <div id="header-wrapper"><h1>PULEET</h1><p>Panjab University</p>
    <center>Panjab University Lateral Engineering Entrance Test</center></div>
    <main><h2>Admissions</h2><p>Read the official handbook for lateral engineering admission.
    The handbook describes the application and counselling process for candidates.
    Applicants should check the correct academic session before applying.</p></main>
    </body></html>"""
    title, markdown = extract_document(page, "html", "https://puleet.puchd.ac.in/")
    assert "PULEET" in title
    assert "Panjab University Lateral Engineering Entrance Test" in markdown


def test_snapshot_preserves_pdf_page_and_replaces_the_same_source(tmp_path):
    import json

    from src.build_corpus_snapshot import build_snapshot

    corpus = tmp_path / "corpus"
    corpus.mkdir()
    source = "https://admissions.puchd.ac.in/notice.pdf"
    (corpus / "notice.md").write_text("### Page 2\nRevised admissions procedure.", encoding="utf-8")
    (corpus / "manifest.json").write_text(json.dumps({
        source: {
            "status": "extracted", "sha256": "extracted-document", "source_url": source,
            "title": "Admissions notice", "markdown": "notice.md", "format": "pdf",
            "academic_session": "2026-27", "publisher": "admissions.puchd.ac.in", "label": "",
        },
    }), encoding="utf-8")

    baseline = tmp_path / "baseline.jsonl"
    baseline.write_text(json.dumps({
        "chunk_id": "old-copy", "source_url": source, "text": "Older version."
    }) + "\n", encoding="utf-8")
    snapshot = build_snapshot(corpus, baseline, build_vectors=False)
    assert snapshot == build_snapshot(corpus, baseline, build_vectors=False)
    chunks = [json.loads(line) for line in (snapshot / "rag_chunks.jsonl").read_text().splitlines()]
    assert len(chunks) == 1
    assert chunks[0]["source_url"] == source
    assert chunks[0]["page"] == 2
    assert "Revised admissions procedure" in chunks[0]["text"]
    assert "Older version" in baseline.read_text()
