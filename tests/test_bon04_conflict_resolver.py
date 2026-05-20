"""Phase 3 Plan 04 — BON-04 structured-conflict resolver (whisper-FREE) tests.

Per .planning/phases/03-bonus-features/03-CONTEXT.md, BON-04 ships the
structured-conflict UI ONLY: NO whisper-tiny, NO microphone, NO openai-whisper
or ffmpeg dependency. The user-spoken-intent is captured via an
'I said yes' / 'I said no' button pair next to the cue badge in app.py.

This test module covers (22 tests total):
    - 10 detect_conflict matrix tests
    - 3 prepend_clarification_candidate behaviour tests
    - 1 RespondResult schema extension test
    - 5 orchestrator integration tests (respond signature + conflict_detected
      key + candidate prepend)
    - 3 app.py source-grep regression tests (FOLD pattern + button strings +
      auto-clear after submit + no-whisper imports)
"""
from __future__ import annotations

import inspect
import pathlib
import re

import pytest


# ---------------- Task 1: detect_conflict matrix (Tests 1-10) ----------------


def test_detect_conflict_yes_plus_head_shake_is_true():
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("yes", "head_shake") is True


def test_detect_conflict_yes_plus_thumbs_down_is_true():
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("yes", "thumbs_down") is True


def test_detect_conflict_yes_plus_head_nod_neg_is_true():
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("yes", "head_nod_neg") is True


def test_detect_conflict_no_plus_thumbs_up_is_true():
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("no", "thumbs_up") is True


def test_detect_conflict_no_plus_smile_is_true():
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("no", "smile") is True


def test_detect_conflict_yes_plus_thumbs_up_is_false():
    """Agreement: yes + positive cue → no conflict."""
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("yes", "thumbs_up") is False


def test_detect_conflict_no_plus_head_shake_is_false():
    """Agreement: no + negative cue → no conflict."""
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("no", "head_shake") is False


def test_detect_conflict_none_spoken_is_false():
    """No spoken intent flagged → can never conflict."""
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict(None, "head_shake") is False


def test_detect_conflict_neutral_cue_is_false():
    """Neutral cue is neither positive nor negative → no conflict."""
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("yes", "neutral") is False


def test_detect_conflict_unknown_spoken_value_is_false():
    """Unknown spoken value (not 'yes'/'no') → no conflict."""
    from pipeline.conflict_resolver import detect_conflict

    assert detect_conflict("MAYBE", "thumbs_up") is False


# ---------------- Task 1: prepend_clarification_candidate (Tests 11-12) ----------------


def test_prepend_clarification_no_conflict_returns_unchanged():
    from pipeline.conflict_resolver import prepend_clarification_candidate

    result = prepend_clarification_candidate(["a", "b", "c"], False, "head_shake")
    assert result == ["a", "b", "c"]


def test_prepend_clarification_with_conflict_prepends_did_you_mean():
    from pipeline.conflict_resolver import prepend_clarification_candidate

    result = prepend_clarification_candidate(
        ["I would love to.", "Sure.", "Yes please."],
        True,
        "head_shake",
    )
    assert len(result) == 4
    assert result[0].startswith("Did you mean")
    # The clarification must quote the original top candidate so the partner
    # can identify which response is being flagged as the contradiction.
    assert "I would love to." in result[0]
    # The original candidates are preserved in order after the prefix.
    assert result[1:] == ["I would love to.", "Sure.", "Yes please."]


# ---------------- Task 1: RespondResult schema (Test 13) ----------------


def test_respond_result_has_conflict_detected_annotation():
    from pipeline.types import RespondResult

    assert "conflict_detected" in RespondResult.__annotations__
    assert RespondResult.__annotations__["conflict_detected"] is bool


# ---------------- Task 2: Orchestrator integration (Tests 14-18) ----------------


def _stub_orchestrator(monkeypatch, cue_event_passed_through: list = None):
    """Hermetic stubs for respond() — mirrors PLAN 03-01 / 03-02 patterns.

    Returns 3 canonical candidates ['A', 'B', 'C'] from generation, with a
    single 'family' bucket evidence item from rerank.
    """
    from pipeline import orchestrator as orch

    # Capture cue_event for assertions if a list is provided.
    if cue_event_passed_through is None:
        cue_event_passed_through = []

    def fake_load_profile(persona_id):  # noqa: ARG001
        return {"name": "Test", "cue_calibration": {}}

    def fake_resolve_cue(profile, cue_event):  # noqa: ARG001
        cue_event_passed_through.append(cue_event)
        return "no constraint"

    def fake_classify(utterance, conversation_history=None):  # noqa: ARG001
        return {
            "intent_class": "personal",
            "confidence": 0.9,
            "fallback_used": False,
            "latency_ms": 5,
        }

    def fake_search(persona_id, query, top_k, priors):  # noqa: ARG001
        return [
            {"bucket": "family", "text": "fam evidence", "score": 1.5},
        ]

    def fake_rerank(query, cands, top_n=3, session_preferred=None):  # noqa: ARG001
        return (
            [{"bucket": "family", "text": "fam evidence", "score": 1.5}],
            False,
        )

    def fake_compose_prompt(**kwargs):  # noqa: ARG001
        return ("sys", "usr")

    def fake_generate(sys_msg, usr_msg):  # noqa: ARG001
        return {
            "candidates": ["A", "B", "C"],
            "total_latency_ms": 50,
            "prompt_tokens": 5,
            "completion_tokens": 5,
            "fallback_used": False,
            "fallback_model": None,
        }

    monkeypatch.setattr(orch, "load_profile", fake_load_profile)
    monkeypatch.setattr(orch, "resolve_cue", fake_resolve_cue)
    monkeypatch.setattr(orch, "classify", fake_classify)
    monkeypatch.setattr(orch, "search", fake_search)
    monkeypatch.setattr(orch, "rerank", fake_rerank)
    monkeypatch.setattr(orch, "compose_prompt", fake_compose_prompt)
    monkeypatch.setattr(orch, "generate_three_candidates", fake_generate)


def test_respond_signature_has_user_spoken_intent():
    from pipeline.orchestrator import respond

    sig = inspect.signature(respond)
    assert "user_spoken_intent" in sig.parameters
    param = sig.parameters["user_spoken_intent"]
    assert param.default is None


def test_respond_no_intent_no_conflict(monkeypatch):
    from pipeline.orchestrator import respond

    _stub_orchestrator(monkeypatch)
    # Call with cue=head_shake but spoken=None; should NOT flag conflict.
    result = respond(
        "aac_user_01",
        "How are you?",
        "head_shake",
        user_spoken_intent=None,
    )
    assert result["conflict_detected"] is False
    assert len(result["candidates"]) == 3


def test_respond_yes_plus_negative_cue_flags_conflict(monkeypatch):
    from pipeline.orchestrator import respond

    _stub_orchestrator(monkeypatch)
    result = respond(
        "aac_user_01",
        "How are you?",
        "head_shake",
        user_spoken_intent="yes",
    )
    assert result["conflict_detected"] is True
    assert len(result["candidates"]) == 4
    assert result["candidates"][0].startswith("Did you mean")
    # Original 3 preserved after the prefix.
    assert result["candidates"][1:] == ["A", "B", "C"]


def test_respond_no_plus_positive_cue_flags_conflict(monkeypatch):
    from pipeline.orchestrator import respond

    _stub_orchestrator(monkeypatch)
    result = respond(
        "aac_user_01",
        "How are you?",
        "smile",
        user_spoken_intent="no",
    )
    assert result["conflict_detected"] is True
    assert len(result["candidates"]) == 4
    assert result["candidates"][0].startswith("Did you mean")


def test_respond_agreement_no_prepend(monkeypatch):
    from pipeline.orchestrator import respond

    _stub_orchestrator(monkeypatch)
    # yes + thumbs_up = agreement.
    result = respond(
        "aac_user_01",
        "How are you?",
        "thumbs_up",
        user_spoken_intent="yes",
    )
    assert result["conflict_detected"] is False
    assert len(result["candidates"]) == 3


# ---------------- Task 3: app.py source-grep regression (Tests 19-22) ----------------


_APP_PATH = pathlib.Path(__file__).resolve().parent.parent / "app.py"


def test_app_button_pair_strings_present():
    src = _APP_PATH.read_text()
    assert "I said yes" in src, "Expected 'I said yes' button label in app.py"
    assert "I said no" in src, "Expected 'I said no' button label in app.py"


def test_app_FOLD_pending_user_spoken_intent_present():
    src = _APP_PATH.read_text()
    assert "_pending_user_spoken_intent" in src, (
        "Expected FOLD pattern key '_pending_user_spoken_intent' in app.py"
    )


def test_app_clears_spoken_intent_after_submit():
    src = _APP_PATH.read_text()
    # The auto-clear line in _on_submit. Match either single or double quote
    # form so the test is resilient to minor formatting differences.
    pattern = re.compile(
        r"st\.session_state\[\s*[\"']user_spoken_intent[\"']\s*\]\s*=\s*None"
    )
    assert pattern.search(src), (
        "Expected st.session_state['user_spoken_intent'] = None auto-clear in app.py"
    )


def test_no_whisper_imports():
    """No whisper / ffmpeg / sounddevice / pyaudio imports in any of the
    three files BON-04 touches. This is the failsafe-only assertion from
    CONTEXT.md (D-decisions: ship structured-conflict UI ONLY).
    """
    bad = re.compile(
        r"^\s*(?:from|import)\s+(whisper|openai_whisper|ffmpeg|sounddevice|pyaudio)(?:\s|$|\.)"
    )
    repo = pathlib.Path(__file__).resolve().parent.parent
    files = [
        repo / "app.py",
        repo / "pipeline" / "conflict_resolver.py",
        repo / "pipeline" / "orchestrator.py",
    ]
    hits = []
    for f in files:
        if not f.exists():
            continue
        for i, line in enumerate(f.read_text().splitlines(), start=1):
            if bad.search(line):
                hits.append(f"{f.name}:{i}: {line}")
    assert not hits, f"Unexpected whisper/ffmpeg/audio imports: {hits}"
