"""Tests for FastAPI Web Server endpoints."""
from uuid import uuid4

import pytest
from starlette.testclient import TestClient

from src.server import app


@pytest.fixture
def client():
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
        "text": "PU publishes admissions notices.",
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
    assert [event["type"] for event in events] == ["citations", "token", "done"]
    assert events[1]["token"] == "Gemini answer"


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
    assert [event["type"] for event in events] == ["conversation", "citations", "token", "saved", "done"]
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
