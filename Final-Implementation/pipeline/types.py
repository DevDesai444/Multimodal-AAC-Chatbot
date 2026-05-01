"""TypedDict contracts for the Phase 1 pipeline.

These shapes are pinned from .planning/phases/01-pipeline-core/01-CONTEXT.md
<decisions> "Top-level orchestrator". Downstream plans import these
TypedDicts to type their function signatures.
"""
from typing import List, Literal, TypedDict


class EvidenceItem(TypedDict):
    bucket: str
    text: str
    score: float


class LatencyBreakdown(TypedDict):
    router: int
    retrieve: int
    rerank: int
    generate: int
    total: int


class TokenCounts(TypedDict):
    prompt: int
    completion: int


IntentClass = Literal["personal", "contextual", "open-domain"]


class RespondResult(TypedDict):
    candidates: List[str]               # exactly 3
    intent_class: IntentClass
    intent_confidence: float
    intent_fallback_used: bool
    evidence: List[EvidenceItem]        # length 0 for open-domain, up to 3 otherwise
    cue_constraint: str
    no_evidence: bool
    latency_ms: LatencyBreakdown
    tokens: TokenCounts
