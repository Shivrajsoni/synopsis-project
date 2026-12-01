"""Access private Supabase history under the caller's own JWT and RLS."""

import os
from uuid import UUID

import httpx
from fastapi import HTTPException


def public_config() -> dict[str, str] | None:
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
    if url and key.startswith("sb_publishable_"):
        return {"url": url, "publishable_key": key}
    return None


class ConversationHistory:
    def __init__(self, authorization: str | None):
        config = public_config()
        if not config:
            raise HTTPException(503, "Saved chats are unavailable.")
        if not authorization or not authorization.startswith("Bearer "):
            raise HTTPException(401, "Sign in to use saved chats.")
        self.endpoint = config["url"] + "/rest/v1"
        self.headers = {"apikey": config["publishable_key"], "Authorization": authorization}

    async def load_context(self, conversation_id: UUID) -> list[dict]:
        async with httpx.AsyncClient(timeout=8.0, headers=self.headers) as client:
            try:
                response = await client.get(
                    self.endpoint + "/conversations",
                    params={
                        "id": f"eq.{conversation_id}",
                        "select": "id,conversation_turns(user_message,assistant_message)",
                        "conversation_turns.outcome": "eq.complete",
                        "conversation_turns.order": "created_at.desc,id.desc",
                        "conversation_turns.limit": 3,
                    },
                )
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (401, 403):
                    raise HTTPException(401, "Sign in again to use saved chats.") from exc
                raise HTTPException(503, "Could not load the saved chat.") from exc
            except httpx.RequestError as exc:
                raise HTTPException(503, "Could not reach saved chats.") from exc
        rows = response.json()
        if not rows:
            raise HTTPException(404, "Conversation not found.")
        return list(reversed(rows[0]["conversation_turns"]))

    async def create(self, title: str) -> UUID:
        try:
            async with httpx.AsyncClient(timeout=8.0, headers=self.headers) as client:
                response = await client.post(
                    self.endpoint + "/conversations", params={"select": "id"},
                    headers={"Prefer": "return=representation"}, json={"title": title},
                )
                response.raise_for_status()
            return UUID(response.json()[0]["id"])
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code in (401, 403):
                raise HTTPException(401, "Sign in again to use saved chats.") from exc
            raise HTTPException(503, "Could not create a saved chat.") from exc
        except (httpx.RequestError, ValueError, IndexError, KeyError) as exc:
            raise HTTPException(503, "Could not create a saved chat.") from exc

    async def save_turn(self, conversation_id: UUID, turn: dict) -> str:
        async with httpx.AsyncClient(timeout=8.0, headers=self.headers) as client:
            response = await client.post(
                self.endpoint + "/conversation_turns",
                params={"select": "id"},
                headers={"Prefer": "return=representation"},
                json={"conversation_id": str(conversation_id), **turn},
            )
            response.raise_for_status()
            return response.json()[0]["id"]

    async def save_feedback(self, turn_id: UUID, feedback: int | None, reason: str | None) -> None:
        try:
            async with httpx.AsyncClient(timeout=6.0, headers=self.headers) as client:
                response = await client.patch(
                    self.endpoint + "/conversation_turns",
                    params={"id": f"eq.{turn_id}", "select": "id"},
                    headers={"Prefer": "return=representation"},
                    json={"feedback": feedback, "feedback_reason": reason},
                )
                response.raise_for_status()
                if not response.json():
                    raise HTTPException(404, "This answer is unavailable for feedback.")
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 401:
                raise HTTPException(401, "Sign in again to leave feedback.") from exc
            raise HTTPException(503, "Could not save feedback. Try again.") from exc
        except (httpx.RequestError, ValueError) as exc:
            raise HTTPException(503, "Could not save feedback. Try again.") from exc
