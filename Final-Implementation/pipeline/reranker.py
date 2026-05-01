"""Cross-encoder reranker for the Phase 1 retrieval pipeline.

Lazy-loads the cross-encoder model (cross-encoder/ms-marco-MiniLM-L-6-v2 by
default — see pipeline.config.RERANKER) on the first rerank() call so module
import stays cheap. Subsequent calls reuse the cached instance.

The Phase-4 NLI / faithfulness scorer is intentionally out of scope here.
"""
from __future__ import annotations

from pipeline import config
from pipeline.types import EvidenceItem

# Lazy-init: filled on first call to _get_cross_encoder().
_ce = None  # type: ignore[var-annotated]


def _get_cross_encoder():
    """Return the (cached) CrossEncoder instance, loading on first use."""
    global _ce
    if _ce is None:
        # Import inside function so module-level `import pipeline.reranker`
        # never pulls in sentence_transformers / torch / huggingface.
        from sentence_transformers import CrossEncoder
        _ce = CrossEncoder(config.RERANKER)
    return _ce


def rerank(
    query: str,
    candidates: list[EvidenceItem],
    *,
    top_n: int = config.RERANK_TOP,
) -> tuple[list[EvidenceItem], bool]:
    """Score (query, doc) pairs with the cross-encoder and return (top_n, no_evidence_flag).

    Behaviour:
      - Empty candidates -> ([], True).
      - Each candidate's `score` field is REPLACED with the cross-encoder score
        so downstream consumers see one consistent score scale (the priors-
        scaled retrieval score from pipeline.retrieval.search is overwritten).
      - no_evidence_flag is True when the new top-1 score is below
        config.EVIDENCE_FLOOR (0.15).
    """
    if not candidates:
        return [], True

    ce = _get_cross_encoder()
    pairs = [(query, c["text"]) for c in candidates]
    scores = ce.predict(pairs, show_progress_bar=False)

    rescored: list[EvidenceItem] = [
        {"bucket": c["bucket"], "text": c["text"], "score": float(s)}
        for c, s in zip(candidates, scores)
    ]
    rescored.sort(key=lambda x: x["score"], reverse=True)

    top = rescored[:top_n]
    no_evidence = top[0]["score"] < config.EVIDENCE_FLOOR
    return top, no_evidence
