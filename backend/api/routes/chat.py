"""Chat respond / accept / reset routes.

respond wraps pipeline.respond. accept bumps the per-folder bucket prior
and, when (query, response_text) are both supplied, embeds them via
pipeline.reranker._embed_text and stores the pair in
deps.SESSION_PREFERRED[slug] so subsequent respond calls feed it as
session_preferred to the BON-02 reranker boost.
"""
from __future__ import annotations

from fastapi import APIRouter

from backend.api import deps
from backend.api.schemas import AcceptRequest, RespondRequest, RespondResponse
from pipeline import orchestrator, reranker

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/respond", response_model=RespondResponse)
def respond(req: RespondRequest) -> RespondResponse:
    with deps.lock():
        session_preferred = list(deps.SESSION_PREFERRED.get(req.persona_id, []))
    result = orchestrator.respond(
        persona_id=req.persona_id,
        partner_utterance=req.partner_utterance,
        cue_event=req.cue_event,
        conversation_history=req.conversation_history,
        session_preferred=session_preferred or None,
        user_spoken_intent=req.user_spoken_intent,
    )
    return RespondResponse.model_validate(result)


@router.post("/accept")
def accept(req: AcceptRequest) -> dict[str, float | bool]:
    new_prior = orchestrator.accept_feedback(req.folder_slug, req.bucket)
    appended = False
    if req.query and req.response_text:
        q_emb = reranker._embed_text(req.query)
        r_emb = reranker._embed_text(req.response_text)
        with deps.lock():
            deps.SESSION_PREFERRED.setdefault(req.folder_slug, []).append(
                (q_emb, r_emb),
            )
        appended = True
    return {"new_prior": float(new_prior), "session_pair_appended": appended}


@router.post("/reset/{slug}")
def reset(slug: str) -> dict[str, bool]:
    orchestrator.reset_priors(slug)
    with deps.lock():
        deps.SESSION_PREFERRED.pop(slug, None)
    return {"reset": True}
