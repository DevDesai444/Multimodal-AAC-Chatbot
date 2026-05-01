"""Cue → constraint resolver. Reads persona profile['cue_calibration'].

Phase 1 stub cue labels (from CONTEXT.md `<specifics>`):
    thumbs_up, head_nod_neg, smile, head_shake, neutral

Unknown cue labels (or cue=None / cue='') return 'no additional constraint' so
the prompt composer can slot in a benign string without leaking 'unknown cue'
language into the system message.
"""
from typing import Any

DEFAULT_CONSTRAINT = "no additional constraint"


def resolve_cue(profile: dict[str, Any], cue_event: str | None) -> str:
    if not cue_event:
        return DEFAULT_CONSTRAINT
    cal = profile.get("cue_calibration") or {}
    return cal.get(cue_event, DEFAULT_CONSTRAINT)
