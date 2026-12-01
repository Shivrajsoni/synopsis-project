"""Select the inference provider while keeping the chat and evidence pipeline shared."""

import json
import os
import re
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

from src import gemini, groq
from src.evidence import EVIDENCE_MARKER

OLLAMA_ROOT = "http://127.0.0.1:11434"


class SourceQuote(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    document: int = Field(ge=1, description="The number of a document cited inline.")
    quote: str = Field(min_length=24, description="An exact supporting phrase from the excerpt.")


class LocalAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    sources: list[SourceQuote]
    status: Literal["answered", "clarify", "abstain"]
    answer: str = Field(min_length=1, description="Answer in Markdown based on the selected quotes.")


LOCAL_ANSWER_SCHEMA = LocalAnswer.model_json_schema()


def unpack_local_answer(raw: str) -> str:
    reply = LocalAnswer.model_validate_json(raw)
    if not reply.answer.strip() or EVIDENCE_MARKER in reply.answer:
        raise ValueError("Invalid local answer.")
    answer = re.sub(r"\[Document[^\S\r\n]+(\d{1,3})\]", r"[Document \1]", reply.answer.strip())
    answer = re.sub(r"【(\d{1,3})】", r"[Document \1]", answer)
    answer = re.sub(r"\n[ \t]*\n((?:\[Document \d+\][ \t]*)+)(?=\n|$)", r" \1", answer)
    if reply.status == "answered" and reply.sources:
        # The structured source list applies to this answer. The server still checks every exact quote.
        references = " ".join(f"[Document {number}]" for number in dict.fromkeys(
            source.document for source in reply.sources
        ) if f"[Document {number}]" not in answer)
        if references:
            answer += " " + references
    return answer.rstrip() + EVIDENCE_MARKER + json.dumps(reply.model_dump(exclude={"answer"}))


def provider() -> str:
    value = os.getenv("PU_LLM_PROVIDER", "gemini").strip().lower()
    if value not in {"gemini", "ollama", "groq"}:
        raise ValueError("PU_LLM_PROVIDER must be gemini, groq, or ollama.")
    return value


def model_name() -> str:
    if provider() == "gemini":
        return gemini.model_name()
    if provider() == "groq":
        return groq.TEXT_MODEL
    model = os.getenv("PU_OLLAMA_MODEL", "").strip() or "qwen2.5:3b"
    if "cloud" in model.lower():
        raise ValueError("Choose a local Ollama model.")
    return model


def configured() -> bool:
    return provider() == "ollama" or bool(groq.api_key() if provider() == "groq" else gemini.api_key())


def ready() -> bool:
    if provider() != "ollama":
        return configured()
    try:
        response = httpx.post(f"{OLLAMA_ROOT}/api/show", json={"model": model_name()}, timeout=1.5)
        return response.is_success
    except (httpx.HTTPError, ValueError):
        return False


def chat_models() -> tuple[str, ...]:
    return gemini.chat_models() if provider() == "gemini" else (model_name(),)


def ollama_payload(payload: dict, model: str, *, stream: bool) -> dict:
    instructions = payload["systemInstruction"]["parts"][0]["text"]
    parts = payload["contents"][0]["parts"]
    user = {"role": "user", "content": "\n".join(part["text"] for part in parts if "text" in part)}
    config = payload["generationConfig"]
    return {
        "model": model,
        "messages": [{"role": "system", "content": instructions}, user],
        "stream": stream,
        "format": LOCAL_ANSWER_SCHEMA,
        "keep_alive": "10m",
        "options": {
            "temperature": config["temperature"],
            "num_predict": config["maxOutputTokens"],
            "num_ctx": 8192,
        },
    }


def generate_answer(payload: dict, model: str) -> str:
    if provider() == "gemini":
        return gemini.generate_answer(payload, model, gemini.api_key())
    if provider() == "groq":
        answer, reason = groq.generate(payload, model, schema=LOCAL_ANSWER_SCHEMA)
        return unpack_local_answer(answer) if reason == "stop" else ""
    response = httpx.post(
        f"{OLLAMA_ROOT}/api/chat",
        json=ollama_payload(payload, model, stream=False),
        timeout=60.0,
    )
    response.raise_for_status()
    token, reason = ollama_answer(response.json())
    return unpack_local_answer(token) if reason == "STOP" else ""


def ollama_answer(chunk: dict) -> tuple[str, str | None]:
    if chunk.get("error"):
        raise ValueError("Ollama generation failed.")
    reason = None
    if chunk.get("done"):
        reason = {"stop": "STOP", "length": "MAX_TOKENS"}.get(chunk.get("done_reason"), "ERROR")
    return chunk.get("message", {}).get("content", ""), reason


async def stream_answer(payload: dict, model: str):
    if provider() == "groq":
        from starlette.concurrency import run_in_threadpool

        answer = await run_in_threadpool(generate_answer, payload, model)
        yield answer, "STOP" if answer else "ERROR"
        return
    local = provider() == "ollama"
    if local:
        url = f"{OLLAMA_ROOT}/api/chat"
        options = {"json": ollama_payload(payload, model, stream=True)}
    else:
        url = f"{gemini.API_ROOT}/models/{model}:streamGenerateContent"
        options = {
            "params": {"alt": "sse"}, "headers": {"x-goog-api-key": gemini.api_key()},
            "json": payload,
        }
    local_parts = []
    async with httpx.AsyncClient(timeout=60.0 if local else 20.0) as client:
        async with client.stream("POST", url, **options) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if local and line:
                    token, reason = ollama_answer(json.loads(line))
                    local_parts.append(token)
                    if reason:
                        # Buffer structured local output so raw or truncated JSON cannot enter chat.
                        yield unpack_local_answer("".join(local_parts)) if reason == "STOP" else "", reason
                elif not local and line.startswith("data:"):
                    yield gemini.answer_parts(json.loads(line[5:]))
