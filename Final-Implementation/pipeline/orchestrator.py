"""Phase 1 top-level orchestrator. Single entry point: respond(...).

Pipeline:
    1. Resolve cue -> constraint string (cue_resolver).
    2. Classify intent (intent_router.classify): {personal, contextual, open-domain}.
    3. If open-domain: skip retrieval entirely (INT-04). evidence=[]; no_evidence=True.
       Else: retrieval.search(K=5) -> reranker.rerank(top_n=3) -> maybe set no_evidence.
    4. Compose prompt (prompt_composer.compose_prompt) with profile + cue + evidence
       + history + query.
    5. Generate 3 candidates (generation.generate_three_candidates).
    6. Assemble and return a RespondResult dict.

Process-wide bucket priors (`_PRIORS`) persist across multiple respond() calls in
the same Python process. Phase 2 UI / Phase 3 BON-02 consume them via
accept_feedback / reject_feedback / reset_priors / snapshot_priors.
"""
from __future__ import annotations

import time
from typing import Optional

from pipeline import config
from pipeline.bucket_priors import BucketPriors
from pipeline.cue_resolver import resolve_cue
from pipeline.data_loader import load_profile
from pipeline.generation import generate_three_candidates
from pipeline.intent_router import classify
from pipeline.prompt_composer import compose_prompt
from pipeline.reranker import rerank
from pipeline.retrieval import search
from pipeline.types import EvidenceItem, RespondResult

# Process-wide priors store. Exposed via the four feedback helpers below so a
# Phase 2 Streamlit session or a Phase 3 BON-02 candidate-selection booster can
# reach in without importing the private name.
_PRIORS = BucketPriors()


def accept_feedback(persona_id: str, bucket: str) -> float:
    """User accepted a candidate from `bucket`; bump prior. Returns new value."""
    return _PRIORS.accept(persona_id, bucket)


def reject_feedback(persona_id: str, bucket: str) -> float:
    """User dismissed a `bucket` candidate; decay prior. Returns new value."""
    return _PRIORS.reject(persona_id, bucket)


def reset_priors(persona_id: Optional[str] = None) -> None:
    """Clear priors. With no persona_id, full reset; else just that persona."""
    _PRIORS.reset(persona_id)


def snapshot_priors(persona_id: str) -> dict[str, float]:
    """All 5 buckets' priors for a persona (defaults unread to init=1.0)."""
    return _PRIORS.snapshot(persona_id)


def respond(
    persona_id: str,
    partner_utterance: str,
    cue_event: str,
    conversation_history: Optional[list[dict]] = None,
    session_preferred: Optional[list[tuple]] = None,
) -> RespondResult:
    """Single end-to-end Phase 1 entry point.

    Args:
        persona_id: folder slug for the bound AAC user. Post-pivot Plan 02-07:
            the slug must either be registered via
            pipeline.data_loader.register_folder(slug, abs_path) (Plan 02-09's
            bind path) OR resolve to an existing directory under DATA_DIR
            (the 3 eval-fixture path). Validation is delegated to
            data_loader.load_profile via _resolve_folder.
        partner_utterance: the partner's spoken/typed query.
        cue_event: stub cue label (e.g. 'thumbs_up'); resolved against the
            persona profile's cue_calibration.
        conversation_history: list of {'role': 'partner'|'user', 'text': str}
            turns, oldest-first. Last CONV_WINDOW=4 are passed to the composer.
        session_preferred: Phase 3 BON-02 — list of (query_emb, response_emb)
            numpy tuples from prior accepts in this Streamlit session. The
            reranker uses them to boost each candidate's cross-encoder score
            via `BON_FEEDBACK_ALPHA * max_cosine(candidate_response_emb,
            prior_response_embs)`. Defaults to None (the boost layer is fully
            transparent on the first turn of any session). Bounded to
            BON_FEEDBACK_MAX_PAIRS=10 by the caller (app.py); the reranker
            is happy with any list length.

    Returns:
        RespondResult dict with all 9 keys (see pipeline/types.py).
    """
    # Post-pivot Plan 02-07: PERSONA_IDS allowlist guard REMOVED.
    # Validation is delegated to pipeline.data_loader.load_profile, which
    # calls _resolve_folder(persona_id) — that raises a clean ValueError if
    # the slug is neither registered (Plan 02-09 register_folder) nor present
    # under DATA_DIR. Arbitrary user-bound folder slugs (e.g. "dev-desai",
    # "myaac") now flow through end-to-end. Phase 4 eval harness still works
    # because the 3 fixture slugs resolve via the DATA_DIR fallback.
    t_total = time.perf_counter()

    # 1. Cue
    profile = load_profile(persona_id)
    cue_constraint = resolve_cue(profile, cue_event)

    # 2. Intent
    intent = classify(partner_utterance, conversation_history=conversation_history)
    intent_class = intent["intent_class"]
    intent_confidence = intent["confidence"]
    intent_fallback = intent["fallback_used"]
    router_ms = intent["latency_ms"]

    # 3. Retrieval (skipped for open-domain)
    evidence: list[EvidenceItem] = []
    retrieve_ms = 0
    rerank_ms = 0
    no_evidence = False

    if intent_class == "open-domain":
        # INT-04: open-domain bypasses the personal memory store entirely.
        no_evidence = True
    else:
        # personal / contextual: dense retrieval + cross-encoder rerank.
        t_r = time.perf_counter()
        candidates = search(
            persona_id,
            partner_utterance,
            top_k=config.K,
            priors=_PRIORS,
        )
        retrieve_ms = int((time.perf_counter() - t_r) * 1000)

        t_rr = time.perf_counter()
        evidence, no_evidence = rerank(
            partner_utterance,
            candidates,
            top_n=config.RERANK_TOP,
            session_preferred=session_preferred,
        )
        rerank_ms = int((time.perf_counter() - t_rr) * 1000)

    # 4. Prompt composition
    sys_msg, usr_msg = compose_prompt(
        profile=profile,
        cue_constraint=cue_constraint,
        evidence=evidence,
        conversation_history=conversation_history,
        partner_query=partner_utterance,
        no_evidence=no_evidence,
    )

    # 5. Generation (3 candidates, mixed temperatures, defensive fallback)
    t_g = time.perf_counter()
    gen = generate_three_candidates(sys_msg, usr_msg)
    generate_ms = int((time.perf_counter() - t_g) * 1000)

    total_ms = int((time.perf_counter() - t_total) * 1000)

    # 6. Assemble RespondResult
    return RespondResult(
        candidates=gen["candidates"],
        intent_class=intent_class,
        intent_confidence=intent_confidence,
        intent_fallback_used=intent_fallback,
        evidence=evidence,
        cue_constraint=cue_constraint,
        no_evidence=no_evidence,
        latency_ms={
            "router": router_ms,
            "retrieve": retrieve_ms,
            "rerank": rerank_ms,
            "generate": generate_ms,
            "total": total_ms,
        },
        tokens={
            "prompt": gen["prompt_tokens"],
            "completion": gen["completion_tokens"],
        },
        # Phase 3 BON-01 — latency-optimised fallback. Mirrored straight from
        # the GenerationResult; True iff any of the 3 candidate calls timed
        # out on the primary model and was re-issued against
        # llama-3.2-3b-instant. Inspector chip in app.py reads these via
        # last.get("fallback") / last.get("fallback_model").
        fallback=gen["fallback_used"],
        fallback_model=gen["fallback_model"],
    )
