"""Pydantic v2 request/response models for the FastAPI routes.

The shapes mirror pipeline/types.py's RespondResult plus a handful of
route-specific request bodies. We re-validate the dict that pipeline.respond
returns through `RespondResponse.model_validate` so the wire format is
guaranteed to match the schema regardless of any TypedDict drift inside
the pipeline.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


IntentClass = Literal["personal", "contextual", "open-domain"]
BucketName = Literal["family", "work", "health", "social", "preferences"]


class EvidenceItemModel(BaseModel):
    bucket: str
    text: str
    score: float


class LatencyBreakdownModel(BaseModel):
    router: int
    retrieve: int
    rerank: int
    generate: int
    total: int


class TokenCountsModel(BaseModel):
    prompt: int
    completion: int


class RespondRequest(BaseModel):
    persona_id: str = Field(..., description="Bound folder slug.")
    partner_utterance: str
    cue_event: str = Field(
        default="neutral",
        description="Raw cue label; 'gaze_hit:<bucket>' is allowed.",
    )
    conversation_history: Optional[list[dict]] = None
    user_spoken_intent: Optional[Literal["yes", "no"]] = None


class RespondResponse(BaseModel):
    model_config = ConfigDict(extra="ignore")

    candidates: list[str]
    intent_class: IntentClass
    intent_confidence: float
    intent_fallback_used: bool
    evidence: list[EvidenceItemModel]
    cue_constraint: str
    no_evidence: bool
    latency_ms: LatencyBreakdownModel
    tokens: TokenCountsModel
    fallback: bool = False
    fallback_model: Optional[str] = None
    conflict_detected: bool = False


class AcceptRequest(BaseModel):
    folder_slug: str
    bucket: str
    query: Optional[str] = None
    response_text: Optional[str] = None


class BindFolderRequest(BaseModel):
    abs_path: str
    folder_slug: str


class BindFolderResponse(BaseModel):
    folder_slug: str
    abs_path: str
    job_id: str


class IngestStatusResponse(BaseModel):
    folder_slug: str
    job_id: str
    phase: str
    detail: str
    pct: float


class PriorsSnapshot(BaseModel):
    folder_slug: str
    priors: dict[str, float]


class FolderEntry(BaseModel):
    folder_slug: str
    abs_path: str
