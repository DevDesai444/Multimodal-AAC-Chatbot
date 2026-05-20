"""Groq SDK wrapper. Records latency + token counts. Reads GROQ_API_KEY from env."""
import asyncio
import os
import time
import json
import logging
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from pipeline import config
# Phase 3 BON-01: timeout source is perception.config.LATENCY_GREEN_MS, the
# same constant the inspector latency-chip threshold reads. The CONTEXT.md
# decision said "reuse pipeline.config.LATENCY_GREEN_MS" but the actual
# constant lives in perception/config.py — this import is the canonical
# source so a reviewer doesn't accidentally flip it.
from perception import config as p_config

# Load .env from the Final-Implementation/ root once at import time.
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if _ENV_PATH.exists():
    load_dotenv(_ENV_PATH)

_LOG_PATH = Path(__file__).resolve().parent.parent / config.RUN_LOG_PATH.lstrip("./")
_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)

_logger = logging.getLogger("pipeline.llm_client")

_client = None  # lazy-init Groq client


def _get_client():
    global _client
    if _client is None:
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GROQ_API_KEY not set. Copy .env.example to .env and fill in your key."
            )
        from groq import Groq
        _client = Groq(api_key=api_key)
    return _client


def chat_completion(
    messages: list[dict],
    temperature: float = 0.4,
    max_tokens: int = 120,
    model: Optional[str] = None,
    timeout_s: float = 5.0,
) -> tuple[str, int, int, int]:
    """Call Groq chat.completions.create and return (text, latency_ms, prompt_tokens, completion_tokens).

    Raises on network/auth errors. Caller decides how to fall back.
    """
    model = model or config.LLM_MODEL
    client = _get_client()
    t0 = time.perf_counter()
    resp = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout_s,
    )
    latency_ms = int((time.perf_counter() - t0) * 1000)
    text = resp.choices[0].message.content or ""
    prompt_tokens = getattr(resp.usage, "prompt_tokens", 0) or 0
    completion_tokens = getattr(resp.usage, "completion_tokens", 0) or 0

    # Append one JSON line to outputs/run.log per call.
    record = {
        "ts": time.time(),
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "latency_ms": latency_ms,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "fallback_used": False,
    }
    try:
        with open(_LOG_PATH, "a") as f:
            f.write(json.dumps(record) + "\n")
    except OSError:
        pass  # Logging best-effort; never break the call.

    return text, latency_ms, prompt_tokens, completion_tokens


# ----------------------------------------------------------------------
# Phase 3 BON-01 — latency-optimised fallback
# ----------------------------------------------------------------------

def _log_fallback_event(primary_model: str, fallback_model: str, primary_timeout_s: float) -> None:
    """Append a single bon01_fallback event line to outputs/run.log. Best-effort."""
    record = {
        "ts": time.time(),
        "event": "bon01_fallback",
        "primary_model": primary_model,
        "fallback_model": fallback_model,
        "primary_timeout_s": primary_timeout_s,
    }
    try:
        with open(_LOG_PATH, "a") as f:
            f.write(json.dumps(record) + "\n")
    except OSError:
        pass


def chat_completion_with_fallback(
    messages: list[dict],
    temperature: float = 0.4,
    max_tokens: int = 120,
    primary_model: Optional[str] = None,
    fallback_model: Optional[str] = None,
    timeout_s: Optional[float] = None,
) -> tuple[str, int, int, int, bool, Optional[str]]:
    """BON-01 latency-optimised fallback wrapper around chat_completion.

    Wraps the blocking primary `chat_completion` call inside
    `asyncio.wait_for(asyncio.to_thread(...), timeout=timeout_s)`. On
    `asyncio.TimeoutError`, re-issues to `fallback_model` synchronously
    (no second timeout wrapper — the fallback model has its own latency
    floor; callers get the best-effort answer rather than a second cancel).

    Args:
        messages: chat-completion message list (passed through).
        temperature: generation temperature (passed through).
        max_tokens: max generation tokens (passed through).
        primary_model: defaults to config.LLM_MODEL.
        fallback_model: defaults to config.FALLBACK_LLM_MODEL.
        timeout_s: defaults to perception.config.LATENCY_GREEN_MS / 1000.0.

    Returns:
        (text, latency_ms, prompt_tokens, completion_tokens,
         fallback_used, fallback_model_used).

    Raises:
        RuntimeError("BON-01 fallback also failed: ...") when both the primary
        path times out AND the fallback call itself raises. Generation.py's
        existing try/except will substitute _FALLBACK_CANDIDATE for the slot.
    """
    primary_model = primary_model or config.LLM_MODEL
    fallback_model = fallback_model or config.FALLBACK_LLM_MODEL
    if timeout_s is None:
        # Read at call time (NOT module-import time) so tests can monkeypatch
        # perception.config.LATENCY_GREEN_MS to a small value to exercise the
        # fallback path without waiting 6 s.
        timeout_s = p_config.LATENCY_GREEN_MS / 1000.0

    async def _run_primary() -> tuple[str, int, int, int]:
        return await asyncio.to_thread(
            chat_completion,
            messages,
            temperature,
            max_tokens,
            primary_model,
            timeout_s + 2.0,  # Groq-side timeout slightly longer than wait_for budget.
        )

    async def _wait_for_primary() -> tuple[str, int, int, int]:
        return await asyncio.wait_for(_run_primary(), timeout=timeout_s)

    try:
        text, latency_ms, p_tok, c_tok = asyncio.run(_wait_for_primary())
        return text, latency_ms, p_tok, c_tok, False, None
    except asyncio.TimeoutError:
        _logger.warning(
            "BON-01 fallback fired: primary=%s exceeded %.2fs, retrying with %s",
            primary_model, timeout_s, fallback_model,
        )
        _log_fallback_event(primary_model, fallback_model, timeout_s)
        try:
            text, latency_ms, p_tok, c_tok = chat_completion(
                messages,
                temperature,
                max_tokens,
                model=fallback_model,
                timeout_s=timeout_s + 2.0,
            )
            return text, latency_ms, p_tok, c_tok, True, fallback_model
        except Exception as e:
            raise RuntimeError(
                f"BON-01 fallback also failed: {type(e).__name__}: {e}"
            ) from e
