"""Cross-encoder reranker for the Phase 1 retrieval pipeline.

Lazy-loads the cross-encoder model (cross-encoder/ms-marco-MiniLM-L-6-v2 by
default — see pipeline.config.RERANKER) on the first rerank() call so module
import stays cheap. Subsequent calls reuse the cached instance.

Phase 3 BON-02 (candidate-selection feedback) layered additively on top of
the demo-version anchor:
  - new optional kwarg `session_preferred: list[(query_emb, response_emb)]`
    on `rerank()`. When provided, each candidate's cross-encoder score is
    boosted by `BON_FEEDBACK_ALPHA * max_cosine(candidate_response_emb,
    prior_preferred_response_embs)`.
  - new lazy-loaded helper `_embed_text(s)` that reuses the same MiniLM
    model (`pipeline.config.EMBEDDER`) the retrieval layer already pays
    for. The embedder is a SEPARATE instance from the retrieval-side
    cache (`pipeline.retrieval._EF_CACHE`) — the SentenceTransformer
    library handles model-weight sharing under the hood, so the
    duplicate cache is a few KB of Python state, not a duplicate model
    download.
  - new helper `_cosine(a, b)` for single-pair cosine similarity, safe
    on zero-norm vectors.

All numpy / sentence_transformers imports are deferred INSIDE the helper
functions so `import pipeline.reranker` stays cheap (preserves the lazy-
import discipline that gates `python -c "import pipeline; ..."` checks).

The Phase-4 NLI / faithfulness scorer is intentionally out of scope here.
"""
from __future__ import annotations

from typing import Optional

from pipeline import config
from pipeline.types import EvidenceItem

# Lazy-init: filled on first call to _get_cross_encoder().
_ce = None  # type: ignore[var-annotated]
# Lazy-init: filled on first call to _get_embedder() (BON-02).
_embedder = None  # type: ignore[var-annotated]


def _get_cross_encoder():
    """Return the (cached) CrossEncoder instance, loading on first use."""
    global _ce
    if _ce is None:
        # Import inside function so module-level `import pipeline.reranker`
        # never pulls in sentence_transformers / torch / huggingface.
        from sentence_transformers import CrossEncoder
        _ce = CrossEncoder(config.RERANKER)
    return _ce


def _get_embedder():
    """Return the (cached) SentenceTransformer for BON-02 embedding work.

    Reuses `pipeline.config.EMBEDDER` (MiniLM) so we don't add a new
    dependency or a new model download. Lazy-loaded on first call.
    """
    global _embedder
    if _embedder is None:
        from sentence_transformers import SentenceTransformer
        _embedder = SentenceTransformer(config.EMBEDDER)
    return _embedder


def _embed_text(s: str):
    """Return a 1-D numpy array (float32) embedding of `s`.

    Lazy-loads MiniLM on first call. Used by BON-02 to embed the partner
    query and the accepted-response text on the user's accept event, and
    also to embed each candidate's response text inside `rerank()` when
    `session_preferred` is provided.
    """
    import numpy as np
    emb = _get_embedder().encode([s], show_progress_bar=False, convert_to_numpy=True)
    return emb[0].astype("float32")


def _cosine(a, b) -> float:
    """Single cosine similarity between two 1-D numpy arrays.

    Returns 0.0 when either vector has zero norm so the caller never
    propagates a NaN into the rerank score.
    """
    import numpy as np
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na == 0.0 or nb == 0.0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))


def rerank(
    query: str,
    candidates: list[EvidenceItem],
    *,
    top_n: int = config.RERANK_TOP,
    session_preferred: Optional[list[tuple]] = None,
) -> tuple[list[EvidenceItem], bool]:
    """Score (query, doc) pairs with the cross-encoder and return (top_n, no_evidence_flag).

    Behaviour:
      - Empty candidates -> ([], True).
      - Each candidate's `score` field is REPLACED with the cross-encoder score
        so downstream consumers see one consistent score scale (the priors-
        scaled retrieval score from pipeline.retrieval.search is overwritten).
      - When `session_preferred` is a non-empty list of `(query_emb,
        response_emb)` numpy tuples (BON-02), each candidate's score is
        boosted by:
            score += BON_FEEDBACK_ALPHA * max_cosine(candidate_response_emb,
                                                    prior_response_embs)
        The boost uses MAX cosine across all prior preferred response_embs
        (not mean), so a single strong prior match drives the boost.
      - `no_evidence_flag` is True when the new top-1 score (post-boost) is
        below `config.EVIDENCE_FLOOR`. Boost can therefore rescue a
        marginal candidate from the no-evidence branch — this is the
        intended BON-02 semantics per `.planning/phases/03-bonus-features/
        03-CONTEXT.md`.

    Backward compat: callers that don't pass `session_preferred` (or pass
    `None` / `[]`) get IDENTICAL output to the pre-BON-02 behaviour. Phase 1
    smoke tests, Phase 2 Streamlit submit handler, and the Plan 02-07
    arbitrary-slug regression all continue to work unchanged.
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

    # ---- BON-02: candidate-selection feedback boost ----
    if session_preferred:
        # Filter out malformed tuples defensively (only well-formed (q_emb, r_emb)
        # pairs contribute). Empty after filter == no boost (parity with
        # session_preferred=None / []).
        prior_response_embs = [
            pair[1] for pair in session_preferred
            if pair is not None and len(pair) == 2
        ]
        if prior_response_embs:
            for item in rescored:
                cand_emb = _embed_text(item["text"])
                max_cos = max(_cosine(cand_emb, prev) for prev in prior_response_embs)
                item["score"] = item["score"] + config.BON_FEEDBACK_ALPHA * max_cos

    rescored.sort(key=lambda x: x["score"], reverse=True)

    top = rescored[:top_n]
    no_evidence = top[0]["score"] < config.EVIDENCE_FLOOR
    return top, no_evidence
