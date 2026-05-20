"""Phase 1 AAC pipeline package."""
from pipeline.types import RespondResult, EvidenceItem, IntentClass

__all__ = ["respond", "RespondResult", "EvidenceItem", "IntentClass"]


def respond(persona_id: str, query: str, cue_event: str, conversation_history=None, **kwargs):
    """Top-level entry point. Forwards all kwargs to orchestrator.respond.

    The kwargs pass-through is critical for BON-02 (session_preferred) and
    BON-04 (user_spoken_intent), which app.py supplies on each submit.
    """
    from pipeline.orchestrator import respond as _respond
    return _respond(persona_id, query, cue_event, conversation_history, **kwargs)
