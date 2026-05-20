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

import json
import logging
import time
from typing import Literal, TypedDict

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from pipeline import config
from pipeline.llm_client import chat_completion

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


# --- LLM CoT primary classifier ---

_SYSTEM_PROMPT = """You are a routing classifier for an AAC chatbot. \
Given a partner's utterance directed at the AAC user, decide which of three intent classes it belongs to.

CLASSES:
- personal: the partner is asking about a fact specific to the AAC user's life (family, medical, daily routine, preferences, social circle). Example: "What does Alex take for medication?"
- contextual: the partner is referring to the immediately prior conversation ("repeat that", "what did we just talk about"). No new factual lookup is needed; the recent dialogue is the answer.
- open-domain: a general-knowledge question with no personal grounding ("What is the capital of France?", "How does a BiPAP machine work?"). The AAC user's personal memory store has no answer; this should NOT trigger personal retrieval.

Think step-by-step in 1-2 short sentences, then output STRICT JSON on the LAST line only:

{"class": "personal" | "contextual" | "open-domain", "confidence": <float 0..1>, "reason": "<one short sentence>"}

EXAMPLES:

Q: What is Alex wife name?
Reasoning: Asks for a personal family fact about the AAC user.
{"class": "personal", "confidence": 0.97, "reason": "family fact about the user"}

Q: What medication does Alex take?
Reasoning: Personal medical detail.
{"class": "personal", "confidence": 0.95, "reason": "personal medical fact"}

Q: What show does Alex watch every evening?
Reasoning: Personal daily-routine detail.
{"class": "personal", "confidence": 0.95, "reason": "daily routine fact"}

Q: Can you repeat that?
Reasoning: Refers to the prior turn; no new lookup.
{"class": "contextual", "confidence": 0.96, "reason": "refers to prior turn"}

Q: What did we just talk about?
Reasoning: Asks about conversation history.
{"class": "contextual", "confidence": 0.95, "reason": "asks about recent dialogue"}

Q: What were we discussing before?
Reasoning: Same -- references conversation flow.
{"class": "contextual", "confidence": 0.94, "reason": "references conversation flow"}

Q: What is ALS?
Reasoning: General medical knowledge, not personal.
{"class": "open-domain", "confidence": 0.96, "reason": "general medical knowledge"}

Q: How does a BiPAP machine work?
Reasoning: General mechanism question.
{"class": "open-domain", "confidence": 0.95, "reason": "general mechanism question"}

Q: What is the capital of France?
Reasoning: General knowledge, no personal grounding.
{"class": "open-domain", "confidence": 0.99, "reason": "general knowledge"}

Now classify the next query. Reasoning first, then JSON on the last line."""


def _parse_router_json(raw: str) -> tuple[IntentClass, float, str] | None:
    """Extract the last well-formed JSON object from `raw`.

    Returns (class, confidence, reason) where class is in _VALID_CLASSES,
    confidence is clamped to [0.0, 1.0], and reason is truncated to 200 chars.
    Returns None if no balanced JSON block is found, no block parses, or no
    parsed block has a recognised class value -- any of which forces fallback.
    """
    candidates: list[str] = []
    depth = 0
    start = -1
    for i, ch in enumerate(raw):
        if ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start >= 0:
                    candidates.append(raw[start : i + 1])
                    start = -1
    if not candidates:
        return None
    for blob in reversed(candidates):
        try:
            obj = json.loads(blob)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        cls = obj.get("class")
        if cls not in _VALID_CLASSES:
            continue
        conf_raw = obj.get("confidence", 0.5)
        try:
            conf = float(conf_raw)
        except (TypeError, ValueError):
            conf = 0.5
        conf = max(0.0, min(1.0, conf))
        reason = str(obj.get("reason", ""))[:200]
        return cls, conf, reason
    return None


def classify(
    query: str,
    *,
    conversation_history: list[dict] | None = None,
) -> IntentResult:
    """Route a partner utterance to {personal, contextual, open-domain}.

    Primary: Groq llama-3.1-8b-instant CoT prompt; output parsed as strict JSON.
    Fallback: TF-IDF anchor router (M2 baseline). Triggered on:
      - any exception from chat_completion (network, auth, timeout)
      - JSON parse failure (no balanced object, or no recognised class label)
      - returned `class` value not in {personal, contextual, open-domain}
    Every fallback is logged at WARNING with the exception type / reason.

    `conversation_history` is accepted for API compatibility with Plan 05's
    orchestrator but is not currently consumed by the router prompt; Phase 2
    contextual handling may wire it in.
    """
    del conversation_history  # reserved; see docstring.
    t0 = time.perf_counter()

    messages = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": f"Q: {query}"},
    ]
    try:
        text, _llm_latency, _pt, _ct = chat_completion(
            messages=messages,
            temperature=0.0,
            max_tokens=200,
            timeout_s=5.0,
        )
        parsed = _parse_router_json(text)
        if parsed is None:
            raise ValueError(
                f"router LLM returned no parseable JSON: {text[:200]!r}"
            )
        cls, conf, reason = parsed
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return IntentResult(
            intent_class=cls,
            confidence=conf,
            fallback_used=False,
            latency_ms=latency_ms,
            reason=reason,
        )
    except Exception as e:  # noqa: BLE001 - any failure must fall back
        _logger.warning(
            "intent_router: falling back to TF-IDF (%s: %s)",
            type(e).__name__,
            e,
        )
        cls, conf = _classify_tfidf(query)
        latency_ms = int((time.perf_counter() - t0) * 1000)
        return IntentResult(
            intent_class=cls,
            confidence=conf,
            fallback_used=True,
            latency_ms=latency_ms,
            reason="tfidf-fallback",
        )
