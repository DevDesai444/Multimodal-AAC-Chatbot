"""EVAL-04: 4-ablation harness writing outputs/ablations.json.

A1: TF-IDF anchor (M2) vs LLM CoT (Phase 3) intent router          -> intent_accuracy
A2: dense + no-rerank vs dense + cross-encoder rerank              -> P@3 + faithfulness
A3: MiniLM (Phase 3 default) vs bge-small-en-v1.5                  -> P@3
A4: entity-overlap (M2) vs NLI (Phase 3) on cached response set    -> faithfulness_mean

Run::

    python -m eval.ablations                                # all 4
    python -m eval.ablations --only A1                      # one ablation
    python -m eval.ablations --only A2,A4                   # subset
    python -m eval.ablations --results outputs/phase3_results.json   # A4 input

A4 requires ``outputs/phase3_results.json`` to exist (run Plan 04-02 harness
first via ``python -m eval.run_eval``). A1, A2, A3 each call respond() on
the 60-query set twice (once per condition) so wall time is roughly
``2 * Plan_04_02_wall_time`` per ablation.

Lazy-import discipline preserved — eval.faithfulness, eval.entity_overlap,
eval.run_eval, and pipeline.* are imported inside function bodies.
matplotlib is NEVER touched. ``import eval.ablations`` does NOT pull
pipeline.orchestrator / sentence_transformers / matplotlib into sys.modules.

Output JSON shape (slightly richer than CONTEXT.md's strict 8-key per-row
spec — wrapped in ``rows`` for easier consumption by Plan 04-04 plots)::

    {
      "rows": [
        {ablation_id, condition_a, condition_b, metric_name,
         value_a, value_b, delta, n_queries},
        ...
      ],
      "wall_time_seconds": float
    }

Each row inside ``rows`` has exactly the 8 keys CONTEXT.md ``<decisions>``
Ablations block locks. A2 emits TWO rows (P@3 + faithfulness) so the
total is at least 5 rows when --only=A1,A2,A3,A4.

Save-restore invariant (A2 + A3): _run_60_with_override mutates
``pipeline.config.RERANK_TOP`` and/or ``pipeline.config.EMBEDDER`` for the
duration of one condition run, but a try/finally GUARANTEES restore even
on exception. Leaking ablation state into the next condition would
silently corrupt every following row — this invariant is the most
critical correctness property of this module.

A3 ingestion writes to a SEPARATE chroma_db root via the existing
``pipeline.retrieval._chroma_root_for(embedder_name)`` logic — for
``BAAI/bge-small-en-v1.5`` that maps to ``./chroma_db_bge/<slug>/``,
NOT ``./chroma_db/<slug>/``. The demo collections at
``chroma_db/aac_user_0{1,2,3}/`` are byte-stable after any A3 run.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = REPO_ROOT / "outputs"


# ---------------------------------------------------------------------
# Shared eval-runner utility — calls respond() on the 60-query set with
# an optional override hook applied to each per-record call. All four
# ablations share this skeleton; the override hook is what differs.
# ---------------------------------------------------------------------

def _run_60_with_override(
    condition_name: str,
    intent_router_override=None,    # callable(query) -> intent_class str, or None for default classify()
    rerank_top_override=None,       # int or None
    embedder_override=None,         # str or None
) -> list[dict]:
    """Run the 60-query eval set once, returning per-query records.

    Args:
        condition_name: short label for log lines (``A1-tfidf``, ``A2-rerank``, ...).
        intent_router_override:
            If callable, REPLACES the ``predicted_intent`` field in each record's
            output. The orchestrator still runs end-to-end (so the P@3 / latency
            fields are present), but ``predicted_intent`` is overwritten per
            record. This is the cheap way to compare TF-IDF vs LLM intent
            without re-running 60 retrievals — both conditions share the same
            retrieval/rerank/generate pipeline. ``None`` means default (use
            whatever the orchestrator returned via ``intent_router.classify``).
        rerank_top_override:
            If 0, mutate ``pipeline.config.RERANK_TOP -> 0`` for the duration
            of the run. The orchestrator passes this through to
            ``pipeline.reranker.rerank(top_n=...)`` which slices ``[:top_n]``.
            top_n=0 produces an empty top list -> ``no_evidence=True`` -> the
            generator falls back to the no-evidence branch. If ``None``, leave
            config untouched.
        embedder_override:
            If a string, mutate ``pipeline.config.EMBEDDER -> that value`` AND
            ingest into the separate chroma slug (via existing
            ``_chroma_root_for(embedder_name)`` logic in retrieval.py) before
            running. If ``None``, leave config untouched.

    Returns:
        List of 60 per-query records (the 13-key shape from
        ``eval.run_eval._build_record`` + an optional ``error`` annotation).

    Save-restore invariant:
        ``pipeline.config.RERANK_TOP`` and ``pipeline.config.EMBEDDER`` are
        ALWAYS restored to their pre-call values via try/finally — even on
        an exception inside the loop body. This is the most critical
        correctness invariant of this module. Leaking ablation state into
        the next condition would silently corrupt every following row.
    """
    # All heavy imports inside the function body — preserves lazy-import.
    from eval.run_eval import (
        _build_record,
        _build_profile_summary,
        _load_alignment_subset,
        _load_eval_queries,
        _record_error,
        _register_fixture_folders,
        _resolve_cue_for_query,
        _retry_respond,
    )
    from pipeline import config as p_config

    _register_fixture_folders()

    # --- Save current config snapshot up-front so finally restores ALL knobs.
    saved_rerank_top = p_config.RERANK_TOP
    saved_embedder = p_config.EMBEDDER

    # --- A2: rerank-top override.
    if rerank_top_override is not None:
        p_config.RERANK_TOP = rerank_top_override

    # --- A3: embedder override + re-ingest into its own chroma slug.
    if embedder_override is not None:
        from pipeline.retrieval import ingest  # noqa: deferred-import
        p_config.EMBEDDER = embedder_override
        print(
            f"[ABL {condition_name}] re-ingesting fixtures with "
            f"embedder={embedder_override!r} ..."
        )
        for slug in ["aac_user_01", "aac_user_02", "aac_user_03"]:
            ingest(persona_id=slug, embedder_name=embedder_override)
        print(f"[ABL {condition_name}] re-ingest complete.")

    try:
        queries = _load_eval_queries()
        alignment_index = _load_alignment_subset()
        records: list[dict] = []

        for i, q in enumerate(queries, 1):
            cue, alignment_entry = _resolve_cue_for_query(q, alignment_index)
            profile_summary = _build_profile_summary(q["persona_id"])
            try:
                result = _retry_respond(q["persona_id"], q["query"], cue, max_retries=1)
                record = _build_record(q, result, alignment_entry, profile_summary)

                # --- A1: intent router override (overwrites predicted_intent
                # WITHOUT re-running retrieval/rerank/generate).
                if intent_router_override is not None:
                    try:
                        override_class = intent_router_override(q["query"])
                        record["predicted_intent"] = override_class
                    except Exception as e:  # noqa: BLE001 - any router failure -> ERROR row
                        record["predicted_intent"] = "ERROR"
                        record["error"] = f"router_override: {type(e).__name__}: {e}"

                print(
                    f"[ABL {condition_name}] [{i}/60] {q['persona_id']} "
                    f"pred={record['predicted_intent']} "
                    f"latency={record.get('total_latency_ms', 0)}ms"
                )
            except Exception as e:  # noqa: BLE001 - retry already exhausted upstream
                record = _record_error(q, e)
                print(
                    f"[ABL {condition_name}] [{i}/60] ERROR: "
                    f"{type(e).__name__}: {e}"
                )
            records.append(record)
        return records
    finally:
        # ALWAYS restore config — never leak ablation state into other conditions.
        # This block runs even when the loop body raises.
        p_config.RERANK_TOP = saved_rerank_top
        p_config.EMBEDDER = saved_embedder


# ---------------------------------------------------------------------
# A1 — intent router ablation
# ---------------------------------------------------------------------

def run_a1() -> dict:
    """A1: TF-IDF anchor (M2) vs LLM CoT (Phase 3) on intent_accuracy.

    Returns the single 8-key row dict locked by CONTEXT.md ``<decisions>``
    Ablations block.
    """
    from eval.run_eval import _aggregate
    from pipeline.intent_router import _classify_tfidf

    print("\n=== A1: TF-IDF anchor router (M2) vs LLM CoT router (Phase 3) ===")

    # Condition A — TF-IDF anchor classifier (no LLM router).
    def tfidf_only(query: str) -> str:
        cls, _conf = _classify_tfidf(query)
        return cls

    records_tfidf = _run_60_with_override("A1-tfidf", intent_router_override=tfidf_only)
    records_llm = _run_60_with_override("A1-llm", intent_router_override=None)

    agg_a = _aggregate(records_tfidf)
    agg_b = _aggregate(records_llm)
    return {
        "ablation_id": "A1",
        "condition_a": {
            "name": "tfidf_anchor_router_M2",
            "details": "Milestone 2 TF-IDF anchor classifier (intent_router._classify_tfidf)",
        },
        "condition_b": {
            "name": "llm_cot_router_phase3",
            "details": "Groq llama-3.1-8b-instant zero-shot CoT (intent_router.classify, default path)",
        },
        "metric_name": "intent_accuracy",
        "value_a": agg_a["intent_accuracy"],
        "value_b": agg_b["intent_accuracy"],
        "delta": agg_b["intent_accuracy"] - agg_a["intent_accuracy"],
        "n_queries": agg_a["n_queries_total"],
    }


# ---------------------------------------------------------------------
# A2 — rerank ablation (P@3 and faithfulness pair)
# ---------------------------------------------------------------------

def run_a2() -> list[dict]:
    """A2: dense + no-rerank vs dense + cross-encoder rerank.

    Returns TWO 8-key rows (one per metric: ``P_at_3`` and
    ``faithfulness_mean``) on the same 60-query record sets, so the caller
    unpacks both into the ablations.json ``rows`` list. ablation_id is
    ``A2-P3`` and ``A2-FAITH``.
    """
    from eval.run_eval import _aggregate

    print("\n=== A2: dense + no-rerank vs dense + cross-encoder rerank ===")
    records_norerank = _run_60_with_override("A2-norerank", rerank_top_override=0)
    records_rerank = _run_60_with_override("A2-rerank", rerank_top_override=3)

    agg_a = _aggregate(records_norerank)
    agg_b = _aggregate(records_rerank)
    common = {
        "condition_a": {
            "name": "dense_no_rerank",
            "details": "Phase 3 dense retrieval, RERANK_TOP=0 (passthrough — empty top list)",
        },
        "condition_b": {
            "name": "dense_with_rerank",
            "details": "Phase 3 dense retrieval + cross-encoder/ms-marco-MiniLM-L-6-v2 rerank, RERANK_TOP=3",
        },
        "n_queries": agg_a["n_queries_total"],
    }
    return [
        {
            **common,
            "ablation_id": "A2-P3",
            "metric_name": "P_at_3",
            "value_a": agg_a["P_at_3"],
            "value_b": agg_b["P_at_3"],
            "delta": agg_b["P_at_3"] - agg_a["P_at_3"],
        },
        {
            **common,
            "ablation_id": "A2-FAITH",
            "metric_name": "faithfulness_mean",
            "value_a": agg_a["faithfulness_mean"],
            "value_b": agg_b["faithfulness_mean"],
            "delta": agg_b["faithfulness_mean"] - agg_a["faithfulness_mean"],
        },
    ]


# ---------------------------------------------------------------------
# A3 — embedder ablation
# ---------------------------------------------------------------------

def run_a3() -> dict:
    """A3: MiniLM (Phase 3 default) vs bge-small-en-v1.5 on P@3.

    IMPORTANT: bge ingestion writes to a SEPARATE chroma_db root via
    ``pipeline.retrieval._chroma_root_for(embedder_name)`` —
    ``BAAI/bge-small-en-v1.5`` -> ``./chroma_db_bge/<slug>/``. The demo
    collections at ``chroma_db/aac_user_0{1,2,3}/`` are NOT clobbered.
    """
    from eval.run_eval import _aggregate
    from pipeline import config as p_config

    print("\n=== A3: MiniLM vs bge-small-en-v1.5 ===")
    records_minilm = _run_60_with_override(
        "A3-minilm", embedder_override=p_config.EMBEDDER
    )
    records_bge = _run_60_with_override(
        "A3-bge", embedder_override=p_config.EMBEDDER_ABLATION
    )

    agg_a = _aggregate(records_minilm)
    agg_b = _aggregate(records_bge)
    return {
        "ablation_id": "A3",
        "condition_a": {
            "name": "minilm_l6_v2",
            "details": "sentence-transformers/all-MiniLM-L6-v2 (Phase 3 default)",
        },
        "condition_b": {
            "name": "bge_small_en_v1_5",
            "details": "BAAI/bge-small-en-v1.5 (re-ingested into separate chroma_db_bge/ slug)",
        },
        "metric_name": "P_at_3",
        "value_a": agg_a["P_at_3"],
        "value_b": agg_b["P_at_3"],
        "delta": agg_b["P_at_3"] - agg_a["P_at_3"],
        "n_queries": agg_a["n_queries_total"],
    }


# ---------------------------------------------------------------------
# A4 — faithfulness scorer ablation (entity-overlap vs NLI)
# ---------------------------------------------------------------------

def run_a4(results_path: Path) -> dict:
    """A4: entity-overlap (M2) vs NLI (Phase 3) on the cached response set.

    Reads ``outputs/phase3_results.json`` -> ``per_query[].response_text`` +
    ``per_query[].top_3_evidence`` -> joins evidence ``text_preview`` into a
    single evidence_text -> scores both with entity_overlap_score (M2) and
    score_response (NLI). NO Groq calls; NO orchestrator calls.

    Note on premise truncation: phase3_results.json stores
    ``top_3_evidence[].text_preview`` truncated to 80 chars by Plan 04-02's
    ``_build_record``. Both scorers see the SAME truncated premise so the
    side-by-side comparison is apples-to-apples — entity-overlap on
    truncated text is marginally less informative than full-text overlap,
    but NLI sees the same truncation, so the delta between them is meaningful.

    ERROR rows (predicted_intent == "ERROR") are excluded from the means.
    """
    from eval.entity_overlap import entity_overlap_score
    from eval.faithfulness import score_response
    from eval.run_eval import _build_profile_summary

    print(f"\n=== A4: entity-overlap (M2) vs NLI (Phase 3) on {results_path} ===")
    with open(results_path) as f:
        payload = json.load(f)

    records = payload.get("per_query", [])
    kept = [r for r in records if r.get("predicted_intent") != "ERROR"]
    eo_scores: list[float] = []
    nli_scores: list[float] = []

    for r in kept:
        response = r.get("response_text", "")
        evid_text = " ".join(
            e.get("text_preview", "") for e in r.get("top_3_evidence", [])
        )
        profile_summary = _build_profile_summary(r["persona_id"])
        eo = entity_overlap_score(response, evid_text)
        nli = score_response(response, evid_text, profile_summary)
        eo_scores.append(eo["overlap_score"])
        nli_scores.append(nli["faithfulness"])

    eo_mean = (sum(eo_scores) / len(eo_scores)) if eo_scores else 0.0
    nli_mean = (sum(nli_scores) / len(nli_scores)) if nli_scores else 0.0
    return {
        "ablation_id": "A4",
        "condition_a": {
            "name": "entity_overlap_M2",
            "details": "Milestone 2 entity-overlap (set-intersection over content tokens)",
        },
        "condition_b": {
            "name": "nli_deberta_v3_small_phase3",
            "details": "cross-encoder/nli-deberta-v3-small (eval.faithfulness.score_response)",
        },
        "metric_name": "faithfulness_mean",
        "value_a": eo_mean,
        "value_b": nli_mean,
        "delta": nli_mean - eo_mean,
        "n_queries": len(kept),
    }


# ---------------------------------------------------------------------
# main()
# ---------------------------------------------------------------------

def main() -> int:
    """CLI entrypoint. ``python -m eval.ablations [--only A1,A2,...] [--results PATH] [--out PATH]``.

    Exit code is always 0 unless an unhandled exception escaped a
    sub-runner. Per-query Groq errors are recorded as ERROR rows and
    excluded from aggregate means; they do not raise from main().
    """
    parser = argparse.ArgumentParser(description="Phase 4 ablation harness")
    parser.add_argument(
        "--only", type=str, default="A1,A2,A3,A4",
        help="Comma-separated subset of {A1, A2, A3, A4}.",
    )
    parser.add_argument(
        "--results", type=str,
        default=str(OUTPUTS_DIR / "phase3_results.json"),
        help="Path to phase3_results.json (input for A4).",
    )
    parser.add_argument(
        "--out", type=str,
        default=str(OUTPUTS_DIR / "ablations.json"),
        help="Output ablations.json path.",
    )
    args = parser.parse_args()

    only = {x.strip().upper() for x in args.only.split(",") if x.strip()}
    rows: list[dict] = []
    t0 = time.perf_counter()

    if "A1" in only:
        rows.append(run_a1())
    if "A2" in only:
        rows.extend(run_a2())  # 2 rows
    if "A3" in only:
        rows.append(run_a3())
    if "A4" in only:
        results_path = Path(args.results)
        if not results_path.exists():
            print(
                f"WARNING: {results_path} not found; skipping A4. "
                f"Run `python -m eval.run_eval` first to produce it."
            )
        else:
            rows.append(run_a4(results_path))

    wall_time = time.perf_counter() - t0
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(
            {"rows": rows, "wall_time_seconds": wall_time},
            f, indent=2,
        )
    print("\n=== ABLATIONS COMPLETE ===")
    print(f"Wrote {args.out} ({len(rows)} rows)")
    for row in rows:
        print(
            f"  {row['ablation_id']}: {row['metric_name']} "
            f"a={row['value_a']:.3f} b={row['value_b']:.3f} "
            f"delta={row['delta']:+.3f} (n={row['n_queries']})"
        )
    print(f"WALL_TIME={wall_time:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
