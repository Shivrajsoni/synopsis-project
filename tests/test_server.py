"""Tests for FastAPI Web Server endpoints."""
import pytest
from starlette.testclient import TestClient

from src.server import app


@pytest.fixture
def client():
    return TestClient(app)

def test_root_endpoint(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Panjab University" in response.text

def test_stats_endpoint(client):
    response = client.get("/api/stats")
    assert response.status_code == 200
    data = response.json()
    assert "vector_count" in data
    assert data["vector_count"] >= 600
    assert "processed_documents" in data

def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data


def test_gemini_chat_endpoints(client, monkeypatch):
    import json

    import httpx

    from src import gemini, server

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    monkeypatch.setattr(server.retriever, "retrieve", lambda **kwargs: [])
    monkeypatch.setattr(server.cache, "get", lambda *args, **kwargs: None)
    monkeypatch.setattr(server.cache, "set", lambda *args, **kwargs: None)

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
    monkeypatch.setattr(server.retriever, "retrieve", lambda **kwargs: [])
    assert client.get("/api/health").json()["status"] == "degraded"
    assert "no source excerpts" in client.post("/api/chat", json={"message": "test"}).json()["answer"]
    assert "no source excerpts" in client.post("/api/chat/stream", json={"message": "test"}).text
