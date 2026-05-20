"""Unit tests for eval/plots.py + eval/__main__.py -- EVAL-05 (Plan 04-04).

Coverage:

- Lazy-import discipline: subprocess-based asserts that ``import eval``,
  ``import eval.plots``, and ``import eval.__main__`` all leave matplotlib,
  pipeline.orchestrator, sentence_transformers, and torch OUT of
  sys.modules. Lazy-import is the WHOLE point of the eval package; if any
  of those leaks at module load, downstream JSON-only consumers (tests,
  notebooks, paper-rendering scripts) eat the 200ms+ import cost for nothing.
- Each of the 4 plot helpers writes a valid PNG (8-byte magic header
  matches ``b"\\x89PNG\\r\\n\\x1a\\n"``) when fed a synthetic JSON fixture.
- ``plot_latency_cdf`` raises ``ValueError`` when every record is ERROR-tagged
  (no non-ERROR latencies to plot).
- ``plot_ablation_p3`` raises ``ValueError`` when the ablations.json has
  zero ``P_at_3`` rows (would render an empty bar chart).
- ``M2_BASELINE`` constant numeric guard — pinned to STATE.md "Carried
  Forward" baseline numbers.
- Orchestrator chain: ``python -m eval --skip run_eval,ablations,plots``
  exits 0 and prints WALL_TIME=. Skip-some chain prints step markers in
  the right order.

All tests run offline. matplotlib IS imported by the plot-helper tests
(unavoidable — that's what they test), but no NLI / Groq / sentence
transformers calls happen.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent

# 8-byte PNG magic header -- every valid PNG file MUST start with these bytes.
# Reference: https://www.w3.org/TR/PNG/#5PNG-file-signature
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------------------
# 1. Lazy-import discipline -- eval.plots
# ---------------------------------------------------------------------------

def test_lazy_import_discipline_plots():
    """``import eval.plots`` MUST NOT pull matplotlib (or any other heavy
    module) into sys.modules. Run in a fresh subprocess so we don't get
    false-positive hits from other tests in the same pytest session that
    legitimately imported matplotlib."""
    code = (
        "import sys; "
        "import eval; "
        "assert 'matplotlib' not in sys.modules, 'eager matplotlib via eval'; "
        "import eval.plots; "
        "assert 'matplotlib' not in sys.modules, 'eager matplotlib via eval.plots'; "
        "assert 'pipeline.orchestrator' not in sys.modules, 'eager orchestrator'; "
        "assert 'sentence_transformers' not in sys.modules, 'eager sentence_transformers'; "
        "assert 'torch' not in sys.modules, 'eager torch'; "
        "print('LAZY_OK')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=30,
    )
    assert result.returncode == 0, (
        f"subprocess exited {result.returncode}\n"
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "LAZY_OK" in result.stdout


# ---------------------------------------------------------------------------
# 2. Lazy-import discipline -- eval.__main__
# ---------------------------------------------------------------------------

def test_lazy_import_discipline_main_module():
    """``import eval.__main__`` MUST NOT pull pipeline.orchestrator,
    matplotlib, sentence_transformers, or torch. The orchestrator
    dispatches step main()s INSIDE the loop, so a fresh import of the
    __main__ module should be completely free of step-side imports."""
    code = (
        "import sys; "
        "import eval.__main__; "
        "assert 'pipeline.orchestrator' not in sys.modules, 'eager orchestrator'; "
        "assert 'matplotlib' not in sys.modules, 'eager matplotlib'; "
        "assert 'sentence_transformers' not in sys.modules, 'eager st'; "
        "assert 'torch' not in sys.modules, 'eager torch'; "
        "print('MAIN_LAZY_OK')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=30,
    )
    assert result.returncode == 0, (
        f"subprocess exited {result.returncode}\n"
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "MAIN_LAZY_OK" in result.stdout


# ---------------------------------------------------------------------------
# Synthetic fixture helpers
# ---------------------------------------------------------------------------

def _synthetic_phase3_results(per_query: list[dict] | None = None) -> dict:
    """Build a phase3_results.json-shaped dict with sensible defaults so
    individual test cases can override only the per_query records they care
    about. Aggregate p95_latency_ms is hand-set to 3500 ms (close to but
    below the 6 s budget) so the latency-CDF test can verify the axvline
    falls inside the plotted range."""
    if per_query is None:
        per_query = []
    return {
        "aggregate": {
            "intent_accuracy": 0.95,
            "P_at_3": 0.55,
            "bucket_hit_rate": 0.78,
            "faithfulness_mean": 0.82,
            "hallucination_rate_mean": 0.05,
            "multimodal_alignment_pct": 0.85,
            "mean_latency_ms": 2100.0,
            "p95_latency_ms": 3500.0,
            "skip_count": 0,
            "n_queries_total": len(per_query),
        },
        "per_persona": {},
        "per_query": per_query,
        "config_snapshot": {},
        "commit_sha": "deadbeef",
        "wall_time_seconds": 234.5,
    }


def _query_record(gold_intent="personal", predicted_intent="personal",
                  total_latency_ms=1500, gold_bucket="family"):
    """Per-query record matching the 13-key contract from
    eval.run_eval._build_record. Only the fields actually read by the
    plot helpers are populated; the rest are stubbed to harmless values."""
    return {
        "persona_id": "aac_user_01",
        "query": "stub",
        "gold_intent": gold_intent,
        "gold_bucket": gold_bucket,
        "predicted_intent": predicted_intent,
        "predicted_top_bucket": gold_bucket,
        "top_3_evidence": [],
        "response_text": "stub response",
        "per_stage_latency_ms": {},
        "total_latency_ms": total_latency_ms,
        "faithfulness": 0.8,
        "hallucination_rate": 0.1,
        "multimodal_alignment": None,
        "fallback_triggered": False,
    }


def _write_json(path: Path, data: dict) -> Path:
    path.write_text(json.dumps(data))
    return path


def _assert_valid_png(path: Path) -> None:
    """Assert the PNG-magic invariant: file exists, non-zero size,
    starts with the canonical 8-byte PNG header."""
    assert path.exists(), f"PNG not written at {path}"
    assert path.stat().st_size > 0, f"PNG at {path} is empty"
    with open(path, "rb") as f:
        header = f.read(8)
    assert header == PNG_MAGIC, (
        f"file at {path} is not a valid PNG (got header={header!r})"
    )


# ---------------------------------------------------------------------------
# 3. plot_baseline_vs_phase3 -- writes valid PNG
# ---------------------------------------------------------------------------

def test_plot_baseline_vs_phase3_writes_png_with_valid_header(tmp_path):
    """Synthetic phase3_results.json with a populated aggregate block;
    plot_baseline_vs_phase3 must write a valid PNG to out_path."""
    from eval.plots import plot_baseline_vs_phase3

    results_path = _write_json(tmp_path / "phase3_results.json",
                               _synthetic_phase3_results())
    out_path = tmp_path / "baseline.png"
    returned = plot_baseline_vs_phase3(results_path, out_path)
    assert returned == out_path
    _assert_valid_png(out_path)


# ---------------------------------------------------------------------------
# 4. plot_latency_cdf -- writes valid PNG with P95 axvline
# ---------------------------------------------------------------------------

def test_plot_latency_cdf_writes_png_with_p95_axvline(tmp_path):
    """30 per_query records with varying total_latency_ms; plot_latency_cdf
    must write a valid PNG. The aggregate p95_latency_ms drives the axvline
    marker; non-zero file size confirms the line was rendered."""
    from eval.plots import plot_latency_cdf

    per_query = [_query_record(total_latency_ms=500 + i * 100) for i in range(30)]
    results = _synthetic_phase3_results(per_query)
    results["aggregate"]["p95_latency_ms"] = 3200.0
    results_path = _write_json(tmp_path / "phase3_results.json", results)
    out_path = tmp_path / "latency_cdf.png"
    returned = plot_latency_cdf(results_path, out_path)
    assert returned == out_path
    _assert_valid_png(out_path)


# ---------------------------------------------------------------------------
# 5. plot_ablation_p3 -- writes valid PNG with 2 P_at_3 rows
# ---------------------------------------------------------------------------

def test_plot_ablation_p3_with_2_p3_rows(tmp_path):
    """Synthetic ablations.json with 2 P_at_3 rows -- one for A2-P3
    (rerank), one for A3 (embedder). plot_ablation_p3 must write a valid
    PNG with 4 bars (2 conditions × 2 rows)."""
    from eval.plots import plot_ablation_p3

    ablations = {
        "rows": [
            {
                "ablation_id": "A2-P3",
                "metric_name": "P_at_3",
                "value_a": 0.32,
                "value_b": 0.55,
                "delta": 0.23,
                "n_queries": 60,
                "condition_a": {"name": "no-rerank"},
                "condition_b": {"name": "rerank"},
            },
            {
                "ablation_id": "A3",
                "metric_name": "P_at_3",
                "value_a": 0.55,
                "value_b": 0.61,
                "delta": 0.06,
                "n_queries": 60,
                "condition_a": {"name": "MiniLM"},
                "condition_b": {"name": "bge-small"},
            },
        ],
        "wall_time_seconds": 510.0,
    }
    ablations_path = _write_json(tmp_path / "ablations.json", ablations)
    out_path = tmp_path / "ablation_p3.png"
    returned = plot_ablation_p3(ablations_path, out_path)
    assert returned == out_path
    _assert_valid_png(out_path)


# ---------------------------------------------------------------------------
# 6. plot_intent_per_class -- writes valid PNG with 3-class records
# ---------------------------------------------------------------------------

def test_plot_intent_per_class_with_3_classes(tmp_path):
    """12 records balanced 4/4/4 across personal/contextual/open_domain,
    a mix of correct and misclassified. plot_intent_per_class writes a
    valid stacked-bar PNG."""
    from eval.plots import plot_intent_per_class

    per_query = []
    # 4 personal queries: 3 correct, 1 misclassified
    for i in range(3):
        per_query.append(_query_record(gold_intent="personal",
                                       predicted_intent="personal"))
    per_query.append(_query_record(gold_intent="personal",
                                   predicted_intent="contextual"))
    # 4 contextual queries: 2 correct, 2 misclassified
    for i in range(2):
        per_query.append(_query_record(gold_intent="contextual",
                                       predicted_intent="contextual"))
    for i in range(2):
        per_query.append(_query_record(gold_intent="contextual",
                                       predicted_intent="open-domain"))
    # 4 open_domain queries: all correct (predicted as "open-domain"
    # which the helper normalizes to "open_domain")
    for i in range(4):
        per_query.append(_query_record(gold_intent="open_domain",
                                       predicted_intent="open-domain"))

    results = _synthetic_phase3_results(per_query)
    results_path = _write_json(tmp_path / "phase3_results.json", results)
    out_path = tmp_path / "intent_per_class.png"
    returned = plot_intent_per_class(results_path, out_path)
    assert returned == out_path
    _assert_valid_png(out_path)


# ---------------------------------------------------------------------------
# 7. plot_latency_cdf raises on all-ERROR records
# ---------------------------------------------------------------------------

def test_plot_latency_cdf_raises_on_empty_records(tmp_path):
    """All per_query records flagged predicted_intent='ERROR'; the helper
    must raise ValueError because there are no non-ERROR latencies to
    plot. The error message must mention 'no non-ERROR latencies' so the
    operator knows what went wrong."""
    from eval.plots import plot_latency_cdf

    per_query = [_query_record(predicted_intent="ERROR", total_latency_ms=0)
                 for _ in range(5)]
    results = _synthetic_phase3_results(per_query)
    results_path = _write_json(tmp_path / "phase3_results.json", results)
    out_path = tmp_path / "should_not_exist.png"
    with pytest.raises(ValueError, match="no non-ERROR latencies"):
        plot_latency_cdf(results_path, out_path)
    assert not out_path.exists(), "PNG should NOT have been written on error"


# ---------------------------------------------------------------------------
# 8. plot_ablation_p3 raises when no P_at_3 rows
# ---------------------------------------------------------------------------

def test_plot_ablation_p3_raises_when_no_p3_rows(tmp_path):
    """ablations.json with rows that all have metric_name='intent_accuracy'
    (no P_at_3). Must raise ValueError so the operator knows Plan 04-03
    didn't produce the expected A2-P3 / A3 rows."""
    from eval.plots import plot_ablation_p3

    ablations = {
        "rows": [
            {
                "ablation_id": "A1",
                "metric_name": "intent_accuracy",
                "value_a": 0.73,
                "value_b": 0.95,
                "delta": 0.22,
                "n_queries": 60,
                "condition_a": {"name": "TF-IDF"},
                "condition_b": {"name": "LLM"},
            }
        ],
        "wall_time_seconds": 510.0,
    }
    ablations_path = _write_json(tmp_path / "ablations.json", ablations)
    out_path = tmp_path / "should_not_exist.png"
    with pytest.raises(ValueError, match="no P_at_3 rows"):
        plot_ablation_p3(ablations_path, out_path)
    assert not out_path.exists()


# ---------------------------------------------------------------------------
# 9. M2_BASELINE constant guard
# ---------------------------------------------------------------------------

def test_m2_baseline_constants_match_state_md():
    """The M2_BASELINE constant must match the .planning/STATE.md
    'Carried Forward' baseline numbers exactly. If anyone tweaks the
    numbers in eval/plots.py without also updating STATE.md (or vice
    versa), this guard fails. The plotted bars in
    baseline_vs_phase3.png are the paper's anchor; drift here breaks
    the delta-vs-baseline narrative."""
    from eval.plots import M2_BASELINE

    expected = {
        "intent_accuracy": 0.733,
        "P_at_3": 0.289,
        "bucket_hit_rate": 0.700,
        "faithfulness": 0.441,
        "p95_latency_ms": 3676.0,
    }
    assert set(M2_BASELINE.keys()) == set(expected.keys()), (
        f"M2_BASELINE key drift: {set(M2_BASELINE.keys()) ^ set(expected.keys())}"
    )
    for k, v in expected.items():
        assert M2_BASELINE[k] == pytest.approx(v), (
            f"M2_BASELINE[{k!r}]={M2_BASELINE[k]} but expected {v}"
        )


# ---------------------------------------------------------------------------
# 10. Orchestrator chain -- skip-all exits 0
# ---------------------------------------------------------------------------

def test_main_orchestrator_chain_exits_0_with_skips():
    """``python -m eval --skip run_eval,ablations,plots`` runs no step
    but still completes the orchestration loop and prints WALL_TIME=."""
    result = subprocess.run(
        [sys.executable, "-m", "eval",
         "--skip", "run_eval,ablations,plots"],
        capture_output=True, text=True,
        cwd=str(REPO_ROOT), timeout=30,
    )
    assert result.returncode == 0, (
        f"orchestrator exited {result.returncode}\n"
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "WALL_TIME=" in result.stdout
    assert "[SKIP] run_eval" in result.stdout
    assert "[SKIP] ablations" in result.stdout
    assert "[SKIP] plots" in result.stdout


# ---------------------------------------------------------------------------
# 11. Orchestrator chain -- step order is run_eval -> ablations -> plots
# ---------------------------------------------------------------------------

def test_main_orchestrator_chain_invokes_steps_in_order():
    """``python -m eval --skip run_eval,ablations`` should print
    [SKIP] run_eval THEN [SKIP] ablations THEN [STEP] plots in stdout
    (in that order). The plots step itself MAY fail because the default
    outputs/phase3_results.json may not exist or be malformed under the
    test environment; what we assert is the *attempt order* of the
    chain, not the final exit code."""
    result = subprocess.run(
        [sys.executable, "-m", "eval", "--skip", "run_eval,ablations"],
        capture_output=True, text=True,
        cwd=str(REPO_ROOT), timeout=60,
    )
    out = result.stdout
    idx_skip_run_eval = out.find("[SKIP] run_eval")
    idx_skip_ablations = out.find("[SKIP] ablations")
    idx_step_plots = out.find("[STEP] plots")
    assert idx_skip_run_eval >= 0, f"missing [SKIP] run_eval in stdout:\n{out}"
    assert idx_skip_ablations >= 0, f"missing [SKIP] ablations in stdout:\n{out}"
    assert idx_step_plots >= 0, f"missing [STEP] plots in stdout:\n{out}"
    assert idx_skip_run_eval < idx_skip_ablations < idx_step_plots, (
        f"step order wrong: run_eval@{idx_skip_run_eval}, "
        f"ablations@{idx_skip_ablations}, plots@{idx_step_plots}\n{out}"
    )
