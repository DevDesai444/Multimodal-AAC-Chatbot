"""TypedDict contracts for the Phase 1 pipeline.

These shapes are pinned from .planning/phases/01-pipeline-core/01-CONTEXT.md
<decisions> "Top-level orchestrator". Downstream plans import these
TypedDicts to type their function signatures.

Phase 3 BON-01 (latency-optimised fallback) appended two keys to
RespondResult — see the class body below. They default to False / None
on the happy path; the inspector chip in app.py reads them via
`last.get('fallback')` so pre-BON-01 cached results don't KeyError.

Phase 3 BON-04 (structured-conflict UI, whisper-FREE) appended a
single bool key after the BON-01 keys — see `conflict_detected` in the
class body below. True iff the user-spoken intent (from the
'I said yes' / 'I said no' button pair in app.py) contradicts the
active cue label per pipeline.conflict_resolver. Same `.get()` guard
pattern in app.py for backward compat with cached results from
earlier sessions.
"""
from typing import List, Literal, Optional, TypedDict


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
    # Phase 3 BON-01 (latency-optimised fallback). True when ANY of the 3
    # candidate generation calls timed out on the primary model and was
    # re-issued against `fallback_model`. The inspector chip is only
    # rendered when fallback is True.
    fallback: bool
    fallback_model: Optional[str]
    # Phase 3 BON-04 (structured-conflict UI, whisper-FREE). True iff the
    # user-spoken intent (from the 'I said yes' / 'I said no' button pair in
    # app.py) contradicts the active cue label per
    # pipeline.conflict_resolver.detect_conflict. When True, `candidates`
    # has 4 entries (one prepended 'Did you mean…?' clarification + the
    # original 3); when False, `candidates` retains its 3-entry shape.
    conflict_detected: bool
