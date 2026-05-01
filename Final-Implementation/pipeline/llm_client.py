"""Groq SDK wrapper. Records latency + token counts. Reads GROQ_API_KEY from env."""
import os
import time
import json
import logging
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from pipeline import config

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
