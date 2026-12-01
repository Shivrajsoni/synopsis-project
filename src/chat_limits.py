"""Per-process request and work budgets for the two chat endpoints."""

import asyncio
import math
import os
import time
from collections import deque

from starlette.responses import JSONResponse

from src.image_input import MAX_IMAGE_BODY


class ChatLimits:
    def __init__(
        self, app, *, per_client=None, overall=None, in_flight=None, window_seconds=60, max_body=32768,
    ):
        self.app = app
        self.per_client = per_client if per_client is not None else int(os.getenv("PU_CHAT_PER_MINUTE", "12"))
        self.overall = overall if overall is not None else int(os.getenv("PU_CHAT_TOTAL_PER_MINUTE", "60"))
        self.max_in_flight = in_flight if in_flight is not None else int(os.getenv("PU_CHAT_CONCURRENCY", "4"))
        if min(self.per_client, self.overall, self.max_in_flight, window_seconds, max_body) <= 0:
            raise ValueError("Chat limits must be positive.")
        self.window = window_seconds
        self.max_body = max_body
        self.attempts = deque()
        self.clients = {}
        self.active = 0

    def admit(self, client):
        now = time.monotonic()
        while self.attempts and self.attempts[0][0] <= now - self.window:
            _, expired = self.attempts.popleft()
            recent = self.clients[expired]
            recent.popleft()
            if not recent:
                del self.clients[expired]
        recent = self.clients.get(client)
        if recent and len(recent) >= self.per_client:
            return 429, math.ceil(recent[0] + self.window - now)
        if len(self.attempts) >= self.overall:
            return 429, math.ceil(self.attempts[0][0] + self.window - now)
        self.attempts.append((now, client))
        self.clients.setdefault(client, deque()).append(now)
        if self.active >= self.max_in_flight:
            return 503, 2
        return None

    async def __call__(self, scope, receive, send):
        path = scope.get("path", "").rstrip("/")
        if not (
            scope["type"] == "http" and scope["method"] == "POST"
            and path in {"/api/chat", "/api/chat/stream", "/api/chat/image"}
        ):
            await self.app(scope, receive, send)
            return

        async def reject(status, detail, retry=None):
            headers = {"Retry-After": str(retry)} if retry is not None else None
            await JSONResponse({"detail": detail}, status_code=status, headers=headers)(scope, receive, send)

        peer = scope.get("client")
        problem = self.admit(peer[0] if peer else "unknown")
        if problem:
            status, retry = problem
            detail = "Too many chat requests." if status == 429 else "The assistant is busy."
            await reject(status, detail, retry)
            return

        self.active += 1
        try:
            body = bytearray()
            max_body = MAX_IMAGE_BODY if path == "/api/chat/image" else self.max_body
            deadline = time.monotonic() + (12 if path == "/api/chat/image" else 5)
            while True:
                try:
                    event = await asyncio.wait_for(receive(), max(0.01, deadline - time.monotonic()))
                except asyncio.TimeoutError:
                    await reject(408, "The chat request took too long to arrive.")
                    return
                if event["type"] == "http.disconnect":
                    return
                chunk = event.get("body", b"")
                if len(body) + len(chunk) > max_body:
                    await reject(413, "The chat request is too large.")
                    return
                body.extend(chunk)
                if not event.get("more_body"):
                    break

            async def replay():
                nonlocal body
                if body is None:
                    return await receive()
                event = {"type": "http.request", "body": bytes(body), "more_body": False}
                body = None
                return event

            await self.app(scope, replay, send)
        finally:
            self.active -= 1
