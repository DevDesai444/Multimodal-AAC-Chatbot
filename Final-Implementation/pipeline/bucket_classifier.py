"""One-shot Groq classifier mapping an arbitrary text chunk to one of the 5
locked buckets (D-08, post-pivot Plan 02-04).

This module preserves the Phase 1 pipeline shape (3-class intent -> 5-bucket
retrieval -> rerank -> composer -> Groq generation) with zero downstream
changes. Each chunk gets a single Groq call (~50 ms, see D-09); the result
is cached per chunk in <folder>/.aac_index.json by pipeline.ingest (Plan
02-06) so re-opens are free.

Output domain is locked to ``pipeline.config.BUCKETS``. On parse failure,
unknown-label response, timeout, or any LLM exception, the classifier
falls back to a deterministic default bucket (``'preferences'``) and logs
the fallback to outputs/run.log via pipeline.llm_client's logging path.
The fallback choice is ``'preferences'`` because preferences is the most
generic bucket -- open-ended user statements about what they like / want
are the modal case for orphan chunks.

REQ-IDs touched: post-pivot UI-04 robustness (the partner-input form's
end-to-end retrieval depends on every chunk having a valid bucket).
"""
from __future__ import annotations

import json
import logging
from typing import Final

from pipeline.config import BUCKETS, LLM_MODEL

_logger = logging.getLogger("pipeline.bucket_classifier")

# When the LLM call fails / returns garbage / returns a label outside
# BUCKETS, this is the deterministic fallback. See module docstring for
# rationale.
FALLBACK_BUCKET: Final[str] = "preferences"

# Bound on chunk text length passed to Groq. Long chunks waste tokens and
# the first ~600 chars are sufficient for bucket-level signal.
MAX_CHUNK_CHARS_FOR_CLASSIFY: Final[int] = 600

# Compact one-shot system prompt. Returns JSON ``{"bucket": "<name>"}`` so
# downstream parsing is trivial.
_SYSTEM_PROMPT = (
    "You classify a single text chunk from a personal AAC user document into "
    "exactly ONE of these 5 buckets:\n"
    "  - family        : people, relationships, household, pets, kin\n"
    "  - medical       : conditions, medications, providers, appointments, equipment, directives\n"
    "  - daily_routine : schedules, time-of-day activities, caregivers, recurring habits\n"
    "  - preferences   : likes, dislikes, hobbies, favourite media, food, tastes, personality\n"
    "  - social        : friends, colleagues, neighbours, clubs, group activities (NOT family)\n"
    "Reply ONLY with valid JSON: {\"bucket\": \"<one of the 5 names above>\"}. "
    "No prose, no code fences, no explanation."
)


def classify_chunk(chunk_text: str) -> str:
    """Return one of ``pipeline.config.BUCKETS`` for ``chunk_text``.

    Single Groq call against ``pl_config.LLM_MODEL`` (``llama-3.1-8b-instant``).
    On any failure (network, parse, unknown label) returns ``FALLBACK_BUCKET``
    and logs a warning so the operator can see classification health.
    """
    if not chunk_text or not chunk_text.strip():
        _logger.warning(
            "Empty chunk passed to classify_chunk; returning %s", FALLBACK_BUCKET
        )
        return FALLBACK_BUCKET

    text = chunk_text[:MAX_CHUNK_CHARS_FOR_CLASSIFY]
    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": f"CHUNK:\n{text}"},
    ]

    try:
        # Lazy import so the test suite can monkeypatch chat_completion without
        # paying the import cost when the module is touched but not used. Also
        # keeps `import pipeline.bucket_classifier` cheap and side-effect-free
        # (no Groq SDK pulled into sys.modules at import time).
        from pipeline.llm_client import chat_completion
        raw, _latency_ms, _pt, _ct = chat_completion(
            messages,
            temperature=0.0,        # classification: deterministic
            max_tokens=24,          # plenty for {"bucket": "daily_routine"}
            model=LLM_MODEL,
            timeout_s=5.0,
        )
    except Exception as exc:  # noqa: BLE001 -- network, auth, timeout, anything
        _logger.warning(
            "Bucket classifier LLM call failed (%s); falling back to %s",
            exc,
            FALLBACK_BUCKET,
        )
        return FALLBACK_BUCKET

    label = _parse_label(raw)
    if label not in BUCKETS:
        _logger.warning(
            "Bucket classifier returned non-bucket label %r (raw=%r); "
            "falling back to %s",
            label,
            raw,
            FALLBACK_BUCKET,
        )
        return FALLBACK_BUCKET
    return label


def _parse_label(raw: str) -> str | None:
    """Parse ``{"bucket": "<name>"}`` from raw model output.

    Tolerant of: leading/trailing whitespace, code fences, single quotes,
    or extra prose around the JSON object. Returns the bucket string on
    success, ``None`` on parse failure.
    """
    if not raw:
        return None
    s = raw.strip()
    # Strip leading/trailing markdown fences if present
    if s.startswith("```"):
        s = s.strip("`")
        # Drop optional language tag like ```json
        if "\n" in s:
            s = s.split("\n", 1)[1]
        s = s.strip("`").strip()
    # Try to locate the first `{` and last `}` and slice
    lb = s.find("{")
    rb = s.rfind("}")
    if lb == -1 or rb == -1 or rb <= lb:
        return None
    candidate = s[lb : rb + 1]
    try:
        parsed = json.loads(candidate.replace("'", '"'))
    except (json.JSONDecodeError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    label = parsed.get("bucket")
    if not isinstance(label, str):
        return None
    return label.strip().lower()
