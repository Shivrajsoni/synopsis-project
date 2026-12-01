"""Tests for FastAPI Web Server endpoints."""
from uuid import uuid4

import pytest
from starlette.testclient import TestClient

from src.server import app


@pytest.fixture
def client(monkeypatch):
    # Each test gets a fresh process-wide request budget.
    monkeypatch.setattr(app, "middleware_stack", None)
    return TestClient(app, client=(str(uuid4()), 50000))

def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Panjab University" in response.text

def test_stats_endpoint(client):
    response = client.get("/api/stats")
    assert response.status_code == 200
    data = response.json()
    assert "vector_count" in data
    assert data["vector_count"] is None or data["vector_count"] >= 0
    assert "processed_documents" in data

def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data


def retrieved_example(**kwargs):
    return [{
        "text": "PU publishes **admissions notices**.",
        "metadata": {"source_url": "https://admissions.puchd.ac.in/"},
    }]


def test_gemini_chat_endpoints(client, monkeypatch):
    import json

    import httpx

    from src import gemini, server

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)

    result = {"candidates": [{"content": {"parts": [
        {"text": "internal", "thought": True}, {"text": "Gemini answer"}
    ]}, "finishReason": "STOP"}]}

    def respond(request):
        assert request.headers["x-goog-api-key"] == "test-key"
        assert "test-key" not in str(request.url)
        assert "test question" in request.content.decode()
        if request.url.path.endswith(":streamGenerateContent"):
            assert request.url.path.endswith("/test-model:streamGenerateContent")
            assert request.url.params["alt"] == "sse"
            return httpx.Response(200, text=f"data: {json.dumps(result)}\n\n")
        assert request.url.path.endswith("/test-model:generateContent")
        return httpx.Response(200, json=result)

    sync_client = httpx.Client(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(gemini.httpx, "post", sync_client.post)
    async_client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(server.httpx, "AsyncClient", lambda **kwargs: async_client)

    request = {"message": "test question", "model": "legacy-model"}
    with sync_client:
        response = client.post("/api/chat", json=request)
    assert response.json()["answer"] == "Gemini answer"
    assert response.json()["model"] == "test-model"

    response = client.post("/api/chat/stream", json=request)
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert [event["type"] for event in events] == ["token", "citations", "done"]
    assert events[0]["token"] == "Gemini answer"
    assert events[1]["citations"] == []


def test_chat_without_gemini_key(client, monkeypatch):
    from src import gemini, server

    monkeypatch.setattr(gemini, "api_key", lambda: "")
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)
    assert client.get("/api/health").json()["status"] == "degraded"
    assert "temporarily unavailable" in client.post("/api/chat", json={"message": "test"}).json()["answer"]
    assert "temporarily unavailable" in client.post("/api/chat/stream", json={"message": "test"}).text


def test_saved_chat_loads_context_and_saves_reply(client, monkeypatch):
    import json
    from uuid import uuid4

    import httpx

    from src import server

    conversation_id = str(uuid4())
    turn_id = str(uuid4())
    monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "primary-test")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "fallback-test")
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)

    calls = []

    def respond(request):
        calls.append((request.method, request.url.path))
        if request.url.host == "test.supabase.co":
            assert request.headers["authorization"] == "Bearer student-token"
            assert request.headers["apikey"] == "sb_publishable_test"
            if request.method == "GET":
                assert request.url.params["id"] == f"eq.{conversation_id}"
                return httpx.Response(200, json=[{"conversation_turns": [
                    {"user_message": "Tell me about PULEET", "assistant_message": "Here are the admission details."}
                ]}])
            row = json.loads(request.content)
            assert row["conversation_id"] == conversation_id
            assert row["user_message"] == "And what is the fee?"
            assert row["assistant_message"] == "Check the current prospectus."
            assert row["outcome"] == "complete"
            assert row["model"] == "fallback-test"
            return httpx.Response(201, json=[{"id": turn_id}])
        assert "authorization" not in request.headers
        assert b"Tell me about PULEET" in request.content
        if len(calls) == 2:
            assert ":streamGenerateContent" in request.url.path and "/primary-test:" in request.url.path
            return httpx.Response(503)
        assert "/fallback-test:" in request.url.path
        result = {"candidates": [{"content": {"parts": [
            {"text": "Check the current prospectus."}
        ]}, "finishReason": "STOP"}]}
        return httpx.Response(200, text=f"data: {json.dumps(result)}\n\n")

    client_class = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: client_class(transport=httpx.MockTransport(respond), **kw))
    payload = {"message": "And what is the fee?", "conversation_id": conversation_id}
    assert client.post("/api/chat/stream", json=payload).status_code == 401
    response = client.post("/api/chat/stream", json=payload, headers={"Authorization": "Bearer student-token"})
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert [event["type"] for event in events] == ["conversation", "token", "citations", "saved", "done"]
    assert events[-2]["turn_id"] == turn_id
    assert [method for method, _ in calls] == ["GET", "POST", "POST", "POST"]

def test_chat_with_no_evidence_does_not_call_model(client, monkeypatch):
    from src import gemini, server

    monkeypatch.setattr(server.retriever, "retrieve", lambda **kwargs: [])
    monkeypatch.setattr(gemini, "generate_answer", lambda *a: pytest.fail("Model called without evidence"))
    assert "supporting PU source" in client.post("/api/chat", json={"message": "Test"}).json()["answer"]
    response = client.post("/api/chat/stream", json={"message": "Test"})
    assert "supporting PU source" in response.text


def test_blank_chat_is_rejected(client):
    assert client.post("/api/chat", json={"message": "   "}).status_code == 422

def test_secret_is_rejected_before_creating_saved_chat(client, monkeypatch):
    from src import server

    monkeypatch.setattr(server, "ConversationHistory", lambda *a: pytest.fail("Private input reached storage"))
    reply = client.post("/api/chat/stream", json={"message": "password: example-test-secret", "save": True})
    assert reply.status_code == 422
    assert "example-test-secret" not in reply.text


def test_widget_assets_and_embedding_policy(client, monkeypatch):
    from src import server

    response = client.get("/widget")
    assert response.status_code == 200
    assert "frame-ancestors 'self'" in response.headers["content-security-policy"]
    assert "/static/chat.css" in response.text
    assert "cdn.tailwindcss.com" not in response.text
    assert client.get("/static/embed.js").status_code == 200
    assert client.get("/static/vendor/purify.js").status_code == 200
    assert client.get("/static/index.html").status_code == 404
    monkeypatch.setenv("PU_WIDGET_PARENT_ORIGINS", "https://university.example.edu")
    assert server.frame_ancestors() == "'self' https://university.example.edu"
    monkeypatch.setenv("PU_WIDGET_PARENT_ORIGINS", "https://university.example.edu/path")
    with pytest.raises(ValueError):
        server.frame_ancestors()


@pytest.mark.parametrize(("status", "document", "quote", "expected"), [
    ("answered", 1, "PU publishes admissions notices.", 1),
    ("abstain", 1, "PU publishes admissions notices.", 0),
    ("clarify", 1, "PU publishes admissions notices.", 0),
    ("answered", 9, "PU publishes admissions notices.", 0),
    ("answered", 1, "Applications close on July 99.", 0),
])
def test_only_supported_citations_are_sent(client, monkeypatch, status, document, quote, expected):
    import json

    import httpx

    from src import gemini, server

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)
    answer = f"PU publishes admissions notices [Document {document}]."
    trailer = json.dumps({"status": status, "sources": [{"document": document, "quote": quote}]})
    raw = f"{answer}\nPU_EVIDENCE:{trailer}"
    monkeypatch.setattr(gemini, "generate_answer", lambda *args: raw)

    def event(token, finish=None):
        return "data: " + json.dumps({"candidates": [{
            "content": {"parts": [{"text": token}]}, "finishReason": finish,
        }]}) + "\n\n"

    provider = httpx.MockTransport(lambda _: httpx.Response(
        200, text=event(answer + "\nPU_EVI") + event("DENCE:" + trailer, "STOP"),
    ))
    async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: async_client(transport=provider, **kwargs))
    payload = {"message": "Where can I find notices?"}
    sync = client.post("/api/chat", json=payload).json()
    streamed = client.post("/api/chat/stream", json=payload).text
    events = [json.loads(line[6:]) for line in streamed.splitlines() if line.startswith("data: ")]
    assert "PU_EVI" not in streamed
    assert len(sync["citations"]) == expected
    assert sync["citations"] == events[-2]["citations"]
    assert sync["answer"] == events[-1]["answer"]
    assert ("[Document" in sync["answer"]) is bool(expected)


def test_host_page_uses_indexed_public_content(monkeypatch):
    from src import server

    url = "https://admissions.puchd.ac.in/notice"
    indexed = {
        "source_url": url, "text": "The official notice confirms this session's rules.",
        "chunk_id": "admissions-notice",
    }
    monkeypatch.setattr(server, "PUBLIC_PAGES", server.index_public_pages([indexed]))
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)
    for candidate in (url, url + "?student=1234", "https://example.test/notice"):
        _, chunks, _, payload = server.prepare_chat(server.ChatRequest(
            message="What does this page say?", page_url=candidate,
        ))
        prompt = payload["contents"][0]["parts"][0]["text"]
        if candidate == url:
            assert chunks[0]["chunk_id"] == indexed["chunk_id"]
            assert indexed["text"] in prompt
        else:
            assert "Host page" not in prompt
            assert indexed["text"] not in prompt


def test_lateral_entry_paraphrase_searches_pu_exam_names(monkeypatch):
    from src import server

    queries = []
    monkeypatch.setattr(server.retriever, "retrieve", lambda **params: queries.append(params["query"]) or [])
    server.prepare_chat(server.ChatRequest(message="Which entrance test is used for B.E. lateral entry?"))
    assert queries[0].endswith(" PULEET PUMEET")


@pytest.mark.parametrize("status", ["answered", "abstain"])
def test_ollama_stream_keeps_inference_local(client, monkeypatch, status):
    import json

    import httpx

    from src import server

    monkeypatch.setenv("PU_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("PU_OLLAMA_MODEL", "qwen2.5:3b")
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)

    def respond(request):
        assert str(request.url) == "http://127.0.0.1:11434/api/chat"
        assert "x-goog-api-key" not in request.headers
        payload = json.loads(request.content)
        assert payload["model"] == "qwen2.5:3b"
        assert payload["stream"] is True
        assert payload["messages"][0]["role"] == "system"
        assert set(payload["format"]["required"]) == {"answer", "status", "sources"}
        body = json.dumps({
            "answer": "PU publishes notices [Document 1].",
            "status": status,
            "sources": [{"document": 1, "quote": "PU publishes admissions notices."}],
        })
        response = [
            {"message": {"content": body[:30]}, "done": False},
            {"message": {"content": body[30:]}, "done": True, "done_reason": "stop"},
        ]
        return httpx.Response(200, text="\n".join(map(json.dumps, response)))

    async_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: async_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    reply = client.post("/api/chat/stream", json={"message": "What does PU publish?"})
    events = [json.loads(line[6:]) for line in reply.text.splitlines() if line.startswith("data: ")]
    assert events[-1]["model"] == "qwen2.5:3b"
    if status == "answered":
        assert events[0]["token"] == "PU publishes notices [Document 1]."
        assert events[-2]["citations"][0]["source_url"] == "https://admissions.puchd.ac.in/"
    else:
        assert events[0]["token"] == server.NO_EVIDENCE
        assert events[-1]["outcome"] == "abstain"
        assert events[-2]["citations"] == []
        assert "PU publishes notices" not in reply.text


def test_feedback_forwards_valid_vote_using_owner_token(client, monkeypatch):
    import httpx


    monkeypatch.setenv("SUPABASE_URL", "https://supabase.test")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_test")
    turn = uuid4()
    calls = []

    def respond(request):
        import json
        assert request.method == "PATCH"
        assert request.headers["authorization"] == "Bearer owner-token"
        assert request.url.params["id"] == f"eq.{turn}"
        calls.append(json.loads(request.content))
        return httpx.Response(200, json=[{"id": str(turn)}])

    base_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: base_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    path = f"/api/chat/turns/{turn}/feedback"
    headers = {"Authorization": "Bearer owner-token"}
    assert client.patch(path, json={"feedback": 1}).status_code == 401
    assert client.patch(path, headers=headers, json={"feedback": -1}).status_code == 422
    assert client.patch(path, headers=headers, json={"feedback": 1}).status_code == 204
    assert client.patch(path, headers=headers, json={"feedback": -1, "reason": "evidence"}).status_code == 204
    assert calls == [{"feedback": 1, "feedback_reason": None}, {"feedback": -1, "feedback_reason": "evidence"}]


def test_single_gemini_retries_transient_overload_once(client, monkeypatch):
    import json

    import httpx

    from src import server

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    monkeypatch.setenv("GEMINI_FALLBACK_MODEL", "")
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)
    attempts = []

    def respond(request):
        attempts.append(request.url.path)
        if len(attempts) == 1:
            return httpx.Response(503)
        body = {"candidates": [{"content": {"parts": [{"text": "Recovered."}]}, "finishReason": "STOP"}]}
        return httpx.Response(200, text=f"data: {json.dumps(body)}\n\n")

    base_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: base_client(
        transport=httpx.MockTransport(respond), **kwargs,
    ))
    response = client.post("/api/chat/stream", json={"message": "Where are admissions notices?"})
    assert len(attempts) == 2 and attempts[0] == attempts[1]
    assert "Recovered." in response.text and server.MODEL_UNAVAILABLE not in response.text


def test_general_law_teaching_staff_request_asks_for_unit(client):
    response = client.post("/api/chat", json={"message": "Teachers of law in PU?"}).json()
    assert response["outcome"] == "clarify"
    assert "Department of Laws" in response["answer"] and response["citations"] == []


def test_law_overview_uses_reviewed_public_sources_when_model_is_down(client, monkeypatch):
    from src import server

    monkeypatch.setattr(server.llm, "generate_answer", lambda *_: pytest.fail("Provider called"))
    reply = client.post("/api/chat", json={"message": "What is the law faculty of PU?"}).json()
    assert reply["outcome"] == "complete"
    assert len(reply["citations"]) == 2
    assert "Department of Laws" in reply["answer"] and "UILS" in reply["answer"]


def test_pilot_does_not_publish_uncited_model_text(client, monkeypatch):
    import json

    from src import pilot, server

    async def no_quota(*args, **kwargs):
        return None

    async def uncited(*args):
        yield "Unsupported fee is 99999.", "STOP"

    monkeypatch.setattr(pilot, "enabled", lambda: True)
    monkeypatch.setattr(pilot, "reserve_provider_attempt", no_quota)
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)
    monkeypatch.setattr(server.llm, "configured", lambda: True)
    monkeypatch.setattr(server.llm, "stream_answer", uncited)
    async def admit_test_request():
        return None

    monkeypatch.setitem(app.dependency_overrides, pilot.admission, admit_test_request)
    response = client.post("/api/chat/stream", json={"message": "What is the admissions fee?"})
    events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert "99999" not in response.text
    assert events[-1]["answer"] == server.UNVERIFIED_ANSWER
    assert events[-1]["outcome"] == "abstain"


def test_generic_faculty_question_does_not_guess_department(client):
    reply = client.post("/api/chat", json={"message": "teachers name for pu faculty ?"}).json()
    assert reply["outcome"] == "clarify"
    assert reply["answer"] == "Which PU department or institute do you want the teaching staff for?"
    assert reply["citations"] == []


@pytest.mark.parametrize(("question", "outcome", "fact", "source_path"), [
    ("what is placement stats of uiet be 2026 ?", "abstain", "couldn’t verify final", "page_id=2769"),
    ("what is the placement stats of uiet ?", "clarify", "Which graduating batch", "page_id=2769"),
    ("what is the syllabus of be cse ?", "clarify", "Which batch", "qstrfacid=5"),
    ("what is the syllabus of be cse 2023 - 2027 ?", "complete", "semesters 1–8", "20230817111423"),
    ("can u give the download link for syllabus uiet be cse 7th sem 2023-2027 batch ?", "complete", "Semester 7 starts on page 18", "#page=18"),
    ("when was uiet build ?", "complete", "2002", "pumeet29042026.pdf"),
    ("who is Dr Harneet Kaur ?", "complete", "Harneet Kour", "page_id=57"),
    ("what is the total area of pu campus ?", "complete", "550 acres", "pu-profile.php"),
])
def test_reviewed_pu_queries_use_official_sources_without_generation(client, monkeypatch, question, outcome, fact, source_path):
    import json

    from src import server

    monkeypatch.setattr(server.retriever, "retrieve", lambda **kwargs: pytest.fail("Reviewed answer should skip retrieval"))
    sync = client.post("/api/chat", json={"message": question}).json()
    stream = client.post("/api/chat/stream", json={"message": question})
    events = [json.loads(line[6:]) for line in stream.text.splitlines() if line.startswith("data: ")]
    assert sync["model"] == events[-1]["model"] == "reviewed-pu-source"
    assert sync["outcome"] == events[-1]["outcome"] == outcome
    assert fact in sync["answer"] == events[-1]["answer"]
    assert source_path in sync["citations"][0]["source_url"]
    assert sync["citations"] == events[-2]["citations"]


def test_groq_evidence_budget_and_conversation_context(monkeypatch):
    from src import server

    monkeypatch.setenv("PU_LLM_PROVIDER", "groq")
    monkeypatch.setattr(server.retriever, "retrieve", lambda **kwargs: [
        {"text": "An official PU passage. " * 250, "metadata": {"source_url": "https://puchd.ac.in/"}}
        for _ in range(4)
    ])
    history = [
        {"user_message": "Old topic", "assistant_message": "Old answer"},
        {"user_message": "Tell me about PUMEET", "assistant_message": "Latest answer " * 120},
    ]
    _, chunks, _, payload = server.prepare_chat(server.ChatRequest(message="How do I apply for a hostel?"), history)
    prompt = payload["contents"][0]["parts"][0]["text"]
    assert sum(len(chunk["text"]) for chunk in chunks) == server.GROQ_EVIDENCE_CHARACTERS
    assert all(chunk["text"] in prompt for chunk in chunks)
    assert "Previous turns" not in prompt
    _, _, _, payload = server.prepare_chat(server.ChatRequest(message="And what is the fee?"), history)
    prompt = payload["contents"][0]["parts"][0]["text"]
    assert "Tell me about PUMEET" in prompt
    assert "Old topic" not in prompt


def test_pdf_followup_reuses_programme_batch_and_semester():
    from src import server

    prior = [{"user_message": "can u give the syllabus for cse uiet sem 7 for 2023 to 2027"}]
    answer = server.direct_answer("yes give me pdf link", prior)
    assert answer[0] == "complete"
    assert answer[2][0]["source_url"].endswith("#page=18")
    assert server.direct_answer("yes give me pdf link", [{"user_message": "What is PULEET?"}]) is None


def test_upstream_rate_limit_has_a_distinct_retry_message(client, monkeypatch):
    import httpx

    from src import server

    request = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    response = httpx.Response(429, request=request)

    def limited(*args):
        response.raise_for_status()

    async def limited_stream(*args):
        yield limited(*args)

    monkeypatch.setenv("PU_LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "fixture-key")
    monkeypatch.setattr(server.retriever, "retrieve", retrieved_example)
    monkeypatch.setattr(server.llm, "generate_answer", limited)
    monkeypatch.setattr(server.llm, "stream_answer", limited_stream)
    body = {"message": "How do I apply for a hostel?"}
    sync = client.post("/api/chat", json=body).json()
    assert sync["outcome"] == "fallback"
    assert sync["answer"] == server.PROVIDER_BUSY
    assert server.PROVIDER_BUSY in client.post("/api/chat/stream", json=body).text


def test_groq_adapters_send_structured_text_and_normalized_image(monkeypatch):
    import httpx

    from src import groq, llm

    monkeypatch.setenv("PU_LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "fixture-key")
    payload = {
        "systemInstruction": {"parts": [{"text": "Public evidence only."}]},
        "contents": [{"parts": [{"text": "What does this show?"}]}],
        "generationConfig": {"maxOutputTokens": 1024},
    }

    def post(url, *, headers, json, timeout):
        assert url == groq.API_URL and headers["Authorization"] == "Bearer fixture-key"
        if json["model"] == groq.VISION_MODEL:
            image = json["messages"][1]["content"][1]
            assert image["image_url"]["url"] == "data:image/jpeg;base64,fixture"
            result = "The notice shows Tuesday."
        else:
            assert json["model"] == groq.TEXT_MODEL
            assert json["response_format"]["json_schema"]["strict"] is True
            result = '{"answer":"Which programme?","status":"clarify","sources":[]}'
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "choices": [{"message": {"content": result}, "finish_reason": "stop"}],
        })

    monkeypatch.setattr(httpx, "post", post)
    assert llm.generate_answer(payload, groq.TEXT_MODEL).startswith("Which programme?")
    payload["contents"][0]["parts"].append({"inlineData": {"mimeType": "image/jpeg", "data": "fixture"}})
    assert groq.generate(payload, groq.VISION_MODEL, image=True) == ("The notice shows Tuesday.", "stop")


@pytest.mark.parametrize("question", ["who is preeti aggarwal ?", "Who is Dr Preeti Aggarwal ?"])
def test_exact_public_faculty_lookup(client, monkeypatch, question):
    from src import server

    directory = {"preeti aggarwal": [
        ("Dr. Preeti Aggarwal", "Assistant Professor", "Computer Science & Engineering (CSE), UIET, Panjab University",
         "https://uiet.puchd.ac.in/?page_id=57"),
    ]}
    monkeypatch.setattr(server, "FACULTY_DIRECTORY", directory)
    monkeypatch.setattr(server.llm, "generate_answer", lambda *_: pytest.fail("Model called for directory lookup"))
    data = client.post("/api/chat", json={"message": question}).json()
    assert data["outcome"] == "complete"
    assert "Assistant Professor" in data["answer"]
    assert data["citations"][0]["source_url"] == "https://uiet.puchd.ac.in/?page_id=57"


def test_semester_fragment_uses_exam_intent_or_asks_for_it(client):
    from src import server

    question = "cse 6th semester 2099 session"
    assert client.post("/api/chat", json={"message": question}).json()["outcome"] == "clarify"
    outcome, answer, citations = server.direct_answer(question, [{"user_message": "When is my B.E. exam date?"}])
    assert outcome == "abstain"
    assert "don’t have a verified schedule" in answer
    assert citations[0]["source_url"] == "https://exams.puchd.ac.in/datesheet.php?dsheet=7"


def test_citation_accepts_markdown_list_formatting_but_not_changed_facts():
    from src.evidence import supported_citations

    chunk = {"text": "- **Name**: Dr. Preeti Aggarwal\n- **Designation**: Assistant Professor"}
    cite = {"source_url": "https://uiet.puchd.ac.in/?page_id=57"}
    base = 'A public faculty entry [Document 1].\nPU_EVIDENCE:{"status":"answered","sources":[{"document":1,"quote":"Name: Dr. Preeti Aggarwal\\nDesignation: Assistant Professor"}]}'
    assert len(supported_citations(base, [chunk], [cite])[1]) == 1
    assert supported_citations(base.replace("Assistant Professor", "Department Chair"), [chunk], [cite])[1] == []


@pytest.mark.parametrize(("question", "outcome", "expected"), [
    ("i want uils faculty name ?", "complete", "https://uils.puchd.ac.in/show-faculty.php"),
    ("i want uiet faculty names ?", "clarify", "https://uiet.puchd.ac.in/?page_id=44"),
])
def test_institute_roster_questions_use_public_directory(client, monkeypatch, question, outcome, expected):
    from src import server

    monkeypatch.setattr(server.llm, "generate_answer", lambda *_: pytest.fail("Directory lookup called model"))
    result = client.post("/api/chat", json={"message": question}).json()
    assert result["outcome"] == outcome
    assert result["citations"][0]["source_url"] == expected


def test_uiet_roster_followup_uses_department_directory(monkeypatch):
    from src import server

    monkeypatch.setattr(server, "FACULTY_DIRECTORY", {"fixture": [
        ("Dr. Example", "Professor", "Computer Science & Engineering (CSE), UIET, Panjab University",
         "https://uiet.puchd.ac.in/?page_id=57"),
    ]})
    status, answer, citations = server.direct_answer("CSE", [{"user_message": "i want uiet faculty names ?"}])
    assert status == "complete"
    assert "Dr. Example" in answer
    assert citations[0]["source_url"] == "https://uiet.puchd.ac.in/?page_id=57"
