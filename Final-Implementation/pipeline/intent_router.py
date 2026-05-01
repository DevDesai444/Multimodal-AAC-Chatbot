"""Intent router: zero-shot Groq CoT primary + Milestone 2 TF-IDF anchor fallback.

Fix target: M2 baseline misrouted ~27% of open-domain queries. The LLM CoT primary
path is the upgrade; the TF-IDF anchor router is preserved verbatim as the fallback.

INT-01: zero-shot LLM router with chain-of-thought (Groq llama-3.1-8b-instant).
INT-02: target >= 90% intent accuracy on the 60-query eval set.
INT-03: fall back to TF-IDF anchor classifier on LLM failure / timeout / malformed JSON.
INT-04: open-domain queries bypass retrieval entirely (the orchestrator honours this).

This module is built in two layers (see Phase 01 Plan 03):
  1. The TF-IDF anchor fallback (this file, Task 1) -- dependency-free, deterministic,
     and the safety net that lets the smoke test pass even with no GROQ_API_KEY.
  2. The Groq CoT primary classifier and public ``classify()`` entry point (Task 2).
"""
from __future__ import annotations

import logging
from typing import Literal, TypedDict

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from pipeline import config

_logger = logging.getLogger("pipeline.intent_router")

IntentClass = Literal["personal", "contextual", "open-domain"]
_VALID_CLASSES: tuple[IntentClass, ...] = ("personal", "contextual", "open-domain")


class IntentResult(TypedDict):
    intent_class: IntentClass
    confidence: float
    fallback_used: bool
    latency_ms: int
    reason: str


# --- TF-IDF anchor fallback (lifted verbatim from Milestone 2 baseline notebook) ---
#
# These three anchor pools are the M2 anchors copied verbatim from
# Milestone2/AAC_Milestone2_Baseline.ipynb (cell defining INTENT_ANCHORS).
# Lock the spelling -- eval comparability with the M2 baseline depends on it.
# Note: the M2 dict keyed open-domain as "open_domain" (underscore); the router's
# external class label is "open-domain" (hyphen) per the IntentClass contract.
PERSONAL_ANCHORS: list[str] = [
    "what is the user personal information",
    "tell me about this person life routine preferences",
    "information about family medical history habits",
    "what does this individual do in daily life",
    "specific details about this person likes dislikes",
    "user profile routine medication family schedule",
    "what time does this person see caregiver therapy",
    "personal memory biography autobiography details",
]

CONTEXTUAL_ANCHORS: list[str] = [
    "what did we just discuss in this conversation",
    "refer back to something said earlier in this chat",
    "what was the previous topic we were talking about",
    "can you repeat or clarify what was mentioned before",
    "follow up on the last thing that was said",
    "remind me what we talked about earlier session",
    "what was that go back previous message again",
]

OPEN_DOMAIN_ANCHORS: list[str] = [
    "what is a general fact about the world",
    "explain a concept or provide general knowledge",
    "what is the definition of a medical condition disease",
    "general question about science history medicine culture",
    "how does something work in general public knowledge",
    "what is cerebral palsy autism als parkinson disease",
    "capital city country history event definition explain",
    "what is the meaning of a clinical term diagnosis",
    "explain a therapy treatment procedure in general",
    "what does a medication drug do in general",
    "general biology anatomy neurology terminology",
    "what is a syndrome disorder condition in medicine",
]

# The M2 baseline also keeps a verbatim contextual-keyword shortcut layer that
# fires before TF-IDF; preserved here so the fallback routes "Can you repeat
# that?" -> contextual deterministically even when bigram coverage is thin.
_CONTEXTUAL_KEYWORDS: list[str] = [
    "repeat", "said earlier", "last message", "previous", "just talked",
    "a minute ago", "what did we", "remind me", "scroll back",
    "what was that", "earlier in", "just mentioned", "can you repeat",
    "go back", "what were we",
]

_ANCHORS: dict[IntentClass, list[str]] = {
    "personal": PERSONAL_ANCHORS,
    "contextual": CONTEXTUAL_ANCHORS,
    "open-domain": OPEN_DOMAIN_ANCHORS,
}


def _build_tfidf():
    corpus: list[str] = [a for cls in _VALID_CLASSES for a in _ANCHORS[cls]]
    # ngram_range=(1, 2) matches the M2 baseline TfidfVectorizer settings.
    vec = TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=1)
    mat = vec.fit_transform(corpus)
    boundaries: list[tuple[IntentClass, int, int]] = []
    cursor = 0
    for cls in _VALID_CLASSES:
        n = len(_ANCHORS[cls])
        boundaries.append((cls, cursor, cursor + n))
        cursor += n
    return vec, mat, boundaries


_TFIDF_CACHE = None


def _classify_tfidf(query: str) -> tuple[IntentClass, float]:
    """Return (class, softmax-confidence) using cosine sim against anchor pools.

    Softmax temperature tau = config.TFIDF_TAU = 0.125 (matches CONTEXT.md
    <specifics> table). Per-class score is the max cosine similarity against
    that class's anchor pool. A verbatim M2 contextual-keyword shortcut wins
    before the TF-IDF math runs.
    """
    global _TFIDF_CACHE
    # M2 contextual-keyword shortcut (deterministic, fires before TF-IDF).
    q_lower = query.lower()
    for kw in _CONTEXTUAL_KEYWORDS:
        if kw in q_lower:
            return "contextual", 0.95

    if _TFIDF_CACHE is None:
        _TFIDF_CACHE = _build_tfidf()
    vec, mat, boundaries = _TFIDF_CACHE
    q_vec = vec.transform([query])
    sims = cosine_similarity(q_vec, mat)[0]  # shape (N,)

    per_class: dict[IntentClass, float] = {}
    for cls, lo, hi in boundaries:
        per_class[cls] = float(sims[lo:hi].max() if hi > lo else 0.0)

    tau = config.TFIDF_TAU
    classes = list(per_class.keys())
    logits = np.array([per_class[c] / tau for c in classes])
    logits -= logits.max()  # numerical stability
    probs = np.exp(logits)
    probs /= probs.sum()
    best_idx = int(probs.argmax())
    return classes[best_idx], float(probs[best_idx])
