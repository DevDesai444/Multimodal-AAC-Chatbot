"""3-candidate generation stage.

GEN-02: Primary call uses Groq llama-3.1-8b-instant, temperature=0.4, max_tokens=120.
GEN-03: Three candidates per turn — candidate-1 at T=0.4 (default-accepted), candidates 2-3 at T=0.7 for diversity.
GEN-04: Every call records latency_ms, prompt_tokens, completion_tokens (llm_client logs to outputs/run.log).

Defensive: if any single candidate's LLM call raises, replace it with a polite
fallback string and continue. The caller (orchestrator) gets exactly 3 strings.
"""
from __future__ import annotations
import logging
import time
from typing import TypedDict

from pipeline.config import GEN_TEMP_PRIMARY, GEN_TEMP_DIVERSE, MAX_TOKENS
from pipeline.llm_client import chat_completion

_logger = logging.getLogger("pipeline.generation")

_FALLBACK_CANDIDATE = "[generation unavailable]"


class GenerationResult(TypedDict):
    candidates: list[str]
    total_latency_ms: int
    prompt_tokens: int
    completion_tokens: int


def generate_three_candidates(
    system_message: str,
    user_message: str,
) -> GenerationResult:
    messages = [
        {"role": "system", "content": system_message},
        {"role": "user", "content": user_message},
    ]
    temps = [GEN_TEMP_PRIMARY, GEN_TEMP_DIVERSE, GEN_TEMP_DIVERSE]
    candidates: list[str] = []
    total_latency = 0
    total_prompt_tokens = 0
    total_completion_tokens = 0

    t_wall = time.perf_counter()
    for i, temp in enumerate(temps, start=1):
        try:
            text, lat_ms, p_tok, c_tok = chat_completion(
                messages=messages,
                temperature=temp,
                max_tokens=MAX_TOKENS,
                timeout_s=8.0,
            )
            candidates.append(text.strip() or _FALLBACK_CANDIDATE)
            total_latency += lat_ms
            total_prompt_tokens += p_tok
            total_completion_tokens += c_tok
        except Exception as e:
            _logger.warning("generation candidate %d failed (%s: %s)", i, type(e).__name__, e)
            candidates.append(_FALLBACK_CANDIDATE)

    wall_ms = int((time.perf_counter() - t_wall) * 1000)
    return GenerationResult(
        candidates=candidates,
        total_latency_ms=wall_ms,
        prompt_tokens=total_prompt_tokens,
        completion_tokens=total_completion_tokens,
    )
