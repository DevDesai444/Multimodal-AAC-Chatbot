"""Orchestrator BLOCKER 1 regression test (Plan 02-07 Task 6).

Proves that pipeline.orchestrator.respond(folder_slug, ...) accepts ARBITRARY
folder slugs registered via pipeline.data_loader.register_folder, NOT just
the 3 hardcoded fixture slugs. The previous allowlist guard at lines 78-81
of orchestrator.py is REMOVED post-Plan-02-07.

This is the closure regression for the BLOCKER 1 the plan-checker flagged:
"Every partner-utterance submission funnels through respond(persona_id=
folder_slug, ...). For any user-bound folder whose slug is not in
{aac_user_01, aac_user_02, aac_user_03}, respond() raises ValueError BEFORE
retrieval, prompt composition, or generation."

REQ-IDs touched: D-01 / D-04 (folder picker IS the person-selector;
arbitrary folder slugs MUST flow through the pipeline).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest


def _setup_synthetic_folder(tmp_path: Path, slug: str) -> Path:
    """Helper: build a minimal valid AAC user folder with profile + memories."""
    f = tmp_path / slug
    f.mkdir()
    (f / "profile.json").write_text(json.dumps({
        "display_name": slug.replace("-", " ").title(),
        "cue_calibration": {
            "thumbs_up": "affirmative — confirm and continue",
            "head_shake": "negative — disagree gently",
            "head_nod_neg": "negative — acknowledge and pivot",
            "smile": "positive — warm tone",
            "neutral": "no constraint",
        },
    }), encoding="utf-8")
    (f / "memories.json").write_text(json.dumps([
        {"bucket": "preferences", "text": "likes coffee", "id": "x1"},
    ]), encoding="utf-8")
    return f


@pytest.fixture
def mocked_pipeline(monkeypatch):
    """Mock retrieval + generation so respond() runs offline + deterministically."""
    import pipeline.orchestrator as o

    # Mock retrieval.search → return empty candidates list
    monkeypatch.setattr(o, "search", lambda *args, **kwargs: [])
    # Mock rerank → forward whatever it gets, set no_evidence=True so
    # the LLM gets the no-evidence branch of compose_prompt
    monkeypatch.setattr(o, "rerank", lambda *args, **kwargs: ([], True))
    # Mock intent classification → return contextual to skip the open-domain
    # short-circuit but still hit retrieval + rerank (both mocked above).
    monkeypatch.setattr(o, "classify", lambda *args, **kwargs: {
        "intent_class": "contextual",
        "confidence": 0.9,
        "fallback_used": False,
        "latency_ms": 5,
    })
    # Mock prompt composer → return tiny system + user strings
    monkeypatch.setattr(o, "compose_prompt", lambda **kwargs: ("sys", "usr"))
    # Mock generation → return 3 placeholder candidates. Phase 3 BON-01 added
    # fallback_used / fallback_model keys to GenerationResult; mirror them here
    # so orchestrator.respond() can populate result["fallback"] / result
    # ["fallback_model"] without KeyError.
    monkeypatch.setattr(o, "generate_three_candidates", lambda sys_msg, usr_msg: {
        "candidates": ["candidate A", "candidate B", "candidate C"],
        "prompt_tokens": 10,
        "completion_tokens": 30,
        "fallback_used": False,
        "fallback_model": None,
    })


def test_arbitrary_slug_does_not_raise_on_allowlist(tmp_path, mocked_pipeline):
    """BLOCKER 1 closure: respond('dev-desai-arb', ...) MUST NOT raise ValueError
    on the (now-removed) PERSONA_IDS allowlist guard."""
    from pipeline.data_loader import register_folder, unregister_folder
    from pipeline.orchestrator import respond

    user_folder = _setup_synthetic_folder(tmp_path, "dev-desai-arb")
    register_folder("dev-desai-arb", user_folder)
    try:
        # This call would have raised ValueError before Plan 02-07 Task 2.
        result = respond("dev-desai-arb", "hello there?", "neutral")
        # RespondResult shape sanity
        assert isinstance(result, dict)
        assert "candidates" in result
        assert len(result["candidates"]) == 3
        assert "intent_class" in result
        assert "latency_ms" in result
    finally:
        unregister_folder("dev-desai-arb")


def test_fixture_slug_still_works(mocked_pipeline):
    """Regression: the 3 eval-fixture slugs continue working under the new
    code path (DATA_DIR fallback in _resolve_folder)."""
    from pipeline.orchestrator import respond
    result = respond("aac_user_01", "hello there?", "neutral")
    assert isinstance(result, dict)
    assert len(result["candidates"]) == 3


def test_unknown_slug_raises_via_data_loader_not_allowlist(mocked_pipeline):
    """Truly unknown slugs (neither registered nor under DATA_DIR) MUST still
    fail — but the failure now comes from data_loader._resolve_folder with
    the message 'Unknown folder slug', NOT from the old orchestrator allowlist
    with 'Expected one of [aac_user_01, ...]'."""
    from pipeline.orchestrator import respond
    with pytest.raises(ValueError) as exc_info:
        respond("truly-not-a-real-slug-9999", "hello there?", "neutral")
    msg = str(exc_info.value)
    # Data-loader message: "Unknown folder slug: 'truly-not-a-real-slug-9999'..."
    assert "Unknown folder slug" in msg
    # NOT the old orchestrator message
    assert "Expected one of" not in msg
