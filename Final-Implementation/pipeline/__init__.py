"""Phase 1 AAC pipeline package."""
from pipeline.types import RespondResult, EvidenceItem, IntentClass

__all__ = ["respond", "RespondResult", "EvidenceItem", "IntentClass"]


def respond(persona_id: str, query: str, cue_event: str, conversation_history=None):
    """Top-level entry point. Implementation wired in Plan 05 (orchestrator)."""
    from pipeline.orchestrator import respond as _respond
    return _respond(persona_id, query, cue_event, conversation_history)
