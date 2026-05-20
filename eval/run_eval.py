"""EVAL-02 + EVAL-03 (latency aggregates): Phase 4 evaluation harness.

Walks the 60 labelled queries across data/aac_user_0{1,2,3}/eval_queries.json,
calls pipeline.orchestrator.respond() sequentially with simulated cues,
scores each response with eval.faithfulness.score_response, computes
per-persona and aggregate metrics, and writes:

  - outputs/eval_run_<UTC_timestamp>.jsonl  (per-query JSONL, append on each query)
  - outputs/phase3_results.json             (final aggregates + per_query roll-up)

Crash-resume: if a JSONL log from a previous run exists for the same
``--resume`` path, queries already logged are SKIPPED. The harness builds
the full per_query block by combining the resumed JSONL plus newly-run
queries. Idempotent — running twice without --resume just creates a
second timestamped JSONL file.

Run::

    python -m eval.run_eval                     # full sweep, fresh JSONL
    python -m eval.run_eval --resume outputs/eval_run_2026-05-03T18-22-11.jsonl
    python eval/run_eval.py --dry-run           # no Groq calls; just prints query plan

Lazy-import discipline: this module imports pipeline.orchestrator (which
transitively pulls retrieval / reranker / generation), but does NOT do so
at module top — every ``from pipeline.*`` and ``from eval.faithfulness``
import lives inside a function body. ``import eval.run_eval`` does NOT
pull pipeline.orchestrator, matplotlib, or sentence_transformers into
sys.modules. Plan 04-04's plots module reads the JSON output without
re-running the harness and so MUST stay free of torch/transformers.

Intent-string normalization: gold ``eval_queries.json`` files use
``"open_domain"`` (underscore); orchestrator emits ``"open-domain"``
(hyphen). Both are normalised to the underscore form before comparison
so intent_accuracy isn't artificially deflated by the punctuation gap.
The raw orchestrator string is preserved on the per-query record for
post-hoc inspection.

Empty-bucket gold rows: contextual + open_domain queries have
``gold_bucket=null``. P@3 / bucket_hit are only meaningful for personal +
contextual rows whose evidence WAS actually retrieved (open-domain
bypasses retrieval per INT-04 — evidence==[] by design). Aggregator
restricts the P@3 / bucket_hit denominator to
gold_intent in {"personal", "contextual"} AND gold_bucket is not None.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
OUTPUTS_DIR = REPO_ROOT / "outputs"
DATA_DIR = REPO_ROOT / "data"
FIXTURE_SLUGS = ["aac_user_01", "aac_user_02", "aac_user_03"]


# --- helpers ---------------------------------------------------------------


def _utc_timestamp() -> str:
    """ISO-8601-ish UTC stamp safe for filenames (no ``:`` chars)."""
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H-%M-%S")


def _git_commit_sha() -> str:
    """Best-effort ``git rev-parse HEAD``; returns 'unknown' if git unavailable."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=2,
        )
        return result.stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def _normalize_intent(intent: Optional[str]) -> Optional[str]:
    """Map ``open-domain`` <-> ``open_domain`` to a single canonical form.

    Gold queries (data/aac_user_0X/eval_queries.json) use ``open_domain``.
    Orchestrator emits ``open-domain``. Normalise both to ``open_domain``
    so the intent_accuracy comparison isn't poisoned by the punctuation
    gap between data-layer and code-layer conventions.

    Args:
        intent: any of {"personal", "contextual", "open-domain", "open_domain",
            "ERROR", None}.

    Returns:
        Canonical ``open_domain`` for either spelling; pass-through otherwise.
    """
    if intent is None:
        return None
    return intent.replace("open-domain", "open_domain")


def _register_fixture_folders() -> None:
    """Register the 3 eval-fixture folders so respond() resolves them via
    the same registry path the Streamlit demo uses (Plan 02-07)."""
    from pipeline.data_loader import register_folder  # noqa: deferred-import
    for slug in FIXTURE_SLUGS:
        register_folder(slug, str(DATA_DIR / slug))


def _load_eval_queries() -> list[dict]:
    """Flatten all 3 ``eval_queries.json`` into one list with persona_id stamped.

    Returns 60 records (20 × 3) with shape::

        {persona_id, query, gold_intent, gold_bucket, expected_keywords}
    """
    out: list[dict] = []
    for slug in FIXTURE_SLUGS:
        with open(DATA_DIR / slug / "eval_queries.json") as f:
            queries = json.load(f)
        for q in queries:
            out.append({
                "persona_id": slug,
                "query": q["query"],
                "gold_intent": q["intent"],
                "gold_bucket": q["bucket"],
                "expected_keywords": q.get("expected_keywords", []),
            })
    return out


def _load_alignment_subset() -> dict[tuple[str, str], dict]:
    """Index the cue_alignment_subset.json by ``(persona_id, query_substring)``.

    The harness uses this index to:
      1. Look up the cue to inject for the 20 alignment queries (vs.
         "neutral" default for the other 40).
      2. Pull the ``banned_starts`` list per query for the rule-based
         multimodal_alignment check.
    """
    path = Path(__file__).parent / "cue_alignment_subset.json"
    with open(path) as f:
        data = json.load(f)
    return {(e["persona_id"], e["query_substring"].lower()): e for e in data}


def _resolve_cue_for_query(record: dict, alignment_index: dict) -> tuple[str, Optional[dict]]:
    """Look up if this query is in the 20-cue subset.

    Returns:
        (cue_label, alignment_entry) where:
        - cue_label is the cue from the subset, or ``"neutral"`` default.
        - alignment_entry is the dict from cue_alignment_subset.json, or None.

    Defaulting to ``"neutral"`` matches CONTEXT.md ``<decisions>`` Eval
    Fixtures Mode — deterministic, reproducible. The 40 non-subset queries
    pass through with no cue constraint applied.
    """
    q_lower = record["query"].lower()
    for (pid, substr), entry in alignment_index.items():
        if pid == record["persona_id"] and substr in q_lower:
            return entry["cue"], entry
    return "neutral", None


def _build_profile_summary(persona_id: str) -> str:
    """Compose the profile_summary string fed to score_response.

    Format per CONTEXT.md NLI Scorer block::

        display_name + ". " + condition + ". " + ", ".join(top_3 preferred_style)

    Args:
        persona_id: registered folder slug (one of FIXTURE_SLUGS).

    Returns:
        Single-line summary used as part of the NLI premise. May be empty
        if profile.json is missing — score_response handles empty premise
        gracefully (vacuous truth on empty response, neutral elsewhere).
    """
    from pipeline.data_loader import load_profile  # noqa: deferred-import
    prof = load_profile(persona_id)
    display = prof.get("display_name", persona_id)
    condition = prof.get("condition", "")
    styles = prof.get("preferred_style", [])[:3]
    return f"{display}. {condition}. {', '.join(styles)}".strip()


def _check_alignment(response_text: str, alignment_entry: Optional[dict]) -> Optional[bool]:
    """Rule-based multimodal alignment check.

    Returns:
        True  -- query is in the subset AND response respects the cue polarity.
        False -- query is in the subset AND response starts with a banned word.
        None  -- query is NOT in the subset (excluded from aggregate %).

    The first-word check is case-insensitive, strips trailing punctuation,
    and tolerates multi-word banned patterns by matching against the FIRST
    word of the banned pattern (e.g., "of course" -> "of"). Empty/whitespace
    responses are vacuously aligned (no banned start to violate).
    """
    if alignment_entry is None:
        return None
    if not response_text or not response_text.strip():
        return True  # empty response is vacuously aligned (no banned start)
    first_word = response_text.strip().lower().split(maxsplit=1)[0].rstrip(".,!?;:'\"")
    for banned in alignment_entry["banned_starts"]:
        banned_first = banned.split(maxsplit=1)[0]  # "of course" -> "of"
        if first_word == banned_first:
            return False
    return True


def _evidence_text(result: dict) -> str:
    """Concat top-3 evidence text for the NLI premise."""
    return " ".join(e.get("text", "") for e in (result.get("evidence") or [])[:3]).strip()


def _retry_respond(persona_id: str, query: str, cue: str, max_retries: int = 1):
    """Call respond() with retry-once-then-error-out semantics.

    Raises the second exception. Caller catches and records ERROR.
    Per CONTEXT.md ``<specifics>``: tolerate Groq transient errors with
    retry-once-then-skip-and-log. A skipped query counts as
    ``predicted_intent="ERROR"`` in aggregates.
    """
    from pipeline.orchestrator import respond  # noqa: deferred-import
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            return respond(
                persona_id=persona_id,
                partner_utterance=query,
                cue_event=cue,
                conversation_history=None,
                session_preferred=None,
                user_spoken_intent=None,
            )
        except Exception as e:
            last_exc = e
            if attempt < max_retries:
                time.sleep(1.0)  # transient backoff
                continue
            raise
    raise last_exc  # pragma: no cover - unreachable


def _record_error(record: dict, exc: Exception) -> dict:
    """Build a per-query record for an errored query.

    Schema preserves the 13 canonical keys + an ``error`` annotation so
    the resume path treats the row as already-attempted (won't re-call
    Groq) but the aggregator still excludes it from accuracy / P@3 means.
    """
    return {
        "persona_id": record["persona_id"],
        "query": record["query"],
        "gold_intent": record["gold_intent"],
        "gold_bucket": record["gold_bucket"],
        "predicted_intent": "ERROR",
        "predicted_top_bucket": None,
        "top_3_evidence": [],
        "response_text": "",
        "per_stage_latency_ms": {"router": 0, "retrieve": 0, "rerank": 0, "generate": 0, "total": 0},
        "total_latency_ms": 0,
        "faithfulness": None,
        "hallucination_rate": None,
        "multimodal_alignment": None,
        "fallback_triggered": False,
        "error": f"{type(exc).__name__}: {exc}",
    }


def _build_record(record: dict, result, alignment_entry: Optional[dict],
                  profile_summary: str) -> dict:
    """Build the 13-key per-query record from a successful respond() call.

    Shape (per CONTEXT.md ``<decisions>`` Eval Harness "Per-query record")::

        persona_id, query, gold_intent, gold_bucket,
        predicted_intent, predicted_top_bucket, top_3_evidence,
        response_text, per_stage_latency_ms, total_latency_ms,
        faithfulness, hallucination_rate, multimodal_alignment,
        fallback_triggered

    ``top_3_evidence`` is truncated to ``text_preview`` (first 80 chars)
    so the JSONL stays human-skimmable; the full evidence text is fed to
    score_response BEFORE truncation, so faithfulness scores aren't biased.
    """
    from eval.faithfulness import score_response  # noqa: deferred-import
    evidence = result.get("evidence") or []
    top_bucket = evidence[0]["bucket"] if evidence else None
    response_text = (result["candidates"][0] if result.get("candidates") else "")
    evid_text = _evidence_text(result)
    scores = score_response(response_text, evid_text, profile_summary)
    return {
        "persona_id": record["persona_id"],
        "query": record["query"],
        "gold_intent": record["gold_intent"],
        "gold_bucket": record["gold_bucket"],
        "predicted_intent": result["intent_class"],
        "predicted_top_bucket": top_bucket,
        "top_3_evidence": [
            {"bucket": e["bucket"], "score": e["score"], "text_preview": e["text"][:80]}
            for e in evidence[:3]
        ],
        "response_text": response_text,
        "per_stage_latency_ms": dict(result["latency_ms"]),
        "total_latency_ms": int(result["latency_ms"]["total"]),
        "faithfulness": scores["faithfulness"],
        "hallucination_rate": scores["hallucination_rate"],
        "multimodal_alignment": _check_alignment(response_text, alignment_entry),
        "fallback_triggered": bool(result.get("fallback", False)),
    }


def _aggregate(records: list[dict]) -> dict:
    """Compute the aggregate / per_persona block per CONTEXT.md shape lock.

    - ``intent_accuracy``: kept-records (non-ERROR), normalized intent compare.
    - ``P_at_3``: only over personal/contextual rows with non-null gold_bucket.
    - ``bucket_hit_rate``: same denominator as P@3 (top-1 bucket match).
    - ``faithfulness_mean`` / ``hallucination_rate_mean``: kept-records mean.
    - ``multimodal_alignment_pct``: only over alignment-subset rows.
    - ``mean_latency_ms`` / ``p95_latency_ms``: kept-records.
    - ``skip_count``: number of ERROR rows excluded from the means above.
    - ``n_queries_total``: total rows handed in (kept + ERROR).
    """
    kept = [r for r in records if r["predicted_intent"] != "ERROR"]
    n_total = len(records)
    n_kept = len(kept)
    skip_count = n_total - n_kept
    if n_kept == 0:
        return {
            "intent_accuracy": 0.0, "P_at_3": 0.0, "bucket_hit_rate": 0.0,
            "faithfulness_mean": 0.0, "hallucination_rate_mean": 0.0,
            "multimodal_alignment_pct": 0.0,
            "mean_latency_ms": 0.0, "p95_latency_ms": 0.0,
            "skip_count": skip_count, "n_queries_total": n_total,
        }
    intent_acc = sum(
        _normalize_intent(r["predicted_intent"]) == _normalize_intent(r["gold_intent"])
        for r in kept
    ) / n_kept
    # P@3 + bucket-hit only meaningful for rows where retrieval ran AND
    # gold_bucket is non-null. Open-domain rows have evidence==[] by design
    # (INT-04 bypass) and gold_bucket is null on contextual/open_domain too.
    evi = [
        r for r in kept
        if _normalize_intent(r["gold_intent"]) in ("personal", "contextual")
        and r["gold_bucket"] is not None
    ]
    if evi:
        p_at_3 = sum(
            any(e["bucket"] == r["gold_bucket"] for e in r["top_3_evidence"])
            for r in evi
        ) / len(evi)
        bucket_hit = sum(
            bool(r["top_3_evidence"]) and r["top_3_evidence"][0]["bucket"] == r["gold_bucket"]
            for r in evi
        ) / len(evi)
    else:
        p_at_3 = 0.0
        bucket_hit = 0.0
    faith_vals = [r["faithfulness"] for r in kept if r["faithfulness"] is not None]
    hall_vals = [r["hallucination_rate"] for r in kept if r["hallucination_rate"] is not None]
    align_vals = [r["multimodal_alignment"] for r in kept if r["multimodal_alignment"] is not None]
    latencies = [r["total_latency_ms"] for r in kept]
    latencies_sorted = sorted(latencies)
    p95_idx = max(0, int(0.95 * len(latencies_sorted)) - 1) if latencies_sorted else 0
    return {
        "intent_accuracy": intent_acc,
        "P_at_3": p_at_3,
        "bucket_hit_rate": bucket_hit,
        "faithfulness_mean": (sum(faith_vals) / len(faith_vals)) if faith_vals else 0.0,
        "hallucination_rate_mean": (sum(hall_vals) / len(hall_vals)) if hall_vals else 0.0,
        "multimodal_alignment_pct": (sum(1 for a in align_vals if a) / len(align_vals)) if align_vals else 0.0,
        "mean_latency_ms": (sum(latencies) / len(latencies)) if latencies else 0.0,
        "p95_latency_ms": float(latencies_sorted[p95_idx]) if latencies_sorted else 0.0,
        "skip_count": skip_count,
        "n_queries_total": n_total,
    }


def _config_snapshot() -> dict:
    """Snapshot Phase 4-relevant config knobs for reproducibility.

    Used as the ``config_snapshot`` block in phase3_results.json so the
    Phase 5 paper can cite exact embedder / RERANK_TOP / LATENCY_BUDGET_MS
    / BON_FEEDBACK_ALPHA / GAZE_PRIOR_BUMP / FALLBACK_LLM_MODEL /
    EVAL_NLI_MODEL values used at run time.
    """
    from pipeline import config as p_config  # noqa: deferred-import
    from eval.faithfulness import EVAL_NLI_MODEL  # noqa: deferred-import
    gaze_bump: Any = None
    try:
        from perception import config as perc_config  # noqa: deferred-import
        gaze_bump = getattr(perc_config, "GAZE_PRIOR_BUMP", None)
    except Exception:
        pass
    return {
        "EMBEDDER": p_config.EMBEDDER,
        "RERANK_TOP": p_config.RERANK_TOP,
        "LATENCY_BUDGET_MS": p_config.LATENCY_BUDGET_MS,
        "BON_FEEDBACK_ALPHA": p_config.BON_FEEDBACK_ALPHA,
        "GAZE_PRIOR_BUMP": gaze_bump,
        "FALLBACK_LLM_MODEL": p_config.FALLBACK_LLM_MODEL,
        "EVAL_NLI_MODEL": EVAL_NLI_MODEL,
    }


def _resume_records(resume_path: Optional[Path]) -> list[dict]:
    """Read a previous JSONL log; return list of records already logged.

    Tolerates corrupt trailing lines from a mid-write crash (silently
    skipped via JSONDecodeError pass-through). Empty / nonexistent paths
    return ``[]`` so the caller can use the same code path for both
    fresh runs and resumes.
    """
    if not resume_path or not resume_path.exists():
        return []
    out: list[dict] = []
    with open(resume_path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue  # skip corrupt trailing line from a mid-write crash
    return out


def _record_key(r: dict) -> tuple[str, str]:
    """Stable identity key: ``(persona_id, query)``.

    Used for the resume-skip set. Two runs over the same fixtures emit
    identical keys, so resuming a half-finished run is exact.
    """
    return (r["persona_id"], r["query"])


# --- main loop -------------------------------------------------------------


def run_eval(jsonl_path: Path, resume_records: list[dict], dry_run: bool = False) -> tuple[list[dict], float]:
    """Iterate eval queries; write per-query records to jsonl_path.

    Args:
        jsonl_path: target append-only JSONL log (crash-resume invariant).
        resume_records: records loaded from a previous JSONL via
            ``_resume_records()``; their ``(persona_id, query)`` keys are
            skipped.
        dry_run: when True, print the query plan but do not call respond().

    Returns:
        ``(all_records, wall_time_s)`` — combined resumed + newly-run
        records in the order encountered, plus elapsed wall time.
    """
    all_queries = _load_eval_queries()
    alignment_index = _load_alignment_subset()
    already_logged = {_record_key(r): r for r in resume_records}
    all_records: list[dict] = list(resume_records)

    t_start = time.perf_counter()

    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    with open(jsonl_path, "a") as fout:  # append so resume works
        for i, q in enumerate(all_queries, 1):
            key = _record_key(q)
            if key in already_logged:
                print(f"[{i}/{len(all_queries)}] SKIP (already logged): "
                      f"{q['persona_id']} {q['query'][:50]!r}")
                continue
            cue, alignment_entry = _resolve_cue_for_query(q, alignment_index)
            if dry_run:
                print(f"[{i}/{len(all_queries)}] DRY-RUN: {q['persona_id']} cue={cue} "
                      f"q={q['query'][:50]!r}")
                continue
            profile_summary = _build_profile_summary(q["persona_id"])
            try:
                result = _retry_respond(q["persona_id"], q["query"], cue, max_retries=1)
                record = _build_record(q, result, alignment_entry, profile_summary)
                faith_str = (
                    f"{record['faithfulness']:.2f}" if record['faithfulness'] is not None else "n/a"
                )
                print(f"[{i}/{len(all_queries)}] {q['persona_id']} "
                      f"intent={record['predicted_intent']} "
                      f"latency={record['total_latency_ms']}ms "
                      f"faith={faith_str}")
            except Exception as e:
                record = _record_error(q, e)
                print(f"[{i}/{len(all_queries)}] ERROR {q['persona_id']}: "
                      f"{type(e).__name__}: {e}")
            fout.write(json.dumps(record) + "\n")
            fout.flush()  # crash-resume — flush after every record
            all_records.append(record)

    wall_time = time.perf_counter() - t_start
    return all_records, wall_time


def main() -> int:
    """CLI entrypoint. ``python -m eval.run_eval [--resume PATH] [--dry-run] [--out PATH]``.

    Exit code is always 0 unless an unhandled exception escaped run_eval()
    itself (a per-query Groq error is recorded as ERROR, not raised).
    """
    parser = argparse.ArgumentParser(description="Phase 4 eval harness")
    parser.add_argument("--resume", type=str, default=None,
                        help="Path to a previous outputs/eval_run_<ts>.jsonl to resume from.")
    parser.add_argument("--dry-run", action="store_true",
                        help="Print query plan without calling Groq.")
    parser.add_argument("--out", type=str, default=str(OUTPUTS_DIR / "phase3_results.json"),
                        help="Final aggregates JSON path.")
    args = parser.parse_args()

    _register_fixture_folders()

    resume_path = Path(args.resume) if args.resume else None
    resume_records = _resume_records(resume_path)
    if resume_path:
        print(f"Resuming from {resume_path} ({len(resume_records)} records loaded).")
        jsonl_path = resume_path
    else:
        OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
        jsonl_path = OUTPUTS_DIR / f"eval_run_{_utc_timestamp()}.jsonl"
        print(f"Writing per-query log to {jsonl_path}")

    records, wall_time = run_eval(jsonl_path, resume_records, dry_run=args.dry_run)

    if args.dry_run:
        print(f"DRY-RUN complete. Wall time: {wall_time:.1f}s")
        print(f"WALL_TIME={wall_time:.1f} s")
        return 0

    # Aggregate + per-persona
    aggregate = _aggregate(records)
    per_persona = {
        slug: _aggregate([r for r in records if r["persona_id"] == slug])
        for slug in FIXTURE_SLUGS
    }
    out_payload = {
        "aggregate": aggregate,
        "per_persona": per_persona,
        "per_query": records,
        "config_snapshot": _config_snapshot(),
        "commit_sha": _git_commit_sha(),
        "wall_time_seconds": wall_time,
    }

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w") as fout:
        json.dump(out_payload, fout, indent=2)

    print("\n=== EVAL COMPLETE ===")
    print(f"Wrote {args.out}")
    print(f"Aggregate: intent_acc={aggregate['intent_accuracy']:.3f} "
          f"P@3={aggregate['P_at_3']:.3f} "
          f"bucket_hit={aggregate['bucket_hit_rate']:.3f} "
          f"faith={aggregate['faithfulness_mean']:.3f} "
          f"hall={aggregate['hallucination_rate_mean']:.3f} "
          f"align={aggregate['multimodal_alignment_pct']:.3f} "
          f"latency_p95={aggregate['p95_latency_ms']:.0f}ms "
          f"skip={aggregate['skip_count']}/{aggregate['n_queries_total']}")
    print(f"WALL_TIME={wall_time:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
