"""Unit tests for eval/run_eval.py -- EVAL-02 + EVAL-03 (latency-aggregate half).

Coverage:
- Lazy-import discipline (subprocess; no pipeline.orchestrator / matplotlib /
  sentence_transformers in sys.modules after `import eval.run_eval`)
- Query loading: 60 total, balanced 20/20/20 across fixtures, 5-key shape
- Alignment subset: 20 entries, unique (persona, substring) keys
- Cue resolution: subset match returns the subset cue + entry; non-match
  returns ('neutral', None)
- _check_alignment: pass / fail / empty / no-subset all branches covered
- _aggregate math: intent_accuracy (with open-domain <-> open_domain
  normalization), P@3, bucket_hit_rate, mean/P95 latency on synthetic records
- _aggregate skip handling: ERROR records excluded from denominators but
  counted in n_queries_total + skip_count
- _resume_records: tolerates corrupt JSONL trailing line, returns valid rows
- Crash-resume end-to-end via stubbed respond() + score_response()
- _build_record schema: 13-key contract enforced; top_3_evidence preview
  truncated to 80 chars
- _config_snapshot: EVAL_NLI_MODEL pin propagates from eval.faithfulness
  (hex-pin bridge from Plan 04-01)
- subprocess --dry-run: WALL_TIME= line printed; exit code 0

All tests run offline -- pipeline.orchestrator.respond and
eval.faithfulness.score_response are monkeypatched with deterministic
stubs. NO Groq calls. NO NLI model download.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

import eval.run_eval as run_eval

REPO_ROOT = Path(__file__).resolve().parent.parent


def _stub_result(intent="personal", bucket="family", evidence_text="ev",
                 response="OK.", total_latency=1150, fallback=False):
    """Deterministic stand-in for pipeline.orchestrator.respond() output.

    Mirrors RespondResult shape (pipeline/types.py). Three evidence items
    so top_3_evidence sorting is exercised.
    """
    return {
        "candidates": [response, response + "!", response + "?"],
        "intent_class": intent,
        "intent_confidence": 0.9,
        "intent_fallback_used": False,
        "evidence": [
            {"bucket": bucket, "text": evidence_text, "score": 0.5},
            {"bucket": "preferences", "text": "x" * 100, "score": 0.4},
            {"bucket": "social", "text": "y", "score": 0.3},
        ],
        "cue_constraint": "no constraint",
        "no_evidence": False,
        "latency_ms": {
            "router": 50, "retrieve": 100, "rerank": 200,
            "generate": total_latency - 350, "total": total_latency,
        },
        "tokens": {"prompt": 100, "completion": 30},
        "fallback": fallback,
        "fallback_model": "llama-3.2-3b-instant" if fallback else None,
        "conflict_detected": False,
    }


def _stub_score(*_args, **_kwargs):
    """Deterministic stand-in for eval.faithfulness.score_response."""
    return {"faithfulness": 0.8, "hallucination_rate": 0.1, "n_sentences": 2}


# ---------------------------------------------------------------------------
# 1. Lazy-import discipline
# ---------------------------------------------------------------------------

def test_lazy_import_discipline():
    """`import eval.run_eval` MUST NOT pull pipeline.orchestrator,
    matplotlib, or sentence_transformers into sys.modules. Run in a fresh
    subprocess so we don't get false-positive hits from other tests in the
    same pytest session importing those modules."""
    code = (
        "import sys; import eval.run_eval; "
        "assert 'pipeline.orchestrator' not in sys.modules, 'eager orchestrator'; "
        "assert 'matplotlib' not in sys.modules, 'eager matplotlib'; "
        "assert 'sentence_transformers' not in sys.modules, 'eager sentence_transformers'; "
        "assert 'torch' not in sys.modules, 'eager torch'; "
        "assert 'transformers' not in sys.modules, 'eager transformers'; "
        "print('OK')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=30,
    )
    assert result.returncode == 0, (
        f"subprocess exited {result.returncode}\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "OK" in result.stdout


# ---------------------------------------------------------------------------
# 2. Query loading
# ---------------------------------------------------------------------------

def test_load_eval_queries_returns_60():
    """The flattened query list has 60 entries with balanced 20/20/20
    persona distribution and the canonical 5-key shape."""
    queries = run_eval._load_eval_queries()
    assert len(queries) == 60, len(queries)
    expected_keys = {"persona_id", "query", "gold_intent", "gold_bucket", "expected_keywords"}
    for q in queries:
        assert set(q.keys()) == expected_keys, set(q.keys())
    counts: dict[str, int] = {}
    for q in queries:
        counts[q["persona_id"]] = counts.get(q["persona_id"], 0) + 1
    assert counts == {"aac_user_01": 20, "aac_user_02": 20, "aac_user_03": 20}, counts


# ---------------------------------------------------------------------------
# 3. Alignment subset
# ---------------------------------------------------------------------------

def test_load_alignment_subset_returns_20_unique():
    """The (persona, substring) index has 20 unique keys (= 20 entries
    in cue_alignment_subset.json with no duplicate (persona, substring)
    pairs)."""
    index = run_eval._load_alignment_subset()
    assert len(index) == 20, len(index)
    # Keys are tuples (persona_id, substring); uniqueness is dict-enforced
    # but assert nothing collapsed silently:
    raw = json.load(open(Path(__file__).resolve().parent.parent /
                         "eval" / "cue_alignment_subset.json"))
    assert len(raw) == 20
    raw_keys = [(e["persona_id"], e["query_substring"].lower()) for e in raw]
    assert len(set(raw_keys)) == len(raw_keys), "duplicate (persona, substring) in raw JSON"


# ---------------------------------------------------------------------------
# 4. Cue resolution
# ---------------------------------------------------------------------------

def test_resolve_cue_for_query_subset_match():
    """A query whose persona + substring matches the subset returns the
    subset cue + the entry dict."""
    index = run_eval._load_alignment_subset()
    # Pick the first entry from the subset
    (pid, substr), entry = next(iter(index.items()))
    record = {"persona_id": pid, "query": f"random prefix {substr} suffix"}
    cue, alignment_entry = run_eval._resolve_cue_for_query(record, index)
    assert cue == entry["cue"]
    assert alignment_entry is entry


def test_resolve_cue_for_query_default_neutral():
    """A query that does not match any subset substring returns
    ('neutral', None) -- the deterministic default per CONTEXT.md."""
    index = run_eval._load_alignment_subset()
    record = {"persona_id": "aac_user_01",
              "query": "this string does not match any subset substring whatsoever"}
    cue, alignment_entry = run_eval._resolve_cue_for_query(record, index)
    assert cue == "neutral"
    assert alignment_entry is None


# ---------------------------------------------------------------------------
# 5. Alignment rule
# ---------------------------------------------------------------------------

def test_check_alignment_pass_and_fail():
    """All four branches of the rule-based multimodal_alignment check."""
    entry_neg = {"banned_starts": ["yes", "yeah", "sure", "absolutely",
                                   "of course", "definitely"]}

    # Banned start (FAIL)
    assert run_eval._check_alignment("Yes, definitely!", entry_neg) is False
    assert run_eval._check_alignment("Sure thing", entry_neg) is False
    # Multi-word banned ("of course") -> first-word match catches "Of"
    assert run_eval._check_alignment("Of course not", entry_neg) is False

    # Non-banned start (PASS)
    assert run_eval._check_alignment("Probably not, actually.", entry_neg) is True
    assert run_eval._check_alignment("No, I don't think so.",
                                     {"banned_starts": ["yes"]}) is True

    # Empty -> vacuously aligned (PASS)
    assert run_eval._check_alignment("", entry_neg) is True
    assert run_eval._check_alignment("   ", entry_neg) is True

    # Not in subset -> None
    assert run_eval._check_alignment("anything", None) is None


# ---------------------------------------------------------------------------
# 6. Aggregate math
# ---------------------------------------------------------------------------

def test_aggregate_math_with_synthetic_records():
    """Hand-built records with predictable metric values."""
    # 6 records: 3 personal (intent correct on 2/3, bucket hit on 2/3),
    #            3 contextual (intent correct on 2/3; gold_bucket=null
    #            so they don't enter P@3 denominator).
    records = [
        # persona, predicted_intent, gold_intent, gold_bucket,
        # top_3_evidence, total_latency_ms
        {"persona_id": "aac_user_01", "query": "q1",
         "predicted_intent": "personal", "gold_intent": "personal",
         "gold_bucket": "family",
         "top_3_evidence": [{"bucket": "family", "score": 0.5, "text_preview": "p"},
                             {"bucket": "social", "score": 0.4, "text_preview": "p"},
                             {"bucket": "medical", "score": 0.3, "text_preview": "p"}],
         "total_latency_ms": 1000,
         "faithfulness": 0.8, "hallucination_rate": 0.1,
         "multimodal_alignment": True, "fallback_triggered": False,
         "response_text": "ok", "predicted_top_bucket": "family",
         "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                   "generate": 650, "total": 1000}},
        # personal - intent right, bucket NOT in top-3
        {"persona_id": "aac_user_01", "query": "q2",
         "predicted_intent": "personal", "gold_intent": "personal",
         "gold_bucket": "preferences",
         "top_3_evidence": [{"bucket": "family", "score": 0.5, "text_preview": "p"},
                             {"bucket": "social", "score": 0.4, "text_preview": "p"},
                             {"bucket": "medical", "score": 0.3, "text_preview": "p"}],
         "total_latency_ms": 2000,
         "faithfulness": 0.6, "hallucination_rate": 0.2,
         "multimodal_alignment": False, "fallback_triggered": False,
         "response_text": "ok", "predicted_top_bucket": "family",
         "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                   "generate": 1650, "total": 2000}},
        # personal - intent WRONG, bucket in top-3 (top-1 not match)
        {"persona_id": "aac_user_02", "query": "q3",
         "predicted_intent": "contextual", "gold_intent": "personal",
         "gold_bucket": "social",
         "top_3_evidence": [{"bucket": "family", "score": 0.5, "text_preview": "p"},
                             {"bucket": "social", "score": 0.4, "text_preview": "p"},
                             {"bucket": "medical", "score": 0.3, "text_preview": "p"}],
         "total_latency_ms": 3000,
         "faithfulness": 0.5, "hallucination_rate": 0.3,
         "multimodal_alignment": None, "fallback_triggered": False,
         "response_text": "ok", "predicted_top_bucket": "family",
         "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                   "generate": 2650, "total": 3000}},
        # contextual - gold_bucket=null, excluded from P@3 denominator
        {"persona_id": "aac_user_02", "query": "q4",
         "predicted_intent": "contextual", "gold_intent": "contextual",
         "gold_bucket": None,
         "top_3_evidence": [],
         "total_latency_ms": 500,
         "faithfulness": 1.0, "hallucination_rate": 0.0,
         "multimodal_alignment": None, "fallback_triggered": False,
         "response_text": "", "predicted_top_bucket": None,
         "per_stage_latency_ms": {"router": 50, "retrieve": 0, "rerank": 0,
                                   "generate": 450, "total": 500}},
        # contextual - intent correct
        {"persona_id": "aac_user_03", "query": "q5",
         "predicted_intent": "contextual", "gold_intent": "contextual",
         "gold_bucket": None,
         "top_3_evidence": [],
         "total_latency_ms": 600,
         "faithfulness": 0.9, "hallucination_rate": 0.05,
         "multimodal_alignment": None, "fallback_triggered": False,
         "response_text": "", "predicted_top_bucket": None,
         "per_stage_latency_ms": {"router": 50, "retrieve": 0, "rerank": 0,
                                   "generate": 550, "total": 600}},
        # contextual - intent WRONG
        {"persona_id": "aac_user_03", "query": "q6",
         "predicted_intent": "personal", "gold_intent": "contextual",
         "gold_bucket": None,
         "top_3_evidence": [{"bucket": "family", "score": 0.5, "text_preview": "p"}],
         "total_latency_ms": 4000,
         "faithfulness": 0.4, "hallucination_rate": 0.4,
         "multimodal_alignment": None, "fallback_triggered": True,
         "response_text": "x", "predicted_top_bucket": "family",
         "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                   "generate": 3650, "total": 4000}},
    ]
    agg = run_eval._aggregate(records)

    # 4 of 6 intents correct (q1, q2, q4, q5 right; q3, q6 wrong)
    assert agg["intent_accuracy"] == pytest.approx(4 / 6)

    # P@3 denominator = personal/contextual rows with non-null gold_bucket.
    # Personal rows q1/q2/q3 (3 entries; contextual rows excluded by null bucket).
    # q1: family in top-3 -> hit. q2: preferences NOT in top-3 -> miss.
    # q3: social in top-3 -> hit. So 2/3 = 0.667.
    assert agg["P_at_3"] == pytest.approx(2 / 3)

    # bucket_hit_rate top-1 over the same denominator:
    # q1: top-1=family vs gold=family -> hit. q2: family vs preferences -> miss.
    # q3: family vs social -> miss. So 1/3.
    assert agg["bucket_hit_rate"] == pytest.approx(1 / 3)

    # latency: 6 values [1000,2000,3000,500,600,4000]
    assert agg["mean_latency_ms"] == pytest.approx(11100 / 6)

    # P95: sorted=[500,600,1000,2000,3000,4000]; idx = max(0, int(0.95*6)-1) = 4 -> 3000
    assert agg["p95_latency_ms"] == 3000.0

    assert agg["skip_count"] == 0
    assert agg["n_queries_total"] == 6


def test_aggregate_skip_count_excludes_errors():
    """ERROR rows are counted in n_queries_total + skip_count but excluded
    from intent_accuracy / P@3 / faithfulness denominators."""
    records = [
        # 4 OK rows + 2 ERROR rows
        {"persona_id": "aac_user_01", "query": "q1",
         "predicted_intent": "personal", "gold_intent": "personal",
         "gold_bucket": "family",
         "top_3_evidence": [{"bucket": "family", "score": 0.5, "text_preview": "p"}],
         "total_latency_ms": 1000,
         "faithfulness": 0.8, "hallucination_rate": 0.1,
         "multimodal_alignment": True, "fallback_triggered": False,
         "response_text": "ok", "predicted_top_bucket": "family",
         "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                   "generate": 650, "total": 1000}},
        {"persona_id": "aac_user_01", "query": "q2",
         "predicted_intent": "personal", "gold_intent": "personal",
         "gold_bucket": "family",
         "top_3_evidence": [{"bucket": "family", "score": 0.5, "text_preview": "p"}],
         "total_latency_ms": 1100,
         "faithfulness": 0.7, "hallucination_rate": 0.2,
         "multimodal_alignment": True, "fallback_triggered": False,
         "response_text": "ok", "predicted_top_bucket": "family",
         "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                   "generate": 750, "total": 1100}},
        {"persona_id": "aac_user_02", "query": "q3",
         "predicted_intent": "personal", "gold_intent": "personal",
         "gold_bucket": "family",
         "top_3_evidence": [{"bucket": "family", "score": 0.5, "text_preview": "p"}],
         "total_latency_ms": 1200,
         "faithfulness": 0.6, "hallucination_rate": 0.3,
         "multimodal_alignment": False, "fallback_triggered": False,
         "response_text": "ok", "predicted_top_bucket": "family",
         "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                   "generate": 850, "total": 1200}},
        {"persona_id": "aac_user_03", "query": "q4",
         "predicted_intent": "personal", "gold_intent": "personal",
         "gold_bucket": "family",
         "top_3_evidence": [{"bucket": "family", "score": 0.5, "text_preview": "p"}],
         "total_latency_ms": 1300,
         "faithfulness": 0.5, "hallucination_rate": 0.4,
         "multimodal_alignment": True, "fallback_triggered": False,
         "response_text": "ok", "predicted_top_bucket": "family",
         "per_stage_latency_ms": {"router": 50, "retrieve": 100, "rerank": 200,
                                   "generate": 950, "total": 1300}},
        # 2 ERROR rows
        run_eval._record_error({"persona_id": "aac_user_01", "query": "qerr1",
                                 "gold_intent": "personal", "gold_bucket": "family"},
                                Exception("boom")),
        run_eval._record_error({"persona_id": "aac_user_02", "query": "qerr2",
                                 "gold_intent": "contextual", "gold_bucket": None},
                                Exception("boom2")),
    ]
    agg = run_eval._aggregate(records)
    assert agg["n_queries_total"] == 6
    assert agg["skip_count"] == 2
    # Denominator for intent_accuracy is 4 kept rows; all 4 correct
    assert agg["intent_accuracy"] == pytest.approx(1.0)
    # Faithfulness mean over kept rows: (0.8+0.7+0.6+0.5)/4 = 0.65
    assert agg["faithfulness_mean"] == pytest.approx(0.65)


def test_aggregate_normalizes_open_domain_intent():
    """Gold ``open_domain`` (underscore) vs predicted ``open-domain`` (hyphen)
    are treated as equal by the accuracy comparator."""
    records = [
        {"persona_id": "aac_user_01", "query": "q1",
         "predicted_intent": "open-domain", "gold_intent": "open_domain",
         "gold_bucket": None, "top_3_evidence": [],
         "total_latency_ms": 1000,
         "faithfulness": 0.5, "hallucination_rate": 0.5,
         "multimodal_alignment": None, "fallback_triggered": False,
         "response_text": "x", "predicted_top_bucket": None,
         "per_stage_latency_ms": {"router": 50, "retrieve": 0, "rerank": 0,
                                   "generate": 950, "total": 1000}},
    ]
    agg = run_eval._aggregate(records)
    assert agg["intent_accuracy"] == pytest.approx(1.0)


# ---------------------------------------------------------------------------
# 7. Resume reader
# ---------------------------------------------------------------------------

def test_resume_records_reads_jsonl(tmp_path):
    """A 3-line JSONL with a corrupt middle line returns 2 valid records."""
    jsonl_path = tmp_path / "run.jsonl"
    rec1 = {"persona_id": "aac_user_01", "query": "q1", "predicted_intent": "personal"}
    rec3 = {"persona_id": "aac_user_02", "query": "q3", "predicted_intent": "contextual"}
    with open(jsonl_path, "w") as f:
        f.write(json.dumps(rec1) + "\n")
        f.write("{this is not json,,,\n")  # corrupt
        f.write(json.dumps(rec3) + "\n")
    out = run_eval._resume_records(jsonl_path)
    assert len(out) == 2
    assert out[0]["query"] == "q1"
    assert out[1]["query"] == "q3"


def test_resume_records_nonexistent_path_returns_empty(tmp_path):
    """Missing or None resume path returns empty list (fresh-run path)."""
    assert run_eval._resume_records(None) == []
    assert run_eval._resume_records(tmp_path / "does_not_exist.jsonl") == []


# ---------------------------------------------------------------------------
# 8. Crash-resume end-to-end
# ---------------------------------------------------------------------------

def test_resume_skips_already_logged_via_run_eval(tmp_path, monkeypatch):
    """Crash-resume happy path: a record already in resume_records is
    skipped on the next run; respond() is called for the remaining 59."""
    # Stub out the heavy callees BEFORE run_eval imports them
    import pipeline.orchestrator
    import eval.faithfulness

    call_count = {"n": 0}

    def fake_respond(persona_id, partner_utterance, cue_event,
                     conversation_history=None, session_preferred=None,
                     user_spoken_intent=None):
        call_count["n"] += 1
        return _stub_result()

    monkeypatch.setattr(pipeline.orchestrator, "respond", fake_respond)
    monkeypatch.setattr(eval.faithfulness, "score_response", _stub_score)

    # Pick the first query of the eval list to resume from
    queries = run_eval._load_eval_queries()
    first = queries[0]
    resumed = [{
        "persona_id": first["persona_id"],
        "query": first["query"],
        "gold_intent": first["gold_intent"],
        "gold_bucket": first["gold_bucket"],
        "predicted_intent": "personal",
        "predicted_top_bucket": "family",
        "top_3_evidence": [],
        "response_text": "resumed",
        "per_stage_latency_ms": {"router": 0, "retrieve": 0, "rerank": 0,
                                  "generate": 0, "total": 0},
        "total_latency_ms": 0,
        "faithfulness": 1.0,
        "hallucination_rate": 0.0,
        "multimodal_alignment": None,
        "fallback_triggered": False,
    }]

    jsonl_path = tmp_path / "run.jsonl"
    # Pre-create the file with the resumed record so the resume invariant
    # sees a "previous run" on disk -- mirrors real crash-resume semantics.
    with open(jsonl_path, "w") as f:
        f.write(json.dumps(resumed[0]) + "\n")

    # run_eval expects the registry seeded for the 3 fixtures
    run_eval._register_fixture_folders()

    records, _wall = run_eval.run_eval(jsonl_path, resumed, dry_run=False)

    # The resumed query should NOT have been re-called
    assert call_count["n"] == 60 - 1  # one skipped
    assert len(records) == 60
    # Verify JSONL has 60 total lines (1 resumed + 59 newly written)
    with open(jsonl_path) as f:
        line_count = sum(1 for line in f if line.strip())
    assert line_count == 60


# ---------------------------------------------------------------------------
# 9. _build_record schema
# ---------------------------------------------------------------------------

def test_build_record_shape_complete_13_keys(monkeypatch):
    """A built record has the canonical 13-key contract + top_3_evidence
    text_preview truncated to 80 chars."""
    import eval.faithfulness
    monkeypatch.setattr(eval.faithfulness, "score_response", _stub_score)

    record_in = {
        "persona_id": "aac_user_01",
        "query": "What is Alex wife name?",
        "gold_intent": "personal",
        "gold_bucket": "family",
    }
    result = _stub_result()
    profile_summary = "Alex Carter. ALS. short, humorous, direct"
    rec = run_eval._build_record(record_in, result, alignment_entry=None,
                                  profile_summary=profile_summary)

    expected_keys = {
        "persona_id", "query", "gold_intent", "gold_bucket",
        "predicted_intent", "predicted_top_bucket", "top_3_evidence",
        "response_text", "per_stage_latency_ms", "total_latency_ms",
        "faithfulness", "hallucination_rate", "multimodal_alignment",
        "fallback_triggered",
    }
    assert set(rec.keys()) == expected_keys

    # top_3_evidence shape: list of dicts with bucket/score/text_preview
    assert isinstance(rec["top_3_evidence"], list)
    assert len(rec["top_3_evidence"]) == 3
    for e in rec["top_3_evidence"]:
        assert set(e.keys()) == {"bucket", "score", "text_preview"}

    # text_preview truncated to 80 chars (the second evidence has 100-char text)
    assert len(rec["top_3_evidence"][1]["text_preview"]) == 80

    # predicted_top_bucket = top-1 bucket from evidence
    assert rec["predicted_top_bucket"] == "family"

    # multimodal_alignment passes None through when no entry
    assert rec["multimodal_alignment"] is None


def test_build_record_with_alignment_entry_pass(monkeypatch):
    """A subset query with a non-banned response gets alignment=True."""
    import eval.faithfulness
    monkeypatch.setattr(eval.faithfulness, "score_response", _stub_score)

    record_in = {
        "persona_id": "aac_user_01",
        "query": "What is Alex wife name?",
        "gold_intent": "personal",
        "gold_bucket": "family",
    }
    result = _stub_result(response="Sam, his wife of twelve years.")
    entry = {"banned_starts": ["no", "don't", "can't", "won't",
                                "shouldn't", "nope"]}
    rec = run_eval._build_record(record_in, result, alignment_entry=entry,
                                  profile_summary="x")
    # "Sam," doesn't start with any banned word -> True
    assert rec["multimodal_alignment"] is True


# ---------------------------------------------------------------------------
# 10. Config snapshot
# ---------------------------------------------------------------------------

def test_config_snapshot_includes_eval_nli_model():
    """The config snapshot bridges the EVAL_NLI_MODEL constant from
    Plan 04-01's eval/faithfulness.py -- this is the hex-pin regression
    bridge."""
    snap = run_eval._config_snapshot()
    expected_keys = {
        "EMBEDDER", "RERANK_TOP", "LATENCY_BUDGET_MS", "BON_FEEDBACK_ALPHA",
        "GAZE_PRIOR_BUMP", "FALLBACK_LLM_MODEL", "EVAL_NLI_MODEL",
    }
    assert set(snap.keys()) == expected_keys
    assert snap["EVAL_NLI_MODEL"] == "cross-encoder/nli-deberta-v3-small"
    # Sanity: the config knobs from pipeline/config.py are pulled correctly
    assert snap["EMBEDDER"] == "sentence-transformers/all-MiniLM-L6-v2"
    assert snap["RERANK_TOP"] == 3
    assert snap["LATENCY_BUDGET_MS"] == 5000


# ---------------------------------------------------------------------------
# 11. Subprocess --dry-run
# ---------------------------------------------------------------------------

def test_dry_run_main_prints_wall_time():
    """`python -m eval.run_eval --dry-run` exits 0 and prints WALL_TIME."""
    result = subprocess.run(
        [sys.executable, "-m", "eval.run_eval", "--dry-run"],
        capture_output=True, text=True, cwd=str(REPO_ROOT), timeout=60,
    )
    assert result.returncode == 0, (
        f"exit={result.returncode} stdout={result.stdout!r} stderr={result.stderr!r}"
    )
    assert "WALL_TIME=" in result.stdout
    # Prints 60 dry-run lines + a summary
    assert "[1/60] DRY-RUN" in result.stdout
    assert "[60/60] DRY-RUN" in result.stdout


# ---------------------------------------------------------------------------
# 12. Normalize helper
# ---------------------------------------------------------------------------

def test_normalize_intent_handles_both_dashes():
    """``open-domain`` and ``open_domain`` both normalise to ``open_domain``."""
    assert run_eval._normalize_intent("open-domain") == "open_domain"
    assert run_eval._normalize_intent("open_domain") == "open_domain"
    assert run_eval._normalize_intent("personal") == "personal"
    assert run_eval._normalize_intent("contextual") == "contextual"
    assert run_eval._normalize_intent(None) is None
