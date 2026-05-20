"""Unit tests for eval/faithfulness.py — EVAL-01 NLI scorer.

Coverage:
- Lazy-import discipline (subprocess-based; sys.modules absent check)
- Vacuous-truth contract on empty/whitespace response (no model load)
- Vacuous-truth contract on empty premise (n_sentences correct)
- _split_sentences regex pure-Python correctness
- Entailment matrix via _StubCrossEncoder (entail / neutral / contra rows)
- All-entailment and all-contradiction edge cases
- EVAL_NLI_MODEL hex-pin regression (canonical occurrence count == 1)

All tests run offline — no model download. The stub returns deterministic
logits so the entailment matrix is reproducible across machines.
"""
from __future__ import annotations

import subprocess
import sys

import numpy as np

import eval.faithfulness as ef


class _StubCrossEncoder:
    """Deterministic stand-in so tests run offline without downloading
    the 270 MB nli-deberta-v3-small model. Mirrors the
    sentence_transformers.CrossEncoder.predict() signature: takes a list
    of (premise, hypothesis) pairs and returns a numpy array of logits
    with shape (n_pairs, 3) in NLI_LABELS order
    (contradiction, entailment, neutral)."""

    def __init__(self, logits: np.ndarray):
        self._logits = logits  # shape (n_pairs, 3)

    def predict(self, pairs, show_progress_bar: bool = False):
        assert len(pairs) == self._logits.shape[0], (
            f"stub configured for {self._logits.shape[0]} pairs, "
            f"got {len(pairs)}"
        )
        return self._logits


# ---------------------------------------------------------------------------
# 1. Lazy-import discipline
# ---------------------------------------------------------------------------

def test_lazy_import_discipline():
    """`import eval.faithfulness` MUST NOT pull torch / transformers /
    sentence_transformers into sys.modules. Run in a fresh subprocess so
    we don't get false-positive hits from other tests in the same pytest
    session importing those modules."""
    code = (
        "import sys; import eval.faithfulness; "
        "assert 'sentence_transformers' not in sys.modules, 'eager ST'; "
        "assert 'torch' not in sys.modules, 'eager torch'; "
        "assert 'transformers' not in sys.modules, 'eager transformers'; "
        "print('OK')"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True
    )
    assert result.returncode == 0, (
        f"lazy-import discipline broken:\n"
        f"stdout={result.stdout!r}\nstderr={result.stderr!r}"
    )
    assert result.stdout.strip() == "OK"


# ---------------------------------------------------------------------------
# 2-4. Vacuous-truth contracts (no model load)
# ---------------------------------------------------------------------------

def test_empty_response_returns_vacuous_truth():
    """Empty response -> {1.0, 0.0, 0} EXACTLY (NOT NaN). Short-circuits
    before any model load."""
    result = ef.score_response("", "evid", "prof")
    assert result == {
        "faithfulness": 1.0,
        "hallucination_rate": 0.0,
        "n_sentences": 0,
    }


def test_whitespace_only_response_returns_vacuous_truth():
    """Whitespace-only response -> same vacuous-truth contract as empty."""
    result = ef.score_response("   \n  ", "evid", "prof")
    assert result == {
        "faithfulness": 1.0,
        "hallucination_rate": 0.0,
        "n_sentences": 0,
    }


def test_empty_premise_returns_vacuous_truth_with_correct_n():
    """Non-empty response + empty premise -> faithfulness=1.0,
    hallucination_rate=0.0, n_sentences correct. We can't prove
    contradiction without a premise, so vacuous-truth holds — but
    n_sentences must reflect the actual sentence count."""
    result = ef.score_response("This is a sentence. Here is another.", "", "")
    assert result == {
        "faithfulness": 1.0,
        "hallucination_rate": 0.0,
        "n_sentences": 2,
    }


# ---------------------------------------------------------------------------
# 5. _split_sentences regex correctness (pure-Python; no model load)
# ---------------------------------------------------------------------------

def test_split_sentences_basic():
    """Direct test of _split_sentences: handles ., !, ?, whitespace-only,
    and single-sentence inputs."""
    assert ef._split_sentences("Hello world. How are you? I am fine!") == [
        "Hello world.",
        "How are you?",
        "I am fine!",
    ]
    assert ef._split_sentences("   \n ") == []
    assert ef._split_sentences("") == []
    assert ef._split_sentences("Single.") == ["Single."]


# ---------------------------------------------------------------------------
# 6-8. Entailment matrix via _StubCrossEncoder
# ---------------------------------------------------------------------------

def test_score_response_entailment_matrix_with_stub_model(monkeypatch):
    """3 sentences, one each of entailment / neutral / contradiction.
    Label order: (contradiction, entailment, neutral) — argmax indices
    1, 2, 0 -> entailment, neutral, contradiction.
    Expected: faithfulness = 2/3 (entail+neutral), hallucination = 1/3."""
    stub_logits = np.array(
        [
            [0.1, 0.8, 0.1],  # argmax=1 -> entailment
            [0.1, 0.1, 0.8],  # argmax=2 -> neutral
            [0.8, 0.1, 0.1],  # argmax=0 -> contradiction
        ]
    )
    monkeypatch.setattr(ef, "_NLI_MODEL", _StubCrossEncoder(stub_logits))

    result = ef.score_response(
        "First. Second. Third.",
        "evidence text",
        "Alex. ALS. short, humorous, direct",
    )
    assert result["n_sentences"] == 3
    assert result["faithfulness"] == 2 / 3, result
    assert result["hallucination_rate"] == 1 / 3, result


def test_score_response_all_entailment(monkeypatch):
    """4 sentences all argmax to entailment (index 1).
    Expected: faithfulness=1.0, hallucination_rate=0.0."""
    stub_logits = np.array(
        [
            [0.1, 0.9, 0.0],
            [0.1, 0.9, 0.0],
            [0.1, 0.9, 0.0],
            [0.1, 0.9, 0.0],
        ]
    )
    monkeypatch.setattr(ef, "_NLI_MODEL", _StubCrossEncoder(stub_logits))

    result = ef.score_response(
        "S1. S2. S3. S4.",
        "evidence",
        "profile",
    )
    assert result == {
        "faithfulness": 1.0,
        "hallucination_rate": 0.0,
        "n_sentences": 4,
    }


def test_score_response_all_contradiction(monkeypatch):
    """4 sentences all argmax to contradiction (index 0).
    Expected: faithfulness=0.0, hallucination_rate=1.0."""
    stub_logits = np.array(
        [
            [0.9, 0.05, 0.05],
            [0.9, 0.05, 0.05],
            [0.9, 0.05, 0.05],
            [0.9, 0.05, 0.05],
        ]
    )
    monkeypatch.setattr(ef, "_NLI_MODEL", _StubCrossEncoder(stub_logits))

    result = ef.score_response(
        "S1. S2. S3. S4.",
        "evidence",
        "profile",
    )
    assert result == {
        "faithfulness": 0.0,
        "hallucination_rate": 1.0,
        "n_sentences": 4,
    }


# ---------------------------------------------------------------------------
# 9. Hex-pin regression for EVAL_NLI_MODEL
# ---------------------------------------------------------------------------

def test_eval_nli_model_constant_pinned():
    """EVAL_NLI_MODEL must equal the canonical pin and the literal must
    appear EXACTLY ONCE in eval/faithfulness.py source. Any duplication
    or drift trips this regression test."""
    assert ef.EVAL_NLI_MODEL == "cross-encoder/nli-deberta-v3-small"
    src = open("eval/faithfulness.py", encoding="utf-8").read()
    assert src.count('"cross-encoder/nli-deberta-v3-small"') == 1, (
        "EVAL_NLI_MODEL hex-pin must appear exactly once in source"
    )
    # Label order is locked by the upstream model card; document the
    # invariant here so any drift in NLI_LABELS shows up in tests.
    assert ef.NLI_LABELS == ("contradiction", "entailment", "neutral")
