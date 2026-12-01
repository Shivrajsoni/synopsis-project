"""Gemini REST configuration and response parsing."""

import os

import httpx
from dotenv import load_dotenv

from src.config import PROJECT_ROOT

load_dotenv(PROJECT_ROOT / ".env")

DEFAULT_MODEL = "gemini-3.1-flash-lite"
API_ROOT = "https://generativelanguage.googleapis.com/v1beta"


def model_name() -> str:
    return os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL


def chat_models() -> tuple[str, ...]:
    primary = model_name()
    fallback = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-3.1-flash-lite").strip()
    return (primary, fallback) if fallback and fallback != primary else (primary,)


def retryable(error: httpx.HTTPError) -> bool:
    if isinstance(error, httpx.HTTPStatusError):
        return error.response.status_code in {429, 500, 502, 503, 504}
    return isinstance(error, (httpx.TimeoutException, httpx.ConnectError))


def api_key() -> str:
    return os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip()


def answer_parts(response: dict) -> tuple[str, str | None]:
    candidates = response.get("candidates") or []
    if not candidates:
        return "", None
    candidate = candidates[0]
    parts = candidate.get("content", {}).get("parts", [])
    return "".join(part.get("text", "") for part in parts if not part.get("thought")), candidate.get("finishReason")


def generate_answer(payload: dict, model: str, key: str) -> str:
    if not key:
        return ""
    response = httpx.post(
        f"{API_ROOT}/models/{model}:generateContent",
        headers={"x-goog-api-key": key},
        json=payload,
        timeout=20.0,
    )
    response.raise_for_status()
    answer, finish_reason = answer_parts(response.json())
    return answer.strip() if finish_reason in {"STOP", "MAX_TOKENS"} else ""
