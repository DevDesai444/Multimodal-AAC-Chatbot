"""BON-01 latency-optimised fallback tests.

Pinned from .planning/phases/03-bonus-features/03-01-PLAN.md.

Coverage:
  - Task 1 (5 tests): primary success path; primary timeout triggers fallback;
    fallback call uses correct model arg; double failure raises clean
    RuntimeError; RespondResult schema carries new fallback keys.
  - Task 2 (4 tests): generation propagates fallback flag; happy-path keeps
    flag False; orchestrator result dict carries fallback keys; default-path
    keeps them False.
  - Task 3 (1 test): app._fallback_chip_html renders the yellow chip with the
    correct text + hex code, and returns "" when model is None.

The 5-test Task-1 block stubs `pipeline.llm_client.chat_completion` so the
async timeout path is exercised without hitting Groq. Task-2 stubs
`pipeline.generation.chat_completion_with_fallback` so the orchestrator
tests are hermetic. Task-3 imports `app` (with streamlit available) and
exercises the pure helper.
"""
from __future__ import annotations

import time
from typing import Optional

import pytest

# We import the module (not the symbol) so monkeypatching .chat_completion is
# visible to the helper that looks it up by attribute lookup at call time.
from pipeline import llm_client as _llm
from pipeline import config as _pl_config
from perception import config as _p_config


# ----------------------------------------------------------------------
# Task 1 — chat_completion_with_fallback primitive
# ----------------------------------------------------------------------


def test_primary_success_no_fallback(monkeypatch):
    """Happy path: primary call returns inside timeout; no fallback invoked."""
    calls: list[dict] = []

    def _stub(messages, temperature=0.4, max_tokens=120, model=None, timeout_s=5.0):
        calls.append({"model": model, "temperature": temperature})
        return ("ok", 100, 5, 5)

    monkeypatch.setattr(_llm, "chat_completion", _stub)

    text, lat_ms, p_tok, c_tok, fb_used, fb_model = _llm.chat_completion_with_fallback(
        messages=[{"role": "user", "content": "hi"}],
    )

    assert text == "ok"
    assert lat_ms == 100
    assert p_tok == 5
    assert c_tok == 5
    assert fb_used is False
    assert fb_model is None
    assert len(calls) == 1, "primary path must NOT invoke the fallback model"


def test_primary_timeout_triggers_fallback(monkeypatch):
    """Primary sleep past timeout → asyncio.wait_for cancels → fallback fires."""
    # Shrink the timeout window for the test (200 ms, well under any sleep).
    monkeypatch.setattr(_p_config, "LATENCY_GREEN_MS", 200)

    calls: list[dict] = []

    def _stub(messages, temperature=0.4, max_tokens=120, model=None, timeout_s=5.0):
        calls.append({"model": model})
        if len(calls) == 1:
            # Primary call: sleep past the 200 ms wait_for budget. Use a 1.5 s
            # sleep so the fallback path also has time to run within the
            # generous 4 s wall-clock assertion below.
            time.sleep(1.5)
            return ("primary-late", 1500, 5, 5)
        # Fallback call: return immediately.
        return ("fallback-text", 80, 6, 6)

    monkeypatch.setattr(_llm, "chat_completion", _stub)

    t0 = time.perf_counter()
    text, lat_ms, p_tok, c_tok, fb_used, fb_model = _llm.chat_completion_with_fallback(
        messages=[{"role": "user", "content": "hi"}],
    )
    wall_s = time.perf_counter() - t0

    assert fb_used is True
    assert fb_model == "llama-3.2-3b-instant"
    assert text == "fallback-text"
    # Wall-clock budget: primary timeout (0.2 s) + fallback (~immediate, but
    # we're still inside the python-thread that the primary stub is sleeping
    # on; asyncio.wait_for cancels the wait but the daemon thread keeps
    # running until time.sleep returns). The fallback issues immediately, so
    # total wall time should be dominated by the fallback's own work, NOT the
    # primary's residual sleep. Generous bound: 4.0 s.
    assert wall_s < 4.0, f"wall time {wall_s:.2f}s exceeds 4.0 s ceiling"
    assert len(calls) == 2


def test_fallback_call_uses_fallback_model_arg(monkeypatch):
    """The SECOND chat_completion call (fallback) MUST use llama-3.2-3b-instant."""
    monkeypatch.setattr(_p_config, "LATENCY_GREEN_MS", 200)

    calls: list[dict] = []

    def _stub(messages, temperature=0.4, max_tokens=120, model=None, timeout_s=5.0):
        calls.append({"model": model})
        if len(calls) == 1:
            time.sleep(1.5)  # exceed timeout
            return ("primary-late", 1500, 5, 5)
        return ("fallback-text", 80, 6, 6)

    monkeypatch.setattr(_llm, "chat_completion", _stub)

    _llm.chat_completion_with_fallback(messages=[{"role": "user", "content": "hi"}])

    assert len(calls) == 2
    assert calls[0]["model"] == _pl_config.LLM_MODEL  # primary
    assert calls[1]["model"] == "llama-3.2-3b-instant"  # fallback


def test_double_failure_raises_runtime(monkeypatch):
    """Primary times out AND fallback raises → clean RuntimeError surfaces."""
    monkeypatch.setattr(_p_config, "LATENCY_GREEN_MS", 200)

    calls: list[dict] = []

    def _stub(messages, temperature=0.4, max_tokens=120, model=None, timeout_s=5.0):
        calls.append({"model": model})
        if len(calls) == 1:
            time.sleep(1.5)  # primary exceeds budget
            return ("primary-late", 1500, 5, 5)
        raise RuntimeError("oops")  # fallback also fails

    monkeypatch.setattr(_llm, "chat_completion", _stub)

    with pytest.raises(RuntimeError, match="BON-01 fallback also failed"):
        _llm.chat_completion_with_fallback(
            messages=[{"role": "user", "content": "hi"}],
        )

    assert len(calls) == 2


def test_respond_result_has_fallback_keys():
    """RespondResult TypedDict must carry the two new BON-01 keys."""
    from pipeline.types import RespondResult

    ann = RespondResult.__annotations__
    assert "fallback" in ann
    assert "fallback_model" in ann
    # bool / Optional[str] — verify reasonably without relying on full type
    # equality (typing internals differ across Python versions).
    assert ann["fallback"] is bool
    fb_ann = ann["fallback_model"]
    # Optional[str] reduces to typing.Union[str, NoneType] or str | None.
    assert "Optional" in str(fb_ann) or "Union" in str(fb_ann) or "None" in str(fb_ann)


# ----------------------------------------------------------------------
# Task 2 — generation + orchestrator wiring
# ----------------------------------------------------------------------


def test_generation_propagates_fallback_flag(monkeypatch):
    """First candidate triggers fallback → GenerationResult flips the flag."""
    from pipeline import generation

    seq: list[tuple] = [
        ("c1", 50, 5, 5, True, "llama-3.2-3b-instant"),
        ("c2", 50, 5, 5, False, None),
        ("c3", 50, 5, 5, False, None),
    ]
    counter = {"i": 0}

    def _stub(messages, temperature=0.4, max_tokens=120):
        i = counter["i"]
        counter["i"] += 1
        return seq[i]

    monkeypatch.setattr(generation, "chat_completion_with_fallback", _stub)

    result = generation.generate_three_candidates("sys", "usr")

    assert result["fallback_used"] is True
    assert result["fallback_model"] == "llama-3.2-3b-instant"
    assert result["candidates"] == ["c1", "c2", "c3"]


def test_generation_no_fallback_when_all_succeed(monkeypatch):
    """All 3 candidates succeed within budget → fallback flag False/None."""
    from pipeline import generation

    def _stub(messages, temperature=0.4, max_tokens=120):
        return ("ok", 50, 5, 5, False, None)

    monkeypatch.setattr(generation, "chat_completion_with_fallback", _stub)

    result = generation.generate_three_candidates("sys", "usr")

    assert result["fallback_used"] is False
    assert result["fallback_model"] is None
    assert len(result["candidates"]) == 3


def _stub_orchestrator_inputs(monkeypatch):
    """Hermetic stubs for intent / retrieval / rerank so orchestrator tests
    don't hit Groq, ChromaDB, or the cross-encoder."""
    from pipeline import intent_router, retrieval, reranker, orchestrator

    monkeypatch.setattr(
        intent_router,
        "classify",
        lambda q, conversation_history=None: {
            "intent_class": "personal",
            "confidence": 0.95,
            "fallback_used": False,
            "latency_ms": 10,
        },
    )
    # The orchestrator looks up `classify` via the imported symbol; patch it
    # there too in case Python optimised the lookup.
    monkeypatch.setattr(orchestrator, "classify", lambda q, conversation_history=None: {
        "intent_class": "personal",
        "confidence": 0.95,
        "fallback_used": False,
        "latency_ms": 10,
    })

    fake_evidence = [{"bucket": "daily_routine", "text": "therapy at 3pm", "score": 0.9}]
    monkeypatch.setattr(
        retrieval,
        "search",
        lambda persona, q, top_k=8, priors=None: fake_evidence,
    )
    monkeypatch.setattr(
        orchestrator, "search",
        lambda persona, q, top_k=8, priors=None: fake_evidence,
    )

    # Plan 03-02 BON-02 added a `session_preferred=None` kwarg to rerank().
    # The stubs accept it as a no-op so this fixture stays compatible across
    # Phase 3 plans.
    monkeypatch.setattr(
        reranker,
        "rerank",
        lambda q, cands, top_n=3, session_preferred=None: (fake_evidence, False),
    )
    monkeypatch.setattr(
        orchestrator, "rerank",
        lambda q, cands, top_n=3, session_preferred=None: (fake_evidence, False),
    )


def test_orchestrator_result_has_fallback_keys(monkeypatch):
    """orchestrator.respond() result dict carries fallback=True when generation flips it."""
    from pipeline import generation, orchestrator

    _stub_orchestrator_inputs(monkeypatch)

    seq: list[tuple] = [
        ("c1", 50, 5, 5, True, "llama-3.2-3b-instant"),
        ("c2", 50, 5, 5, False, None),
        ("c3", 50, 5, 5, False, None),
    ]
    counter = {"i": 0}

    def _stub(messages, temperature=0.4, max_tokens=120):
        i = counter["i"]
        counter["i"] += 1
        return seq[i]

    monkeypatch.setattr(generation, "chat_completion_with_fallback", _stub)

    result = orchestrator.respond("aac_user_01", "What time is therapy?", "thumbs_up")

    assert result["fallback"] is True
    assert result["fallback_model"] == "llama-3.2-3b-instant"


def test_orchestrator_default_fallback_is_false(monkeypatch):
    """orchestrator.respond() result dict carries fallback=False on happy path."""
    from pipeline import generation, orchestrator

    _stub_orchestrator_inputs(monkeypatch)

    def _stub(messages, temperature=0.4, max_tokens=120):
        return ("ok", 50, 5, 5, False, None)

    monkeypatch.setattr(generation, "chat_completion_with_fallback", _stub)

    result = orchestrator.respond("aac_user_01", "What time is therapy?", "thumbs_up")

    assert result["fallback"] is False
    assert result["fallback_model"] is None


# ----------------------------------------------------------------------
# Task 3 — app.py inspector chip helper
# ----------------------------------------------------------------------


def test_inspector_renders_fallback_chip_html(tmp_path):
    """app._fallback_chip_html renders the yellow pill with model name; None → ''.

    Run in a subprocess so importing `app` (which transitively pulls cv2 via
    perception/Streamlit lazy-camera-probe) does NOT pollute the parent
    pytest process and break the lazy-import discipline checks in
    test_camera_enum.py / test_cuestream_*.py.
    """
    pytest.importorskip("streamlit")
    import subprocess
    import sys as _sys
    from pathlib import Path

    project_root = Path(__file__).resolve().parent.parent
    script = (
        "import app\n"
        "html = app._fallback_chip_html('llama-3.2-3b-instant')\n"
        "assert 'fallback: llama-3.2-3b-instant' in html, html\n"
        "assert '#F59E0B' in html, html\n"
        "assert app._fallback_chip_html(None) == ''\n"
        "assert app._fallback_chip_html('') == ''\n"
        "print('OK')\n"
    )
    result = subprocess.run(
        [_sys.executable, "-c", script],
        cwd=str(project_root),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, (
        f"subprocess failed: stdout={result.stdout!r} stderr={result.stderr!r}"
    )
    assert "OK" in result.stdout
