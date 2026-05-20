"""Unit tests for eval/ablations.py + eval/entity_overlap.py -- EVAL-04.

Coverage:
- Lazy-import discipline (subprocess; no pipeline.orchestrator / matplotlib /
  sentence_transformers in sys.modules after `import eval.ablations`).
- entity_overlap_score: math correctness, stopword + short-token filter,
  vacuous-truth on empty response and empty evidence.
- A1 row shape: 8-key schema; metric_name == "intent_accuracy"; delta == b - a.
- A2 returns 2 rows: P_at_3 + faithfulness_mean (ablation_id A2-P3 / A2-FAITH).
- A3 calls _run_60_with_override twice with the right embedder_override
  (MiniLM first, EMBEDDER_ABLATION second).
- A4 reads a synthetic phase3_results.json offline -- no Groq calls,
  no real NLI model load (score_response is monkeypatched).
- main() writes ablations.json with shape {rows: [...], wall_time_seconds: float}.
- _run_60_with_override save-restore invariant: pipeline.config.RERANK_TOP and
  pipeline.config.EMBEDDER are restored to their pre-call values even when
  the loop body raises (try/finally guarantee).
- ABLATION bge-small-en-v1.5 reference: A3 routes through
  pipeline.config.EMBEDDER_ABLATION, NOT a hard-coded duplicate string in
  the functional path (a single literal allowed in module docstring).

All tests run offline. _run_60_with_override is monkeypatched to a stub
that returns hand-rolled records (so respond() / Groq are never invoked
in the ablation row-shape tests). For the save-restore invariant test,
the real _run_60_with_override is exercised but with _retry_respond
monkeypatched to raise immediately.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import eval.ablations as ablations
from eval.entity_overlap import entity_overlap_score

REPO_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_record(persona_id="aac_user_01", gold_intent="personal",
                 gold_bucket="family", predicted_intent="personal",
                 top_bucket="family", faithfulness=0.8,
                 hallucination=0.1, latency=1500):
    """Hand-rolled per-query record matching the 13-key contract from
    eval.run_eval._build_record."""
    return {
        "persona_id": persona_id,
        "query": "stub query",
        "gold_intent": gold_intent,
        "gold_bucket": gold_bucket,
        "predicted_intent": predicted_intent,
        "predicted_top_bucket": top_bucket,
        "top_3_evidence": [
            {"bucket": top_bucket, "score": 0.5, "text_preview": "evidence stub text"},
            {"bucket": "preferences", "score": 0.4, "text_preview": "another stub"},
            {"bucket": "social", "score": 0.3, "text_preview": "a third stub"},
        ],
        "response_text": "Stub response.",
        "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                 "generate": latency - 350, "total": latency},
        "total_latency_ms": latency,
        "faithfulness": faithfulness,
        "hallucination_rate": hallucination,
        "multimodal_alignment": None,
        "fallback_triggered": False,
    }


def _stub_60_records(n_correct: int = 60, n_total: int = 60) -> list[dict]:
    """Return n_total per-query records, first n_correct having
    predicted_intent == gold_intent and the rest mismatching."""
    out: list[dict] = []
    for i in range(n_total):
        if i < n_correct:
            out.append(_make_record(predicted_intent="personal", gold_intent="personal"))
        else:
            out.append(_make_record(predicted_intent="contextual", gold_intent="personal"))
    return out


# ---------------------------------------------------------------------------
# 1. Lazy-import discipline
# ---------------------------------------------------------------------------

def test_lazy_import_discipline():
    """`import eval.ablations` MUST NOT pull pipeline.orchestrator,
    matplotlib, or sentence_transformers into sys.modules. Run in a fresh
    subprocess so other tests in the same pytest session don't produce
    false-positive hits."""
    code = (
        "import sys; import eval.ablations; "
        "assert 'pipeline.orchestrator' not in sys.modules, 'eager orchestrator'; "
        "assert 'matplotlib' not in sys.modules, 'eager matplotlib'; "
        "assert 'sentence_transformers' not in sys.modules, 'eager sentence_transformers'; "
        "assert 'torch' not in sys.modules, 'eager torch'; "
        "print('OK')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=30,
    )
    assert result.returncode == 0, (
        f"subprocess exited {result.returncode}\n"
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "OK" in result.stdout


# ---------------------------------------------------------------------------
# 2-3. entity_overlap_score
# ---------------------------------------------------------------------------

def test_entity_overlap_score_basic():
    """Math correctness on a small hand-rolled example.

    Response tokens (after stopword + short-token filter):
        "therapy schedule eight am" -> {therapy, schedule, eight} (am < 3 chars)
    Evidence tokens (after filter):
        "therapy at eight am sharp" -> {therapy, eight, sharp}
            ("at" stopword, "am" too short)
    Overlap = {therapy, eight} -> 2 / 3 = 0.666...
    """
    r = entity_overlap_score("therapy schedule eight am",
                             "therapy at eight am sharp")
    assert r["n_response_tokens"] == 3, r
    assert r["n_overlap"] == 2, r
    assert r["overlap_score"] == pytest.approx(2 / 3), r

    # Empty response -> vacuous-truth (cannot be unfaithful with nothing).
    r_empty_resp = entity_overlap_score("", "anything")
    assert r_empty_resp == {"overlap_score": 1.0, "n_response_tokens": 0, "n_overlap": 0}

    # Empty evidence -> vacuous-truth (cannot prove unfaithfulness without premise).
    r_empty_evid = entity_overlap_score("hello world", "")
    assert r_empty_evid["overlap_score"] == 1.0
    assert r_empty_evid["n_response_tokens"] >= 1
    assert r_empty_evid["n_overlap"] == 0


def test_entity_overlap_drops_stopwords_and_short_tokens():
    """`entity_overlap_score("the a is x to therapy", "I have therapy")`:
    response tokens after filter = {therapy} (a/the/is/to dropped as
    stopwords; x dropped as too short).
    Evidence tokens after filter = {therapy} ("I", "have" -> "have" is
    stopword; "I" too short / not alpha-runs >= 3).
    Overlap = {therapy}; score = 1.0.
    """
    r = entity_overlap_score("the a is x to therapy", "I have therapy")
    assert r["n_response_tokens"] == 1, r
    assert r["n_overlap"] == 1, r
    assert r["overlap_score"] == 1.0, r


# ---------------------------------------------------------------------------
# 4. A1 row shape
# ---------------------------------------------------------------------------

def test_run_a1_row_shape_with_stubbed_60_set(monkeypatch):
    """run_a1() returns the locked 8-key schema; metric_name is
    intent_accuracy; delta = value_b - value_a numerically.

    Stub _run_60_with_override so the test runs offline (no Groq, no
    intent_router LLM, no retrieval). First call (TF-IDF) gets 30/60
    correct; second call (LLM default) gets 50/60 correct.
    """
    call_count = {"n": 0}

    def fake_run_60(condition_name, intent_router_override=None,
                    rerank_top_override=None, embedder_override=None):
        call_count["n"] += 1
        if call_count["n"] == 1:
            # condition A — TF-IDF
            return _stub_60_records(n_correct=30, n_total=60)
        return _stub_60_records(n_correct=50, n_total=60)

    monkeypatch.setattr(ablations, "_run_60_with_override", fake_run_60)

    row = ablations.run_a1()
    expected_keys = {
        "ablation_id", "condition_a", "condition_b", "metric_name",
        "value_a", "value_b", "delta", "n_queries",
    }
    assert set(row.keys()) == expected_keys, set(row.keys())
    assert row["ablation_id"] == "A1"
    assert row["metric_name"] == "intent_accuracy"
    assert row["value_a"] == pytest.approx(30 / 60)
    assert row["value_b"] == pytest.approx(50 / 60)
    assert row["delta"] == pytest.approx(row["value_b"] - row["value_a"])
    assert row["n_queries"] == 60
    assert call_count["n"] == 2


# ---------------------------------------------------------------------------
# 5. A2 — two rows
# ---------------------------------------------------------------------------

def test_run_a2_returns_two_rows_with_p3_and_faithfulness(monkeypatch):
    """run_a2() returns exactly 2 rows: ablation_id A2-P3 (metric P_at_3)
    and A2-FAITH (metric faithfulness_mean). Both rows share condition_a /
    condition_b and have n_queries == 60.
    """
    def fake_run_60(condition_name, intent_router_override=None,
                    rerank_top_override=None, embedder_override=None):
        # 30 personal rows so P@3 denominator is non-empty.
        return _stub_60_records(n_correct=60, n_total=60)

    monkeypatch.setattr(ablations, "_run_60_with_override", fake_run_60)

    rows = ablations.run_a2()
    assert isinstance(rows, list)
    assert len(rows) == 2, len(rows)

    p3_row, faith_row = rows
    assert p3_row["ablation_id"] == "A2-P3"
    assert p3_row["metric_name"] == "P_at_3"
    assert faith_row["ablation_id"] == "A2-FAITH"
    assert faith_row["metric_name"] == "faithfulness_mean"

    expected_keys = {
        "ablation_id", "condition_a", "condition_b", "metric_name",
        "value_a", "value_b", "delta", "n_queries",
    }
    assert set(p3_row.keys()) == expected_keys
    assert set(faith_row.keys()) == expected_keys


# ---------------------------------------------------------------------------
# 6. A3 — embedder override plumbing
# ---------------------------------------------------------------------------

def test_run_a3_uses_embedder_override_via_kwarg(monkeypatch):
    """run_a3() invokes _run_60_with_override exactly twice with
    embedder_override pinned to (1) p_config.EMBEDDER (MiniLM) and
    (2) p_config.EMBEDDER_ABLATION (bge). The metric is P_at_3.
    """
    from pipeline import config as p_config
    captured_calls: list[dict] = []

    def fake_run_60(condition_name, intent_router_override=None,
                    rerank_top_override=None, embedder_override=None):
        captured_calls.append({
            "condition_name": condition_name,
            "embedder_override": embedder_override,
            "rerank_top_override": rerank_top_override,
            "intent_router_override": intent_router_override,
        })
        return _stub_60_records(n_correct=45, n_total=60)

    monkeypatch.setattr(ablations, "_run_60_with_override", fake_run_60)

    row = ablations.run_a3()
    assert row["ablation_id"] == "A3"
    assert row["metric_name"] == "P_at_3"
    assert len(captured_calls) == 2, captured_calls
    assert captured_calls[0]["embedder_override"] == p_config.EMBEDDER
    assert captured_calls[1]["embedder_override"] == p_config.EMBEDDER_ABLATION
    # Sanity: the bge ablation constant is the documented bge-small-en-v1.5.
    assert "bge-small-en-v1.5" in p_config.EMBEDDER_ABLATION


# ---------------------------------------------------------------------------
# 7. A4 — offline re-score, no Groq
# ---------------------------------------------------------------------------

def test_run_a4_reads_phase3_results_json_with_no_groq_calls(monkeypatch, tmp_path):
    """A4 reads a synthetic phase3_results.json + re-scores with both
    entity_overlap_score and a stubbed score_response (no real NLI model).
    Asserts the 8-key schema + the metric and that no orchestrator import
    happens — the test runs in well under 5 seconds.
    """
    fake_payload = {
        "per_query": [
            {
                "persona_id": "aac_user_01",
                "predicted_intent": "personal",
                "response_text": "Therapy at eight am.",
                "top_3_evidence": [
                    {"bucket": "daily_routine", "score": 0.5,
                     "text_preview": "therapy schedule eight am sharp"},
                    {"bucket": "medical", "score": 0.4,
                     "text_preview": "neurologist appointment"},
                ],
            },
            {
                "persona_id": "aac_user_02",
                "predicted_intent": "personal",
                "response_text": "Sushi.",
                "top_3_evidence": [
                    {"bucket": "preferences", "score": 0.6,
                     "text_preview": "favourite food sushi"},
                ],
            },
            {
                "persona_id": "aac_user_03",
                "predicted_intent": "ERROR",  # excluded
                "response_text": "",
                "top_3_evidence": [],
            },
        ]
    }
    payload_path = tmp_path / "phase3_results.json"
    with open(payload_path, "w") as f:
        json.dump(fake_payload, f)

    # Stub score_response so the test runs offline (no NLI model download).
    import eval.faithfulness as ef
    monkeypatch.setattr(
        ef, "score_response",
        lambda *a, **kw: {"faithfulness": 0.9, "hallucination_rate": 0.05, "n_sentences": 1},
    )
    # Stub _build_profile_summary to skip pipeline.data_loader.load_profile.
    import eval.run_eval as run_eval_mod
    monkeypatch.setattr(run_eval_mod, "_build_profile_summary",
                        lambda persona_id: f"stub-profile-{persona_id}")

    import time as _time
    t0 = _time.perf_counter()
    row = ablations.run_a4(payload_path)
    elapsed = _time.perf_counter() - t0
    # If A4 had attempted real Groq / model load, this would balloon past 5s.
    assert elapsed < 5.0, f"A4 took {elapsed:.2f}s — possibly hit the network"

    expected_keys = {
        "ablation_id", "condition_a", "condition_b", "metric_name",
        "value_a", "value_b", "delta", "n_queries",
    }
    assert set(row.keys()) == expected_keys, set(row.keys())
    assert row["ablation_id"] == "A4"
    assert row["metric_name"] == "faithfulness_mean"
    # 2 kept records (the ERROR row is excluded).
    assert row["n_queries"] == 2
    # value_b is the NLI mean — stubbed to 0.9 per record so mean == 0.9.
    assert row["value_b"] == pytest.approx(0.9)
    # delta = b - a; both are well-defined (no NaN).
    assert row["delta"] == pytest.approx(row["value_b"] - row["value_a"])


# ---------------------------------------------------------------------------
# 8. main() writes ablations.json with the right shape
# ---------------------------------------------------------------------------

def test_main_writes_ablations_json_with_correct_shape(monkeypatch, tmp_path):
    """main() with --only A1,A2,A3,A4 writes a JSON file with shape
    {rows: [5 entries], wall_time_seconds: float}; each row carries the
    8-key schema."""
    expected_keys = {
        "ablation_id", "condition_a", "condition_b", "metric_name",
        "value_a", "value_b", "delta", "n_queries",
    }

    def stub_row(ablation_id="X", metric="metric_x"):
        return {
            "ablation_id": ablation_id,
            "condition_a": {"name": "a", "details": "..."},
            "condition_b": {"name": "b", "details": "..."},
            "metric_name": metric,
            "value_a": 0.1,
            "value_b": 0.2,
            "delta": 0.1,
            "n_queries": 60,
        }

    monkeypatch.setattr(ablations, "run_a1", lambda: stub_row("A1", "intent_accuracy"))
    monkeypatch.setattr(ablations, "run_a2", lambda: [
        stub_row("A2-P3", "P_at_3"),
        stub_row("A2-FAITH", "faithfulness_mean"),
    ])
    monkeypatch.setattr(ablations, "run_a3", lambda: stub_row("A3", "P_at_3"))
    monkeypatch.setattr(ablations, "run_a4", lambda path: stub_row("A4", "faithfulness_mean"))

    # Make A4's phase3_results.json check pass (it must exist).
    fake_results = tmp_path / "phase3_results.json"
    fake_results.write_text(json.dumps({"per_query": []}))

    out_path = tmp_path / "ablations.json"
    monkeypatch.setattr(
        sys, "argv",
        ["eval.ablations", "--only", "A1,A2,A3,A4",
         "--results", str(fake_results),
         "--out", str(out_path)],
    )
    rc = ablations.main()
    assert rc == 0
    assert out_path.exists()

    with open(out_path) as f:
        payload = json.load(f)
    assert "rows" in payload
    assert "wall_time_seconds" in payload
    assert isinstance(payload["wall_time_seconds"], (int, float))
    rows = payload["rows"]
    # A1 (1) + A2 (2) + A3 (1) + A4 (1) = 5 rows
    assert len(rows) == 5, len(rows)
    for row in rows:
        assert set(row.keys()) == expected_keys, (row["ablation_id"], set(row.keys()))


# ---------------------------------------------------------------------------
# 9. Save-restore invariant on exception
# ---------------------------------------------------------------------------

def test_save_restore_config_invariant(monkeypatch):
    """If _retry_respond raises during the loop body, the try/finally
    in _run_60_with_override MUST restore pipeline.config.RERANK_TOP and
    pipeline.config.EMBEDDER to their pre-call values.

    We sentinel RERANK_TOP to 999 before the call, force the loop body to
    raise inside _retry_respond, call _run_60_with_override with
    rerank_top_override=0, and assert RERANK_TOP == 999 afterwards (the
    finally branch ran even though an exception bubbled into the loop).

    (The plan example wraps the call in pytest.raises, but in practice
    _run_60_with_override SWALLOWS per-record exceptions via its inner
    try/except and writes ERROR records — so the outer try/finally doesn't
    see the exception, but the restore still runs at function exit. We
    test BOTH variants for robustness.)
    """
    from pipeline import config as p_config
    import eval.run_eval as run_eval_mod

    saved_real_rerank = p_config.RERANK_TOP
    saved_real_embedder = p_config.EMBEDDER
    try:
        p_config.RERANK_TOP = 999
        p_config.EMBEDDER = "sentinel-embedder"

        # Force per-record _retry_respond to raise; _run_60_with_override
        # catches per-record and records ERROR rows.
        def boom(*_a, **_kw):
            raise RuntimeError("synthetic per-record blow-up")
        monkeypatch.setattr(run_eval_mod, "_retry_respond", boom)
        # Skip fixture registration (load_profile is a registry call;
        # we don't need real folders for this test).
        monkeypatch.setattr(run_eval_mod, "_register_fixture_folders", lambda: None)
        # Stub _build_profile_summary so we don't hit data_loader.load_profile.
        monkeypatch.setattr(
            run_eval_mod, "_build_profile_summary",
            lambda persona_id: f"stub-profile-{persona_id}",
        )

        records = ablations._run_60_with_override(
            "test-finally", rerank_top_override=0,
        )
        # All rows came out as ERROR; the count matches the eval set.
        assert len(records) == 60
        assert all(r["predicted_intent"] == "ERROR" for r in records), (
            "expected all per-record exceptions to land as ERROR rows"
        )

        # The CRITICAL invariant — config restored even though loop body raised.
        assert p_config.RERANK_TOP == 999, (
            f"RERANK_TOP not restored: {p_config.RERANK_TOP}"
        )
        assert p_config.EMBEDDER == "sentinel-embedder", (
            f"EMBEDDER not restored: {p_config.EMBEDDER}"
        )
    finally:
        # Test cleanup — restore the real values regardless of test outcome.
        p_config.RERANK_TOP = saved_real_rerank
        p_config.EMBEDDER = saved_real_embedder


def test_save_restore_config_invariant_on_outer_exception(monkeypatch):
    """Stronger variant: force an exception OUTSIDE the inner try/except,
    e.g. _load_eval_queries() raising. The outer try/finally must STILL
    restore RERANK_TOP / EMBEDDER and re-raise to the caller.
    """
    from pipeline import config as p_config
    import eval.run_eval as run_eval_mod

    saved_real_rerank = p_config.RERANK_TOP
    saved_real_embedder = p_config.EMBEDDER
    try:
        p_config.RERANK_TOP = 777
        p_config.EMBEDDER = "outer-sentinel"

        def boom_outer():
            raise RuntimeError("synthetic outer blow-up before the loop")
        monkeypatch.setattr(run_eval_mod, "_load_eval_queries", boom_outer)
        monkeypatch.setattr(run_eval_mod, "_register_fixture_folders", lambda: None)

        with pytest.raises(RuntimeError, match="synthetic outer blow-up"):
            ablations._run_60_with_override(
                "test-outer", rerank_top_override=0,
            )

        # The finally restored both knobs even though we re-raised.
        assert p_config.RERANK_TOP == 777
        assert p_config.EMBEDDER == "outer-sentinel"
    finally:
        p_config.RERANK_TOP = saved_real_rerank
        p_config.EMBEDDER = saved_real_embedder


# ---------------------------------------------------------------------------
# 10. Hex-pin regression — bge model referenced via EMBEDDER_ABLATION,
# not double-hardcoded in the functional path.
# ---------------------------------------------------------------------------

def test_ablation_bge_model_pinned_via_config_constant():
    """A3 routes through pipeline.config.EMBEDDER_ABLATION (single source
    of truth) rather than hard-coding "BAAI/bge-small-en-v1.5" in the
    functional path. Acceptable variants: bare bge-small-en-v1.5 references
    in the docstring / details string are fine. The functional reference
    must be via p_config.EMBEDDER_ABLATION.
    """
    src = open(REPO_ROOT / "eval" / "ablations.py").read()

    # The bge model name string can appear in docstrings / details strings
    # (those are documentation, not the functional path), but the
    # functional reference path MUST use p_config.EMBEDDER_ABLATION.
    assert "EMBEDDER_ABLATION" in src, (
        "ablations.py must reference p_config.EMBEDDER_ABLATION for A3"
    )

    # The bge model name should appear at least once for documentation
    # (in details strings).
    assert "bge-small-en-v1.5" in src, (
        "ablations.py should mention bge-small-en-v1.5 at least once "
        "(in the A3 condition details string)"
    )

    # No raw `"BAAI/bge-small-en-v1.5"` literal in the FUNCTIONAL path.
    # We allow it inside docstrings / comments — but if the FULL canonical
    # form `"BAAI/bge-small-en-v1.5"` appears in a non-trivial executable
    # context, that's a smell. We assert at-most-one BAAI/bge literal so
    # at most one description line can hard-code it; everything else flows
    # through the constant.
    full_literal_count = src.count('"BAAI/bge-small-en-v1.5"')
    assert full_literal_count <= 1, (
        f"Found {full_literal_count} hard-coded \"BAAI/bge-small-en-v1.5\" "
        f"literals in eval/ablations.py — should reference "
        f"pipeline.config.EMBEDDER_ABLATION instead."
    )

    # And confirm the constant itself is what we expect.
    from pipeline import config as p_config
    assert p_config.EMBEDDER_ABLATION == "BAAI/bge-small-en-v1.5"
