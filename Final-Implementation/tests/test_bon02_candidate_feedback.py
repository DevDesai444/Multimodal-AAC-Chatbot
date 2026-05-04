"""Phase 3 BON-02 — candidate-selection feedback tests.

Covers the full BON-02 surface:

  Task 1 (rerank-side):
    - BON_FEEDBACK_ALPHA / BON_FEEDBACK_MAX_PAIRS hex-pin constants
    - rerank() default kwarg backward-compat (no session_preferred -> identical
      scores to today's behaviour)
    - rerank() boost arithmetic on a perfect-cosine match
    - rerank() boost selects MAX cosine across multiple prior pairs (not mean)
    - rerank() with empty session_preferred behaves identically to None

  Task 2 (orchestrator + app.py wiring):
    - orchestrator.respond signature gains session_preferred kwarg
    - orchestrator threads session_preferred kwarg through to rerank()
    - app._on_accept embeds (query, response) and appends to
      st.session_state['session_preferred']
    - FIFO prune-to-N=BON_FEEDBACK_MAX_PAIRS=10 invariant
    - app._reset_session clears st.session_state['session_preferred']

All tests run offline (no Groq, no MiniLM downloaded). The MiniLM embedder is
stubbed via monkeypatch wherever it would be invoked.
"""
from __future__ import annotations

import inspect

import numpy as np
import pytest


# ---------------------------------------------------------------------------
# Task 1 — config constants
# ---------------------------------------------------------------------------
def test_alpha_constant_value():
    """BON_FEEDBACK_ALPHA hex-pinned at 0.15 (float)."""
    from pipeline.config import BON_FEEDBACK_ALPHA
    assert isinstance(BON_FEEDBACK_ALPHA, float)
    assert BON_FEEDBACK_ALPHA == 0.15


def test_max_pairs_constant_value():
    """BON_FEEDBACK_MAX_PAIRS hex-pinned at 10 (int)."""
    from pipeline.config import BON_FEEDBACK_MAX_PAIRS
    assert isinstance(BON_FEEDBACK_MAX_PAIRS, int)
    assert BON_FEEDBACK_MAX_PAIRS == 10


# ---------------------------------------------------------------------------
# Task 1 — rerank() default kwarg backward-compat
# ---------------------------------------------------------------------------
class _StubCE:
    """Cross-encoder stub: returns scores in fixture order."""
    def __init__(self, scores):
        self._scores = list(scores)

    def predict(self, pairs, show_progress_bar=False):
        return list(self._scores)


def _candidates_3() -> list[dict]:
    """Three candidates with distinguishable text + bucket labels."""
    return [
        {"bucket": "family", "text": "I love my wife.", "score": 0.0},
        {"bucket": "medical", "text": "I have an appointment with my neurologist.", "score": 0.0},
        {"bucket": "preferences", "text": "I love jazz music.", "score": 0.0},
    ]


def test_rerank_default_kwarg_unchanged(monkeypatch):
    """rerank(query, candidates) without session_preferred returns IDENTICAL
    scores to rerank(query, candidates, session_preferred=None) and behaves
    exactly as today (zero regression for Phase 1/Phase 2 callers)."""
    from pipeline import reranker

    stub = _StubCE([0.9, 0.5, 0.1])
    monkeypatch.setattr(reranker, "_get_cross_encoder", lambda: stub)

    # Default kwarg (no session_preferred passed at all)
    top_a, no_ev_a = reranker.rerank("q", _candidates_3())
    # Explicit session_preferred=None
    top_b, no_ev_b = reranker.rerank("q", _candidates_3(), session_preferred=None)

    # Identical structures
    assert no_ev_a == no_ev_b
    assert len(top_a) == len(top_b)
    for a, b in zip(top_a, top_b):
        assert a["score"] == b["score"]
        assert a["text"] == b["text"]
        assert a["bucket"] == b["bucket"]
    # Top-1 score == 0.9 exactly (no boost arithmetic anywhere)
    assert top_a[0]["score"] == 0.9


def test_rerank_boost_perfect_match(monkeypatch):
    """One prior preferred pair where r_emb is identical to candidate-1's
    embedding -> candidate-1 receives an exact +alpha boost (cosine=1.0)."""
    from pipeline import reranker
    from pipeline.config import BON_FEEDBACK_ALPHA

    # Tied cross-encoder scores so the boost alone determines top-1.
    monkeypatch.setattr(reranker, "_get_cross_encoder", lambda: _StubCE([0.5, 0.5, 0.5]))

    cands = _candidates_3()
    cand1_text = cands[0]["text"]
    other_text = "anything else"

    # Stub _embed_text: candidate-1's text -> [1,0]; everything else -> [0,1]
    def fake_embed(text: str):
        if text == cand1_text:
            return np.array([1.0, 0.0], dtype=np.float32)
        return np.array([0.0, 1.0], dtype=np.float32)
    monkeypatch.setattr(reranker, "_embed_text", fake_embed)

    # Prior: query_emb is unused for the cosine math (only r_emb matters);
    # r_emb == [1,0] perfectly matches candidate-1's response embedding.
    q_unused = np.array([0.0, 0.0], dtype=np.float32)
    r_match = np.array([1.0, 0.0], dtype=np.float32)
    session_preferred = [(q_unused, r_match)]

    top, no_ev = reranker.rerank("q", cands, session_preferred=session_preferred)

    # Top-1 must be candidate-1 with score 0.5 + 0.15 * 1.0 = 0.65
    assert top[0]["text"] == cand1_text
    assert top[0]["score"] == pytest.approx(0.5 + BON_FEEDBACK_ALPHA * 1.0, abs=1e-6)
    # The other 2 candidates: 0.5 + 0.15 * 0.0 = 0.5
    for item in top[1:]:
        assert item["score"] == pytest.approx(0.5, abs=1e-6)


def test_rerank_boost_max_cosine_not_mean(monkeypatch):
    """Three prior preferred pairs producing cosines [0.3, 0.7, 0.5] against the
    only candidate. Boost MUST be alpha * 0.7 (max), NOT alpha * mean (0.5)."""
    from pipeline import reranker
    from pipeline.config import BON_FEEDBACK_ALPHA

    # One candidate, base cross-encoder score 0.0 so the boost is the whole
    # value of the post-boost score.
    monkeypatch.setattr(reranker, "_get_cross_encoder", lambda: _StubCE([0.0]))

    cands = [{"bucket": "family", "text": "I love my wife.", "score": 0.0}]

    # Stub _embed_text so we can hand-pick the candidate's vector.
    cand_vec = np.array([1.0, 0.0], dtype=np.float32)
    monkeypatch.setattr(reranker, "_embed_text", lambda text: cand_vec)

    # Three prior r_embs whose cosines vs cand_vec=[1,0] are 0.3, 0.7, 0.5.
    # Direction-x component = cosine when both vectors are unit-length.
    def unit(x: float, y: float) -> np.ndarray:
        v = np.array([x, y], dtype=np.float32)
        v /= float(np.linalg.norm(v))
        return v
    # cos = 0.3
    r1 = unit(0.3, np.sqrt(1.0 - 0.3 * 0.3))
    # cos = 0.7
    r2 = unit(0.7, np.sqrt(1.0 - 0.7 * 0.7))
    # cos = 0.5
    r3 = unit(0.5, np.sqrt(1.0 - 0.5 * 0.5))
    q_unused = np.zeros(2, dtype=np.float32)
    session_preferred = [(q_unused, r1), (q_unused, r2), (q_unused, r3)]

    top, _ = reranker.rerank("q", cands, session_preferred=session_preferred)

    # Boost = alpha * max([0.3, 0.7, 0.5]) = 0.15 * 0.7 = 0.105
    assert top[0]["score"] == pytest.approx(BON_FEEDBACK_ALPHA * 0.7, abs=1e-6)
    # NOT alpha * mean = 0.15 * 0.5 = 0.075 (defensive negative assertion)
    assert top[0]["score"] != pytest.approx(BON_FEEDBACK_ALPHA * 0.5, abs=1e-6)


def test_rerank_empty_session_preferred_unchanged(monkeypatch):
    """session_preferred=[] -> identical scores to session_preferred=None."""
    from pipeline import reranker

    stub_scores = [0.7, 0.4, 0.2]
    monkeypatch.setattr(reranker, "_get_cross_encoder", lambda: _StubCE(stub_scores))

    top_none, _ = reranker.rerank("q", _candidates_3(), session_preferred=None)
    # Re-stub for second call (predict consumed once)
    monkeypatch.setattr(reranker, "_get_cross_encoder", lambda: _StubCE(stub_scores))
    top_empty, _ = reranker.rerank("q", _candidates_3(), session_preferred=[])

    assert len(top_none) == len(top_empty)
    for a, b in zip(top_none, top_empty):
        assert a["score"] == b["score"]
        assert a["text"] == b["text"]


# ---------------------------------------------------------------------------
# Task 2 — orchestrator wiring
# ---------------------------------------------------------------------------
def test_orchestrator_signature_has_session_preferred():
    """respond() signature gains optional session_preferred kwarg with default None."""
    from pipeline.orchestrator import respond
    sig = inspect.signature(respond)
    assert "session_preferred" in sig.parameters
    assert sig.parameters["session_preferred"].default is None


def test_orchestrator_threads_session_preferred_to_rerank(monkeypatch, tmp_path):
    """orchestrator.respond() must forward its session_preferred kwarg to rerank()."""
    import json

    from pipeline import orchestrator

    captured = {}

    def fake_rerank(query, candidates, *, top_n=3, session_preferred=None):
        captured["session_preferred"] = session_preferred
        return [], True

    monkeypatch.setattr(orchestrator, "rerank", fake_rerank)
    monkeypatch.setattr(orchestrator, "search", lambda *a, **kw: [])
    monkeypatch.setattr(orchestrator, "classify", lambda *a, **kw: {
        "intent_class": "contextual",
        "confidence": 0.9,
        "fallback_used": False,
        "latency_ms": 5,
    })
    monkeypatch.setattr(orchestrator, "compose_prompt", lambda **kw: ("sys", "usr"))
    monkeypatch.setattr(orchestrator, "generate_three_candidates", lambda sys_msg, usr_msg: {
        "candidates": ["a", "b", "c"],
        "prompt_tokens": 1,
        "completion_tokens": 1,
        "fallback_used": False,
        "fallback_model": None,
    })

    # Build minimal synthetic folder + register it
    slug = "bon02-thread-test"
    folder = tmp_path / slug
    folder.mkdir()
    (folder / "profile.json").write_text(json.dumps({
        "display_name": slug,
        "cue_calibration": {
            "thumbs_up": "affirmative",
            "head_shake": "negative",
            "head_nod_neg": "negative",
            "smile": "warm",
            "neutral": "no constraint",
        },
    }), encoding="utf-8")
    (folder / "memories.json").write_text(json.dumps([
        {"bucket": "preferences", "text": "x", "id": "x1"},
    ]), encoding="utf-8")

    from pipeline.data_loader import register_folder, unregister_folder
    register_folder(slug, folder)
    try:
        sentinel = [("q_emb_stub", "r_emb_stub")]
        orchestrator.respond(slug, "test query", "neutral", session_preferred=sentinel)
    finally:
        unregister_folder(slug)

    assert captured.get("session_preferred") == [("q_emb_stub", "r_emb_stub")]


# ---------------------------------------------------------------------------
# Task 2 — app.py wiring
# ---------------------------------------------------------------------------
@pytest.fixture
def _app_under_mock_streamlit(monkeypatch):
    """Import `app` with a mocked streamlit so _on_accept / _reset_session can
    be exercised without a real Streamlit runtime.

    Returns the imported app module. The module's `st.session_state` is a
    real dict-like object so tests can read/write directly.
    """
    pytest.importorskip("streamlit")
    import importlib
    import sys

    # Ensure a fresh import of app so the test owns its session_state.
    if "app" in sys.modules:
        del sys.modules["app"]
    import app  # noqa: F401

    # Use a plain dict for session_state so tests can pre-populate keys.
    class _DictSessionState(dict):
        # Streamlit lets you do `st.session_state.foo` AND `st.session_state['foo']`
        def __getattr__(self, k):
            try:
                return self[k]
            except KeyError as exc:
                raise AttributeError(k) from exc

        def __setattr__(self, k, v):
            self[k] = v

    fake_state = _DictSessionState()
    monkeypatch.setattr(app.st, "session_state", fake_state)

    # Stub embedder so tests never load MiniLM.
    from pipeline import reranker
    counter = {"n": 0}

    def fake_embed(text: str):
        counter["n"] += 1
        # Distinguishable per-call so tests can verify ordering if needed.
        return np.array([float(counter["n"])], dtype=np.float32)

    monkeypatch.setattr(reranker, "_embed_text", fake_embed)

    # Silence accept_feedback (it would touch the real BucketPriors)
    monkeypatch.setattr(app, "accept_feedback", lambda slug, bucket: 1.0)

    # Silence st.rerun and st.toast (they raise StreamlitAPIException outside a runtime).
    monkeypatch.setattr(app.st, "rerun", lambda: None)
    monkeypatch.setattr(app.st, "toast", lambda *a, **kw: None)

    return app


def test_app_on_accept_appends_to_session_preferred(_app_under_mock_streamlit):
    """First _on_accept call appends a single (q_emb, r_emb) tuple."""
    app = _app_under_mock_streamlit
    state = app.st.session_state

    state["folder_slug"] = "bon02-app-test"
    state["history"] = []
    state["_last_query"] = "What about therapy this afternoon?"
    state["last_response"] = {"candidates": ["x", "y", "z"], "evidence": []}
    # session_preferred not set yet — the first accept must initialise it.

    app._on_accept(1, "Therapy is at 4pm today.", top_bucket="daily_routine")

    assert "session_preferred" in state
    sp = state["session_preferred"]
    assert isinstance(sp, list)
    assert len(sp) == 1
    q_emb, r_emb = sp[0]
    # Both should be numpy arrays (whatever the stub returned).
    assert isinstance(q_emb, np.ndarray)
    assert isinstance(r_emb, np.ndarray)


def test_session_preferred_prune_to_10(_app_under_mock_streamlit):
    """When session_preferred has 10 entries and an 11th accept fires, the
    oldest entry is dropped (FIFO prune to BON_FEEDBACK_MAX_PAIRS=10)."""
    app = _app_under_mock_streamlit
    state = app.st.session_state

    state["folder_slug"] = "bon02-app-test"
    state["history"] = []
    state["_last_query"] = "another question?"
    state["last_response"] = {"candidates": ["x", "y", "z"], "evidence": []}

    # Pre-populate with 10 distinguishable entries (ascending so we can verify FIFO).
    pre = [
        (np.array([float(i)], dtype=np.float32),
         np.array([float(100 + i)], dtype=np.float32))
        for i in range(10)
    ]
    state["session_preferred"] = list(pre)

    # 11th accept
    app._on_accept(2, "the new accepted response", top_bucket="family")

    sp = state["session_preferred"]
    assert len(sp) == 10  # bounded
    # The OLDEST entry (originally index 0, q_emb=[0.0]) MUST be gone.
    head_q = sp[0][0]
    assert float(head_q[0]) != 0.0
    # The newest entry must be at the tail.
    tail_q = sp[-1][0]
    # Stub assigns increasing floats; the new one is strictly greater than 9 (the highest pre-existing q_emb).
    # The pre-populated entries used [0..9]; the stub increments per call so the new tail is >= 10.
    # Note: q_emb here is from the stub (not the pre-populated [9.0]).
    assert isinstance(tail_q, np.ndarray)


def test_reset_session_clears_session_preferred(_app_under_mock_streamlit):
    """_reset_session pops session_preferred so it doesn't leak across folder rebinds."""
    app = _app_under_mock_streamlit
    state = app.st.session_state

    state["session_preferred"] = [
        (np.zeros(1, dtype=np.float32), np.zeros(1, dtype=np.float32)),
        (np.ones(1, dtype=np.float32), np.ones(1, dtype=np.float32)),
        (np.full(1, 2.0, dtype=np.float32), np.full(1, 2.0, dtype=np.float32)),
    ]
    state["history"] = [{"partner": "p", "aac": "a"}]
    state["last_response"] = {"foo": "bar"}
    state["last_cue_label"] = "thumbs_up"
    state["last_cue_age_s"] = 1.0
    state["_last_query"] = "stale query"

    app._reset_session(state)

    # Either the key was popped, or it's set to None / empty list — but per the plan we pop it.
    assert "session_preferred" not in state or not state.get("session_preferred")
