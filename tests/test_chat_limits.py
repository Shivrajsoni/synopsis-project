import asyncio

import httpx
from starlette.responses import PlainTextResponse
from starlette.testclient import TestClient

from src.chat_limits import ChatLimits


async def stub(scope, receive, send):
    await PlainTextResponse("ok")(scope, receive, send)


def test_same_client_shares_budget_across_chat_endpoints(monkeypatch):
    now = 100
    monkeypatch.setattr("src.chat_limits.time.monotonic", lambda: now)
    client = TestClient(ChatLimits(stub, per_client=2, overall=5))
    assert client.post("/api/chat").status_code == 200
    assert client.post("/api/chat/stream").status_code == 200
    response = client.post("/api/chat")
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "60"
    assert client.get("/api/health").status_code == 200
    now += 61
    assert client.post("/api/chat").status_code == 200


def test_global_budget_is_shared_by_clients():
    app = ChatLimits(stub, per_client=2, overall=1)
    assert TestClient(app, client=("1.2.3.4", 100)).post("/api/chat").status_code == 200
    assert TestClient(app, client=("1.2.3.5", 100)).post("/api/chat").status_code == 429


def test_body_size_limit():
    client = TestClient(ChatLimits(stub, max_body=8))
    assert client.post("/api/chat", content=b"123456789").status_code == 413


def test_concurrency_slot_stays_reserved_until_stream_finishes():
    async def scenario():
        started, release = asyncio.Event(), asyncio.Event()

        async def stream(scope, receive, send):
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"first", "more_body": True})
            started.set()
            await release.wait()
            await send({"type": "http.response.body", "body": b"last"})

        transport = httpx.ASGITransport(app=ChatLimits(stream, in_flight=1))
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            task = asyncio.create_task(client.post("/api/chat/stream"))
            await started.wait()
            assert (await client.post("/api/chat")).status_code == 503
            release.set()
            assert (await task).text == "firstlast"
            assert (await client.post("/api/chat")).status_code == 200

    asyncio.run(scenario())
