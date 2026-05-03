"""Mock-Groq tests for pipeline.bucket_classifier (Plan 02-04).

Validates the D-08 contract: classify_chunk returns a label that is
ALWAYS in pipeline.config.BUCKETS, even on parse failure / unknown
label / network exception. Fallback bucket is FALLBACK_BUCKET.

Does NOT touch the real Groq API. Monkeypatches the chat_completion
symbol on pipeline.llm_client -- relies on Plan 02-04 Task 1's
"import inside function" structure for the patch to take effect.

REQ-IDs touched: post-pivot UI-04 robustness.
"""
from __future__ import annotations

import sys

import pytest

from pipeline.bucket_classifier import (
    FALLBACK_BUCKET,
    MAX_CHUNK_CHARS_FOR_CLASSIFY,
    _parse_label,
    classify_chunk,
)
from pipeline.config import BUCKETS


# ---- mocking helper ----------------------------------------------------


class _MockChatCompletion:
    """Records calls and returns a configurable raw string (or raises)."""

    def __init__(self, raw=None, exc=None):
        self.raw = raw
        self.exc = exc
        self.calls: list[dict] = []

    def __call__(
        self,
        messages,
        temperature=0.0,
        max_tokens=24,
        model=None,
        timeout_s=5.0,
    ):
        self.calls.append(
            {
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "model": model,
                "timeout_s": timeout_s,
            }
        )
        if self.exc is not None:
            raise self.exc
        # (text, latency_ms, prompt_tokens, completion_tokens) per
        # pipeline.llm_client.chat_completion's documented return shape.
        return (self.raw, 50, 100, 4)


@pytest.fixture
def patch_chat(monkeypatch):
    """Yield a factory that installs a mock chat_completion on the llm_client module.

    classify_chunk does ``from pipeline.llm_client import chat_completion``
    INSIDE its body, so we patch the symbol on pipeline.llm_client itself
    -- the lookup happens at call time, picking up the monkeypatched name.
    """

    def install(raw=None, exc=None):
        mock = _MockChatCompletion(raw=raw, exc=exc)
        monkeypatch.setattr("pipeline.llm_client.chat_completion", mock)
        return mock

    return install


# ---- happy path --------------------------------------------------------


def test_classify_returns_family_on_clean_json(patch_chat):
    patch_chat(raw='{"bucket": "family"}')
    assert classify_chunk("My wife Sam works at OHSU.") == "family"


@pytest.mark.parametrize("bucket", BUCKETS)
def test_all_five_buckets_round_trip(patch_chat, bucket):
    patch_chat(raw=f'{{"bucket": "{bucket}"}}')
    assert classify_chunk("synthetic chunk text") == bucket


def test_tolerates_code_fences_and_whitespace(patch_chat):
    patch_chat(raw=' ```json\n{"bucket": "medical"}\n``` ')
    assert classify_chunk("Riluzole 50mg twice daily") == "medical"


def test_tolerates_extra_prose(patch_chat):
    patch_chat(raw='Sure, here you go: {"bucket": "social"} done.')
    assert classify_chunk("Friends from book club") == "social"


# ---- fallback paths ----------------------------------------------------


def test_unknown_label_falls_back(patch_chat):
    patch_chat(raw='{"bucket": "vacation"}')
    assert classify_chunk("anything") == FALLBACK_BUCKET


def test_malformed_json_falls_back(patch_chat):
    patch_chat(raw="just text no json")
    assert classify_chunk("anything") == FALLBACK_BUCKET


def test_groq_exception_falls_back(patch_chat):
    patch_chat(exc=RuntimeError("groq down"))
    assert classify_chunk("anything") == FALLBACK_BUCKET


def test_empty_input_falls_back_without_calling_groq(patch_chat):
    mock = patch_chat(raw='{"bucket": "family"}')
    assert classify_chunk("") == FALLBACK_BUCKET
    assert classify_chunk("   ") == FALLBACK_BUCKET
    assert mock.calls == [], "Empty input must NOT trigger a Groq call"


# ---- structural invariants ---------------------------------------------


def test_fallback_bucket_is_in_buckets():
    assert FALLBACK_BUCKET in BUCKETS


def test_groq_not_loaded_by_importing_module():
    """Importing pipeline.bucket_classifier must not pull groq into sys.modules.

    Lazy-import discipline matches the perception module's cv2/mediapipe rules.
    """
    # Already imported at module top, so just assert.
    assert "groq" not in sys.modules


def test_chunk_text_is_truncated_before_being_sent(patch_chat):
    """Long chunks are truncated at MAX_CHUNK_CHARS_FOR_CLASSIFY chars."""
    mock = patch_chat(raw='{"bucket": "preferences"}')
    long_text = "x" * 5000
    classify_chunk(long_text)
    assert len(mock.calls) == 1
    user_msg = next(m for m in mock.calls[0]["messages"] if m["role"] == "user")
    # User content is "CHUNK:\n" + truncated text
    assert len(user_msg["content"]) <= MAX_CHUNK_CHARS_FOR_CLASSIFY + len("CHUNK:\n")


# ---- _parse_label direct unit tests ------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ('{"bucket": "family"}', "family"),
        ("{'bucket': 'medical'}", "medical"),  # single-quote tolerance
        ('  {"bucket": "social"}  ', "social"),
        ('Sure! {"bucket": "preferences"} :)', "preferences"),
        ("```json\n{\"bucket\": \"daily_routine\"}\n```", "daily_routine"),
        ("garbage", None),
        ("", None),
        ("{}", None),  # missing bucket key
        ('{"bucket": 12}', None),  # non-string bucket value
    ],
)
def test_parse_label_table(raw, expected):
    assert _parse_label(raw) == expected
