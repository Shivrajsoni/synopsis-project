"""Verified, quota-limited access for the signed-in, single-host pilot."""

import hashlib
import json
import logging
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import httpx
from fastapi import Header, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from src.config import DATA_DIR
from src.conversations import public_config

MINUTE = 60
DAY = 86400


def enabled() -> bool:
    return os.getenv("PU_PILOT_MODE") == "1"


def positive_setting(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive.")
    return value


def limits() -> dict:
    return {
        "ip_minute": positive_setting("PU_PILOT_IP_PER_MINUTE", 10),
        "ip_day": positive_setting("PU_PILOT_IP_PER_DAY", 60),
        "account_minute": positive_setting("PU_PILOT_ACCOUNT_PER_MINUTE", 4),
        "account_day": positive_setting("PU_PILOT_ACCOUNT_PER_DAY", 20),
        "provider_minute": positive_setting("PU_PILOT_PROVIDER_PER_MINUTE", 8),
        "provider_day": positive_setting("PU_PILOT_PROVIDER_PER_DAY", 100),
    }


def quota_path() -> Path:
    return Path(os.getenv("PU_QUOTA_DB", str(DATA_DIR / "pilot_quota.sqlite3")))


def validate_settings() -> None:
    if not enabled():
        return
    if not public_config():
        raise RuntimeError("Signed-in pilot mode requires Supabase configuration.")
    from src import gemini, llm

    if (llm.provider() == "gemini" or (llm.provider() != "groq" and os.getenv("PU_ENABLE_IMAGE_UPLOADS") == "1")) and any(
        model not in {"gemini-3.6-flash", "gemini-3.1-flash-lite"} for model in gemini.chat_models()
    ):
        raise ValueError("Pilot mode requires the configured free-tier text models.")
    limits()
    quota_path().parent.mkdir(parents=True, exist_ok=True)


def reserve(budgets: list[tuple[str, int, int]]) -> tuple[int, int, str] | None:
    """Reserve all applicable counters together, returning the wait on denial."""
    path = quota_path()
    now = int(time.time())
    with closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS quotas (
            scope TEXT NOT NULL, window INTEGER NOT NULL, expires INTEGER NOT NULL, used INTEGER NOT NULL,
            PRIMARY KEY (scope, window))""")
        db.execute("CREATE INDEX IF NOT EXISTS quotas_expiry ON quotas(expires)")
        db.execute("DELETE FROM quotas WHERE expires <= ?", (now,))
        windows = [(scope, period, now - now % period + period, limit) for scope, period, limit in budgets]
        denial = None
        for scope, period, expires, limit in windows:
            row = db.execute("SELECT used FROM quotas WHERE scope = ? AND window = ?", (scope, period)).fetchone()
            if row and row[0] >= limit:
                wait = expires - now
                if denial is None or wait > denial[0]:
                    denial = (wait, period, scope.split(":", 1)[0])
        if denial:
            return denial
        db.executemany(
            """INSERT INTO quotas(scope, window, expires, used) VALUES (?, ?, ?, 1)
               ON CONFLICT(scope, window) DO UPDATE SET used = used + 1""",
            [(scope, period, expires) for scope, period, expires, _ in windows],
        )
    return None


async def consume(budgets: list[tuple[str, int, int]]) -> None:
    try:
        denial = await run_in_threadpool(reserve, budgets)
    except sqlite3.Error as exc:
        raise HTTPException(503, "Chat limits are temporarily unavailable.", headers={"Retry-After": "5"}) from exc
    if denial:
        retry, period, scope = denial
        window = "daily" if period == DAY else "per-minute"
        messages = {
            "account": f"You’ve reached your account’s {window} chat limit.",
            "image": "You’ve reached your account’s daily image limit.",
            "ip": f"This network has reached its {window} chat limit.",
            "provider": f"The assistant has reached its shared {window} request limit.",
        }
        raise HTTPException(429, messages.get(scope, "The chat request limit has been reached."),
                            headers={"Retry-After": str(retry)})


async def admission(request: Request, authorization: str | None = Header(default=None)) -> None:
    if not enabled():
        return
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Sign in to use the PU Assistant.")
    config = public_config()
    if not config:
        raise HTTPException(503, "Account verification is unavailable.")
    settings = limits()
    ip = request.client.host if request.client else "unknown"
    ip_digest = hashlib.sha256(ip.encode()).hexdigest()
    network_budgets = [
        (f"ip:{ip_digest}", MINUTE, settings["ip_minute"]),
        (f"ip:{ip_digest}", DAY, settings["ip_day"]),
    ]
    # Keep the regular pre-auth network gate except on an explicitly configured local test host.
    # ChatLimits still applies before authentication on the local host.
    test_email = os.getenv("PU_LOCAL_TEST_ACCOUNT_EMAIL", "").strip().casefold()
    local_test_host = bool(test_email) and ip in {"127.0.0.1", "::1"} and not os.getenv("PU_TRUSTED_PROXIES")
    if not local_test_host:
        await consume(network_budgets)
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            response = await client.get(config["url"] + "/auth/v1/user", headers={
                "apikey": config["publishable_key"], "Authorization": authorization,
            })
            if response.status_code in (401, 403):
                raise HTTPException(401, "Sign in again to use the PU Assistant.")
            response.raise_for_status()
            user = response.json()
            account = user["id"]
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        status = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        logging.getLogger(__name__).warning("Account verification failed (%s, status=%s)", type(exc).__name__, status)
        raise HTTPException(503, "Could not verify your account.") from exc
    account_digest = hashlib.sha256(account.encode()).hexdigest()
    request.state.pilot_account = account_digest
    tester = bool(local_test_host and user.get("email_confirmed_at") and
                  str(user.get("email", "")).strip().casefold() == test_email)
    request.state.pilot_test_account = tester
    if tester:
        await consume([
            (f"account:{account_digest}", MINUTE, max(8, settings["account_minute"])),
            (f"account:{account_digest}", DAY, max(100, settings["account_day"])),
        ])
        return
    if local_test_host:
        await consume(network_budgets)
    await consume([
        (f"account:{account_digest}", MINUTE, settings["account_minute"]),
        (f"account:{account_digest}", DAY, settings["account_day"]),
    ])


async def reserve_provider_attempt(payload: dict, *, image: bool = False) -> None:
    if not enabled():
        return
    if not image and len(json.dumps(payload, ensure_ascii=False).encode()) > 32768:
        raise HTTPException(413, "The prompt exceeds the free chat input budget.")
    settings = limits()
    await consume([
        ("provider", MINUTE, settings["provider_minute"]),
        ("provider", DAY, settings["provider_day"]),
    ])
