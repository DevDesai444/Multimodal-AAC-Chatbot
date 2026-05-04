"""EVAL-01: NLI faithfulness scorer.

Public surface:
    score_response(response, evidence_text, profile_summary) -> dict

Returns {faithfulness: float, hallucination_rate: float, n_sentences: int}.

Empty-response contract: 0 sentences -> faithfulness=1.0, hallucination_rate=0.0
(vacuous truth, NOT NaN — propagating NaN would poison aggregate means in
Plan 04-02's run_eval harness).

Lazy-import discipline: the cross-encoder model is loaded inside
`_get_nli_model()` on first call. `import eval.faithfulness` does NOT
pull torch / transformers / sentence_transformers at module-import time.
"""
from __future__ import annotations

import re

EVAL_NLI_MODEL = "cross-encoder/nli-deberta-v3-small"
# CrossEncoder predict() returns logits in this label order for the
# nli-deberta-v3-small model. Confirmed at:
#   https://huggingface.co/cross-encoder/nli-deberta-v3-small
NLI_LABELS = ("contradiction", "entailment", "neutral")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

_NLI_MODEL = None  # lazy-loaded singleton — see _get_nli_model()


def _get_nli_model():
    """Lazy-load the cross-encoder. Mirrors pipeline.intent_router._TFIDF_CACHE
    idiom so a process pays the model-load cost exactly once."""
    global _NLI_MODEL
    if _NLI_MODEL is None:
        from sentence_transformers import CrossEncoder  # noqa: deferred-import
        _NLI_MODEL = CrossEncoder(EVAL_NLI_MODEL)
    return _NLI_MODEL


def _split_sentences(response: str) -> list[str]:
    """Split a response on . ! ? followed by whitespace; drop empty pieces."""
    if not response or not response.strip():
        return []
    parts = SENTENCE_SPLIT_RE.split(response.strip())
    return [p.strip() for p in parts if p.strip()]


def score_response(
    response: str,
    evidence_text: str,
    profile_summary: str,
) -> dict:
    """Score a response sentence-by-sentence against evidence + profile.

    Args:
        response: full generated response text. May be empty.
        evidence_text: concatenated retrieved-document texts (e.g. via
            ' '.join(item['text'] for item in result['evidence'])).
        profile_summary: short string with display_name + condition +
            top preferred_style tags, prepared by the caller.

    Returns:
        dict with keys:
            faithfulness:        float in [0, 1] — fraction of sentences
                                 labelled entailment OR neutral.
            hallucination_rate:  float in [0, 1] — fraction labelled
                                 contradiction.
            n_sentences:         int — count of non-empty sentences after
                                 splitting `response`.

        Empty-response contract: n_sentences == 0 ->
            {faithfulness: 1.0, hallucination_rate: 0.0, n_sentences: 0}
            (vacuous truth — NOT NaN).
    """
    sentences = _split_sentences(response)
    if not sentences:
        return {
            "faithfulness": 1.0,
            "hallucination_rate": 0.0,
            "n_sentences": 0,
        }

    premise = (evidence_text or "") + " " + (profile_summary or "")
    premise = premise.strip()
    if not premise:
        # No evidence at all — every sentence is vacuously neutral
        # (we cannot prove contradiction without a premise). Treat as
        # fully faithful, zero hallucination, but record the sentence
        # count so downstream aggregates can detect the all-empty-premise
        # corner.
        return {
            "faithfulness": 1.0,
            "hallucination_rate": 0.0,
            "n_sentences": len(sentences),
        }

    model = _get_nli_model()
    pairs = [(premise, s) for s in sentences]
    # CrossEncoder predict returns either:
    #   - a 2-D numpy array of logits (one row per pair) when the model
    #     is multi-class, OR
    #   - a 1-D array (single-score) for sigmoid heads.
    # nli-deberta-v3-small is multi-class (3 labels) so we get 2-D.
    logits = model.predict(pairs, show_progress_bar=False)

    n_total = len(sentences)
    n_entail_or_neutral = 0
    n_contra = 0
    for row in logits:
        # argmax over (contradiction, entailment, neutral)
        idx = int(row.argmax())
        label = NLI_LABELS[idx]
        if label == "contradiction":
            n_contra += 1
        else:  # entailment OR neutral
            n_entail_or_neutral += 1

    return {
        "faithfulness": n_entail_or_neutral / n_total,
        "hallucination_rate": n_contra / n_total,
        "n_sentences": n_total,
    }
