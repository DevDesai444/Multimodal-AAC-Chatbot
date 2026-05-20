"""Milestone 2 baseline entity-overlap faithfulness scorer (used in A4 only).

The original M2 metric: tokenize response and evidence into content-word
tokens (lowercased, strip punctuation, drop stopwords + short words),
compute |intersect| / |response_tokens| as a proxy for "response stays
inside the evidence vocabulary".

NLI (eval.faithfulness.score_response) is the Phase 3 replacement; A4
runs both scorers on the same cached response set so the paper can show
the entity-overlap baseline (44.1% per STATE.md "Carried Forward") vs
the NLI scorer side-by-side on apples-to-apples premises.

Public surface:
    entity_overlap_score(response, evidence_text) -> {overlap_score,
                                                       n_response_tokens,
                                                       n_overlap}

Pure-stdlib by design — no nltk / spacy / sentence_transformers / torch.
Module import cost is sub-millisecond; the only stdlib import is `re`.

Vacuous-truth contract (matches eval.faithfulness.score_response so A4
side-by-side comparison is apples-to-apples):
    - empty response       -> {1.0, 0, 0}
    - empty evidence       -> {1.0, n_response_tokens, 0}
"""
from __future__ import annotations

import re

# Minimal English stopword list — matches the M2 baseline (subjective but
# adequate for a content-word proxy). Pure-stdlib; no nltk import.
_STOPWORDS = frozenset({
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "has", "have", "he", "in", "is", "it", "its", "of", "on", "or",
    "that", "the", "this", "to", "was", "were", "will", "with", "you",
    "your", "i", "me", "my", "we", "our", "us", "they", "them", "their",
    "she", "her", "his", "do", "does", "did", "but", "if", "so", "not",
    "no", "yes", "ok", "what", "when", "where", "who", "why", "how",
    "can", "could", "would", "should", "shall", "may", "might", "must",
    "am", "been", "being", "had", "having", "doing", "done",
})
_MIN_TOKEN_LEN = 3

_TOKEN_RE = re.compile(r"[A-Za-z]+")


def _tokenize_content_words(text: str) -> list[str]:
    """Lowercase, regex-extract alphabetic runs, drop stopwords + tokens
    shorter than _MIN_TOKEN_LEN.

    Returns a flat token list (duplicates kept — the overlap metric uses
    set semantics so duplicates are deduped at comparison time).
    """
    if not text:
        return []
    return [
        tok.lower() for tok in _TOKEN_RE.findall(text)
        if len(tok) >= _MIN_TOKEN_LEN and tok.lower() not in _STOPWORDS
    ]


def entity_overlap_score(response: str, evidence_text: str) -> dict:
    """Return Milestone 2 entity-overlap faithfulness score.

    Args:
        response:      full generated response text. May be empty.
        evidence_text: concatenated retrieved-evidence text. May be empty.

    Returns:
        dict with keys:
            overlap_score:      float in [0, 1] — |intersect| / |response_tokens|.
                                Vacuous truth: empty response or empty evidence
                                returns 1.0 (matches the NLI scorer's vacuous
                                contract for apples-to-apples A4 comparison).
            n_response_tokens:  int — count of UNIQUE content tokens in response.
            n_overlap:          int — count of UNIQUE content tokens shared with
                                evidence.
    """
    resp_tokens = set(_tokenize_content_words(response))
    evid_tokens = set(_tokenize_content_words(evidence_text))
    if not resp_tokens:
        # Empty / all-stopwords response -> vacuous truth (cannot be
        # unfaithful with nothing to verify).
        return {"overlap_score": 1.0, "n_response_tokens": 0, "n_overlap": 0}
    if not evid_tokens:
        # No evidence at all -> same vacuous-truth as the NLI scorer's
        # empty-premise branch (we cannot prove unfaithfulness without
        # a premise to compare against).
        return {
            "overlap_score": 1.0,
            "n_response_tokens": len(resp_tokens),
            "n_overlap": 0,
        }
    overlap = resp_tokens & evid_tokens
    return {
        "overlap_score": len(overlap) / len(resp_tokens),
        "n_response_tokens": len(resp_tokens),
        "n_overlap": len(overlap),
    }
