"""EVAL-05: matplotlib plots for the Phase 4 paper figures.

Reads outputs/phase3_results.json (Plan 04-02) and outputs/ablations.json
(Plan 04-03), produces 4 PNG figures:

  - outputs/baseline_vs_phase3.png  : grouped bars, M2 baseline vs Phase 3
  - outputs/latency_cdf.png         : CDF of total_latency_ms with P95 marker
  - outputs/ablation_p3.png         : bar chart of P@3 across ablation conditions
  - outputs/intent_per_class.png    : per-class accuracy stacked bar

Run:
    python -m eval.plots
    python -m eval.plots --results outputs/phase3_results.json --ablations outputs/ablations.json
    python -m eval.plots --only baseline,latency

matplotlib is imported INSIDE each plot function (NOT at module top) so
`import eval.plots` leaves matplotlib OUT of sys.modules. The 4 plot
functions each raise a clean ImportError pointing at `pip install
matplotlib` if matplotlib is absent.

Locked-decisions reference: 04-CONTEXT.md `<decisions>` Plots block:
- Library: matplotlib only. No seaborn/plotly. Style:
  ``plt.style.use("seaborn-v0_8-whitegrid")`` if available else default.
- DPI: 150 for paper. PNG only.
- Output paths: outputs/baseline_vs_phase3.png, outputs/latency_cdf.png,
  outputs/ablation_p3.png, outputs/intent_per_class.png.

The ``M2_BASELINE`` constant is the SINGLE source of truth for the Milestone-2
anchor numbers used by ``plot_baseline_vs_phase3``. If
``.planning/STATE.md`` "Carried Forward" baseline numbers ever change, this
constant MUST be updated in lockstep — there is a unit test
(``test_m2_baseline_constants_match_state_md``) that guards this invariant.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = REPO_ROOT / "outputs"

# M2 baseline anchor numbers from .planning/STATE.md "Carried Forward".
# Used by plot_baseline_vs_phase3 to draw the comparison bars. Keep
# in sync with STATE.md if those numbers ever change.
M2_BASELINE = {
    "intent_accuracy": 0.733,
    "P_at_3": 0.289,
    "bucket_hit_rate": 0.700,
    "faithfulness": 0.441,
    "p95_latency_ms": 3676.0,
}

# DPI for paper-quality figures (locked by 04-CONTEXT.md <decisions> Plots).
PLOT_DPI = 150


def _import_pyplot():
    """Lazy matplotlib.pyplot import with clean error message.

    matplotlib is imported INSIDE this helper (not at module top) so
    ``import eval.plots`` leaves matplotlib OUT of sys.modules. The Agg
    backend is selected BEFORE pyplot is imported so the plotting code
    works in headless / CI / tmux-only environments without a display
    server.
    """
    try:
        import matplotlib
        matplotlib.use("Agg")  # headless backend — no display required
        import matplotlib.pyplot as plt
    except ImportError as e:
        raise ImportError(
            "eval.plots requires matplotlib. Install with:\n"
            "  pip install 'matplotlib>=3.5,<4'\n"
            f"(import error: {e})"
        ) from e
    # Locked style per CONTEXT.md <decisions> Plots
    try:
        plt.style.use("seaborn-v0_8-whitegrid")
    except (OSError, ValueError):
        pass  # fall back to matplotlib default
    return plt


def _read_json(path: Path) -> dict:
    """Read a JSON file from disk and return the deserialized dict."""
    with open(path) as f:
        return json.load(f)


def plot_baseline_vs_phase3(
    results_path: Path,
    out_path: Path,
) -> Path:
    """Grouped bar chart: M2 baseline (anchor numbers) vs Phase 3 aggregate.

    x-axis: 5 metrics (intent_accuracy, P@3, bucket_hit_rate, faithfulness,
    latency_P95 in seconds). All five bars share a single y-axis; the
    latency bar is rendered in seconds (not ms) so it visually slots into
    the same 0..several scale as the other 0..1 score bars. Each bar is
    annotated with its raw numeric value above the bar.
    """
    plt = _import_pyplot()
    data = _read_json(results_path)
    agg = data["aggregate"]

    metric_labels = ["intent_acc", "P@3", "bucket_hit", "faithfulness", "latency_P95(s)"]
    baseline_vals = [
        M2_BASELINE["intent_accuracy"],
        M2_BASELINE["P_at_3"],
        M2_BASELINE["bucket_hit_rate"],
        M2_BASELINE["faithfulness"],
        M2_BASELINE["p95_latency_ms"] / 1000.0,
    ]
    phase3_vals = [
        agg["intent_accuracy"],
        agg["P_at_3"],
        agg["bucket_hit_rate"],
        agg["faithfulness_mean"],
        agg["p95_latency_ms"] / 1000.0,
    ]

    x = list(range(len(metric_labels)))
    width = 0.4

    fig, ax = plt.subplots(figsize=(9, 5))
    ax.bar([i - width / 2 for i in x], baseline_vals, width=width,
           label="M2 Baseline", color="#A0AEC0")
    ax.bar([i + width / 2 for i in x], phase3_vals, width=width,
           label="Phase 3", color="#3182CE")
    ax.set_xticks(x)
    ax.set_xticklabels(metric_labels)
    ax.set_ylabel("Score (0-1) / Latency P95 (seconds; lower is better)")
    ax.set_title("Milestone 2 Baseline vs Phase 3")
    ax.legend(loc="upper right")
    # Annotate each bar with its raw numeric value so the reader can
    # read off the exact number without squinting at the y-axis.
    for i, (b, p) in enumerate(zip(baseline_vals, phase3_vals)):
        ax.text(i - width / 2, b + 0.02, f"{b:.2f}", ha="center", fontsize=8)
        ax.text(i + width / 2, p + 0.02, f"{p:.2f}", ha="center", fontsize=8)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=PLOT_DPI)
    plt.close(fig)
    return out_path


def plot_latency_cdf(
    results_path: Path,
    out_path: Path,
) -> Path:
    """CDF of total_latency_ms with vertical P95 marker.

    Sorted ascending latencies on the x-axis, cumulative fraction on the
    y-axis. A vertical dashed red line marks the aggregate P95 latency
    (annotated with the raw value in ms). A second vertical dotted grey
    line marks the 6 s end-to-end budget from the course spec
    (CLAUDE.md "Latency budget: < 6 s").

    ERROR-tagged records (predicted_intent == "ERROR") are excluded from
    the CDF — they carry a synthetic latency_ms of 0 from the harness's
    `_record_error` path, which would otherwise visually anchor the CDF's
    leftmost edge at 0. Raises ValueError if the result has zero
    non-ERROR records (cannot plot an empty CDF).
    """
    plt = _import_pyplot()
    data = _read_json(results_path)
    per_query = [r for r in data.get("per_query", [])
                 if r.get("predicted_intent") != "ERROR"]
    latencies = sorted(r["total_latency_ms"] for r in per_query)
    if not latencies:
        raise ValueError(
            f"plot_latency_cdf: no non-ERROR latencies in {results_path}; "
            f"cannot plot empty CDF."
        )
    n = len(latencies)
    cdf = [(i + 1) / n for i in range(n)]
    p95_ms = data["aggregate"]["p95_latency_ms"]

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.plot(latencies, cdf, color="#3182CE", linewidth=2,
            label="Phase 3 latency CDF")
    ax.axvline(x=p95_ms, color="#E53E3E", linestyle="--", linewidth=1.5,
               label=f"P95 = {p95_ms:.0f} ms")
    ax.axvline(x=6000, color="#A0AEC0", linestyle=":", linewidth=1.0,
               label="6 s budget (course spec)")
    ax.set_xlabel("Total end-to-end latency (ms)")
    ax.set_ylabel("Cumulative fraction of queries")
    ax.set_title(f"End-to-end Latency CDF (n={n})")
    ax.legend(loc="lower right")
    ax.set_ylim(0, 1.05)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=PLOT_DPI)
    plt.close(fig)
    return out_path


def plot_ablation_p3(
    ablations_path: Path,
    out_path: Path,
) -> Path:
    """Bar chart of P@3 across ablation conditions.

    Pulls every row in ablations.json with metric_name == 'P_at_3' and
    plots condition_a + condition_b side-by-side per ablation_id.
    Condition A bars (M2 baseline / no-rerank / etc.) are tinted grey,
    condition B bars (Phase 3 / with-rerank / bge embedder) are tinted
    blue, so the visual story (B beats A) is obvious at a glance.

    Raises ValueError if no P_at_3 rows are present — that means
    Plan 04-03 didn't run A2-P3 / A3, which is a setup bug, not a plot bug.
    """
    plt = _import_pyplot()
    data = _read_json(ablations_path)
    rows = [r for r in data.get("rows", [])
            if r.get("metric_name") == "P_at_3"]
    if not rows:
        raise ValueError(
            f"plot_ablation_p3: no P_at_3 rows in {ablations_path}; "
            f"check Plan 04-03 ran A2 and A3."
        )

    labels: list[str] = []
    values: list[float] = []
    is_condition_a: list[bool] = []
    for r in rows:
        # condition_a / condition_b may be a dict {"name": "..."} or a
        # plain string depending on Plan 04-03's exact serialization;
        # tolerate both.
        ca = r.get("condition_a", {})
        cb = r.get("condition_b", {})
        ca_name = ca.get("name") if isinstance(ca, dict) else str(ca)
        cb_name = cb.get("name") if isinstance(cb, dict) else str(cb)
        labels.append(f"{r['ablation_id']}\n{ca_name}")
        values.append(r["value_a"])
        is_condition_a.append(True)
        labels.append(f"{r['ablation_id']}\n{cb_name}")
        values.append(r["value_b"])
        is_condition_a.append(False)

    x = list(range(len(labels)))
    fig, ax = plt.subplots(figsize=(max(8, len(labels) * 1.2), 5))
    bars = ax.bar(x, values, color="#3182CE")
    # Tint condition_a bars grey so each (a, b) pair is visually a
    # baseline-vs-phase3 contrast.
    for i, bar in enumerate(bars):
        if is_condition_a[i]:
            bar.set_color("#A0AEC0")
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=8)
    ax.set_ylabel("P@3 (top-3 evidence buckets contain gold)")
    ax.set_title("Retrieval P@3 Across Ablation Conditions")
    ax.set_ylim(0, max(values) * 1.15 if values else 1.0)
    for i, v in enumerate(values):
        ax.text(i, v + 0.01, f"{v:.2f}", ha="center", fontsize=8)
    ax.legend(handles=[
        plt.Rectangle((0, 0), 1, 1, color="#A0AEC0", label="condition A (baseline)"),
        plt.Rectangle((0, 0), 1, 1, color="#3182CE", label="condition B (Phase 3)"),
    ], loc="upper left")

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=PLOT_DPI)
    plt.close(fig)
    return out_path


def plot_intent_per_class(
    results_path: Path,
    out_path: Path,
) -> Path:
    """Per-class accuracy stacked bar (personal / contextual / open-domain).

    Counts correct + incorrect predictions per gold-intent class; renders
    a stacked-bar chart with green=correct, red=misclassified. ERROR
    rows are excluded entirely (they signal Groq/router failure, not a
    classification choice). The class label "open-domain" is matched by
    the predicted_intent verbatim — the eval harness already normalizes
    "open-domain" -> "open_domain" inside ``_aggregate``, but here we
    compare gold (which uses "open_domain" with underscore) to the
    raw predicted_intent stored on the per_query record (which is
    whichever spelling the orchestrator emitted).

    Raises ValueError if no non-ERROR records exist.
    """
    plt = _import_pyplot()
    data = _read_json(results_path)
    per_query = [r for r in data.get("per_query", [])
                 if r.get("predicted_intent") != "ERROR"]
    if not per_query:
        raise ValueError(
            f"plot_intent_per_class: no non-ERROR records in {results_path}."
        )

    # Use gold-intent canonical underscore form; the eval harness's
    # _normalize_intent lives close to _aggregate but we re-implement the
    # tiny mapping here so plots stay self-contained over plain JSON.
    def _normalize(s: str) -> str:
        return "open_domain" if s == "open-domain" else s

    classes = ["personal", "contextual", "open_domain"]
    correct: list[int] = []
    incorrect: list[int] = []
    for cls in classes:
        in_class = [r for r in per_query if r.get("gold_intent") == cls]
        n_corr = sum(1 for r in in_class
                     if _normalize(r.get("predicted_intent", "")) == cls)
        correct.append(n_corr)
        incorrect.append(len(in_class) - n_corr)

    x = list(range(len(classes)))
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.bar(x, correct, color="#38A169", label="correct")
    ax.bar(x, incorrect, bottom=correct, color="#E53E3E",
           label="misclassified")
    ax.set_xticks(x)
    ax.set_xticklabels(classes)
    ax.set_ylabel("Query count")
    n_total = sum(correct) + sum(incorrect)
    ax.set_title(f"Per-class Intent Routing Accuracy (n_total = {n_total})")
    ax.legend(loc="upper right")
    for i, (c, w) in enumerate(zip(correct, incorrect)):
        n = c + w
        acc = c / n if n else 0.0
        ax.text(i, n + 0.5, f"acc={acc:.2f} (n={n})",
                ha="center", fontsize=8)

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=PLOT_DPI)
    plt.close(fig)
    return out_path


def main() -> int:
    """CLI entry point: ``python -m eval.plots``.

    Reads the two canonical JSON outputs (phase3_results.json from
    Plan 04-02, ablations.json from Plan 04-03) and writes the four
    paper PNGs into ``outputs/``. The ``--only`` flag takes a comma list
    of {baseline, latency, ablation_p3, intent} so the operator can
    re-render a single plot during paper iteration without redoing
    the others.
    """
    parser = argparse.ArgumentParser(description="Phase 4 plot generator")
    parser.add_argument("--results", type=str,
                        default=str(OUTPUTS_DIR / "phase3_results.json"))
    parser.add_argument("--ablations", type=str,
                        default=str(OUTPUTS_DIR / "ablations.json"))
    parser.add_argument("--out-dir", type=str, default=str(OUTPUTS_DIR))
    parser.add_argument(
        "--only", type=str,
        default="baseline,latency,ablation_p3,intent",
        help="Comma subset of {baseline, latency, ablation_p3, intent}.",
    )
    args = parser.parse_args()

    results_path = Path(args.results)
    ablations_path = Path(args.ablations)
    out_dir = Path(args.out_dir)
    only = {x.strip().lower() for x in args.only.split(",")}

    produced: list[Path] = []
    if "baseline" in only:
        produced.append(plot_baseline_vs_phase3(
            results_path, out_dir / "baseline_vs_phase3.png"))
    if "latency" in only:
        produced.append(plot_latency_cdf(
            results_path, out_dir / "latency_cdf.png"))
    if "ablation_p3" in only:
        produced.append(plot_ablation_p3(
            ablations_path, out_dir / "ablation_p3.png"))
    if "intent" in only:
        produced.append(plot_intent_per_class(
            results_path, out_dir / "intent_per_class.png"))

    print("\n=== PLOTS COMPLETE ===")
    for p in produced:
        size_kb = p.stat().st_size / 1024 if p.exists() else 0
        print(f"  {p}  ({size_kb:.1f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
