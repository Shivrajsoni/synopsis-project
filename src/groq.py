"""Groq chat completions adapter for public PU text and images."""

import logging
import os
import re

import httpx

API_URL = "https://api.groq.com/openai/v1/chat/completions"
TEXT_MODEL = "openai/gpt-oss-20b"
VISION_MODEL = "qwen/qwen3.8-27b"
logger = logging.getLogger(__name__)


def api_key() -> str:
    return os.getenv("GROQ_API_KEY", "").strip()


def generate(payload: dict, model: str, *, image: bool = False, schema: dict | None = None) -> tuple[str, str]:
    parts = payload["contents"][0]["parts"]
    text = "\n".join(part["text"] for part in parts if "text" in part)
    content = text
    if image:
        picture = next(part["inlineData"] for part in parts if "inlineData" in part)
        content = [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": f"data:{picture['mimeType']};base64,{picture['data']}"}},
        ]
    options = {} if image else {
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "pu_answer", "strict": True, "schema": schema,
        }},
        "reasoning_effort": "low",
        "include_reasoning": False,
    }
    response = httpx.post(API_URL, headers={"Authorization": f"Bearer {api_key()}"}, json={
        "model": model,
        "messages": [
            {"role": "system", "content": payload["systemInstruction"]["parts"][0]["text"]},
            {"role": "user", "content": content},
        ],
        "temperature": 0.1,
        "max_completion_tokens": payload["generationConfig"]["maxOutputTokens"],
        **options,
    }, timeout=15.0)
    if response.is_error:
        try:
            code = response.json().get("error", {}).get("code")
        except (ValueError, AttributeError):
            code = None
        if isinstance(code, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,60}", code):
            logger.warning("Groq model=%s status=%d code=%s", model, response.status_code, code)
    response.raise_for_status()
    result = response.json()
    usage = result.get("usage") or {}
    counts = [usage.get(field) for field in ("prompt_tokens", "completion_tokens", "total_tokens")]
    if all(type(count) is int for count in counts):
        logger.info("Groq usage model=%s prompt_tokens=%d completion_tokens=%d total_tokens=%d", model, *counts)
    choice = (result.get("choices") or [{}])[0]
    return (choice.get("message", {}).get("content") or "").strip(), choice.get("finish_reason") or ""
