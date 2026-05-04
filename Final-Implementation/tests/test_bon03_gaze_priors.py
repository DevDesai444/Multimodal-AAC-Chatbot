"""Phase 3 BON-03 — gaze_bump / gaze_decay_step + orchestrator wiring tests.

Covers:

  Task 2 (bucket_priors + orchestrator):
    - BucketPriors.gaze_bump sets pi[bucket] = GAZE_PRIOR_BUMP (overrides
      previous accept/reject state).
    - BucketPriors.gaze_decay_step decays only buckets > BUCKET_PRIOR_INIT,
      floored at BUCKET_PRIOR_INIT.
    - orchestrator.respond() calls gaze_bump on cue label
      "gaze_hit:<bucket>" AND continues normally.
    - orchestrator.respond() calls gaze_decay_step on EVERY call.
    - Unknown gaze bucket is silently ignored (no bump applied).

  Task 3 (app.py — string-presence + import sanity):
    - perception.config.BON03_GAZE_REGIONS importable + len 5.
    - app exposes _render_gaze_regions function (subprocess-isolated).
    - "BON-03 dev: Force bucket" string survives in app.py source.

All tests run offline. Heavy pipeline stages (intent, retrieval, generation)
are stubbed via monkeypatch where needed.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# BucketPriors gaze_bump / gaze_decay_step
# ---------------------------------------------------------------------------
def test_gaze_bump_sets_to_2():
    """gaze_bump returns GAZE_PRIOR_BUMP (2.0) and overrides any prior state."""
    from perception.config import GAZE_PRIOR_BUMP
    from pipeline.bucket_priors import BucketPriors

    bp = BucketPriors()
    # No prior history
    assert bp.gaze_bump("p", "family") == GAZE_PRIOR_BUMP
    assert bp.get("p", "family") == GAZE_PRIOR_BUMP
    # Override prior reject state
    bp.reject("p", "family")  # would reduce to 0.95 from 2.0 → 1.95
    assert bp.gaze_bump("p", "family") == GAZE_PRIOR_BUMP
    assert bp.get("p", "family") == GAZE_PRIOR_BUMP


def test_gaze_decay_step_decays_only_above_init():
    """Buckets at BUCKET_PRIOR_INIT (1.0) are NOT decayed; only >1.0 buckets are."""
    from perception.config import GAZE_DECAY
    from pipeline.bucket_priors import BucketPriors
    from pipeline.config import BUCKET_PRIOR_INIT

    bp = BucketPriors()
    bp.gaze_bump("p", "family")  # family → 2.0
    bp.get("p", "medical")  # medical → 1.0 (init via _ensure)
    snap = bp.gaze_decay_step("p")
    assert abs(snap["family"] - (2.0 - GAZE_DECAY)) < 1e-9
    assert snap["medical"] == BUCKET_PRIOR_INIT  # untouched


def test_gaze_decay_floor_is_1_0():
    """Decay floors at BUCKET_PRIOR_INIT — no slide below 1.0 once gaze tail expires."""
    from pipeline.bucket_priors import BucketPriors
    from pipeline.config import BUCKET_PRIOR_INIT

    bp = BucketPriors()
    # Pre-bump to 1.05 (just above init); single decay should land at 1.0, not 0.95.
    bp.gaze_bump("p", "family")
    # Manually snap the prior to 1.05 to test the floor specifically.
    bp._priors["p"]["family"] = 1.05
    snap = bp.gaze_decay_step("p")
    assert snap["family"] == BUCKET_PRIOR_INIT


def test_gaze_decay_step_no_persona_history_safe():
    """Calling gaze_decay_step on an unseen persona returns the all-init snapshot
    and does NOT raise."""
    from pipeline.bucket_priors import BucketPriors
    from pipeline.config import BUCKET_PRIOR_INIT, BUCKETS

    bp = BucketPriors()
    snap = bp.gaze_decay_step("unseen-persona")
    for b in BUCKETS:
        assert snap[b] == BUCKET_PRIOR_INIT


# ---------------------------------------------------------------------------
# Orchestrator wiring
# ---------------------------------------------------------------------------
def _stub_orchestrator_pipeline(monkeypatch):
    """Stub the heavy pipeline stages so respond() runs end-to-end without
    touching Groq / ChromaDB / SentenceTransformers.

    Stubs out: load_profile, classify (intent), search (retrieval),
    rerank, compose_prompt, generate_three_candidates.
    """
    from pipeline import orchestrator

    monkeypatch.setattr(
        orchestrator,
        "load_profile",
        lambda persona_id: {"name": "test", "cue_calibration": {}},
    )
    monkeypatch.setattr(
        orchestrator,
        "classify",
        lambda q, conversation_history=None: {
            "intent_class": "personal",
            "confidence": 0.9,
            "fallback_used": False,
            "latency_ms": 1,
        },
    )
    monkeypatch.setattr(
        orchestrator,
        "search",
        lambda persona_id, query, top_k=8, priors=None: [],
    )
    monkeypatch.setattr(
        orchestrator,
        "rerank",
        lambda q, cands, top_n=3, session_preferred=None: ([], True),
    )
    monkeypatch.setattr(
        orchestrator,
        "compose_prompt",
        lambda **kwargs: ("sys", "usr"),
    )
    monkeypatch.setattr(
        orchestrator,
        "generate_three_candidates",
        lambda sys_msg, usr_msg: {
            "candidates": ["a", "b", "c"],
            "prompt_tokens": 1,
            "completion_tokens": 1,
            "fallback_used": False,
            "fallback_model": None,
        },
    )


def test_orchestrator_calls_gaze_bump_on_gaze_hit_cue(monkeypatch):
    """Cue label 'gaze_hit:medical' calls _PRIORS.gaze_bump('p', 'medical');
    medical's prior ends at GAZE_PRIOR_BUMP (2.0) post-call.

    Ordering verification: gaze_decay_step runs FIRST, then gaze_bump runs
    second. So even though the call decays everything >1.0 by 0.1, the
    subsequent bump on 'medical' brings it to exactly 2.0.
    """
    from pipeline import orchestrator
    from perception.config import GAZE_PRIOR_BUMP

    _stub_orchestrator_pipeline(monkeypatch)
    orchestrator.reset_priors("orch-gaze-test")

    orchestrator.respond("orch-gaze-test", "test query", "gaze_hit:medical")
    snap = orchestrator.snapshot_priors("orch-gaze-test")
    assert snap["medical"] == GAZE_PRIOR_BUMP, (
        f"Expected medical=2.0 after bump-after-decay, got {snap['medical']}"
    )
    # Other buckets untouched (decay only operates on >1.0; nothing else was bumped)
    assert snap["family"] == 1.0


def test_orchestrator_decays_every_respond_call(monkeypatch):
    """A non-gaze cue ('thumbs_up') still triggers gaze_decay_step. Pre-bump
    family to 2.0; one respond() call decays it to 1.9."""
    from pipeline import orchestrator

    _stub_orchestrator_pipeline(monkeypatch)
    orchestrator.reset_priors("orch-decay-test")
    # Pre-bump family without a gaze cue
    orchestrator._PRIORS.gaze_bump("orch-decay-test", "family")

    orchestrator.respond("orch-decay-test", "test query", "thumbs_up")
    snap = orchestrator.snapshot_priors("orch-decay-test")
    # 2.0 - 0.1 = 1.9
    assert abs(snap["family"] - 1.9) < 1e-9, (
        f"Expected family=1.9 after one decay, got {snap['family']}"
    )


def test_orchestrator_unknown_gaze_bucket_ignored(monkeypatch):
    """cue_event='gaze_hit:nonsense' falls through resolve_cue (NO_CONSTRAINT)
    AND does NOT bump any bucket (the bucket guard rejects unknown names)."""
    from pipeline import orchestrator

    _stub_orchestrator_pipeline(monkeypatch)
    orchestrator.reset_priors("orch-unknown-test")

    orchestrator.respond("orch-unknown-test", "test query", "gaze_hit:nonsense")
    snap = orchestrator.snapshot_priors("orch-unknown-test")
    # All 5 buckets remain at init (1.0)
    for b, v in snap.items():
        assert v == 1.0, f"bucket {b} unexpectedly modified: {v}"


# ---------------------------------------------------------------------------
# Task 3 — app.py inspector + force-bucket panel sanity
# ---------------------------------------------------------------------------
def test_render_gaze_regions_imports():
    """BON03_GAZE_REGIONS importable + has 5 keys; app exposes _render_gaze_regions.

    Subprocess-isolated to avoid cv2-pollution from `import app` in the
    parent pytest process (matches Plan 03-01/03-02 chip-test pattern).
    """
    pytest.importorskip("streamlit")
    script = r"""
from perception.config import BON03_GAZE_REGIONS
assert isinstance(BON03_GAZE_REGIONS, dict)
assert len(BON03_GAZE_REGIONS) == 5
import app
assert hasattr(app, "_render_gaze_regions"), "app missing _render_gaze_regions"
print("OK")
"""
    project_root = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=str(project_root),
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, (
        f"subprocess failed: stdout={result.stdout!r} stderr={result.stderr!r}"
    )
    assert "OK" in result.stdout


def test_force_bucket_dev_panel_string_present():
    """The literal 'BON-03 dev: Force bucket' string survives in app.py source.

    Sanity check: this is the gated debug panel marker. It MUST live in
    source so a verifier can grep on it without spinning up Streamlit.
    """
    project_root = Path(__file__).resolve().parent.parent
    src = (project_root / "app.py").read_text()
    assert "BON-03 dev: Force bucket" in src
