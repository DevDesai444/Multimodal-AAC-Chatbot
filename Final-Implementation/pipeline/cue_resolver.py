"""Cue → constraint resolver. Reads <folder>/profile.json's `cue_calibration`.

Phase 1 cue label vocabulary (closed set, lives in pipeline.config.CUE_LABELS):
    thumbs_up, thumbs_down, head_nod_neg, smile, head_shake, frown, neutral

Post-pivot (Plan 02-03 — D-15..D-18):
    - DEFAULT_CUE_CALIBRATION is the single in-code source of truth for what
      each of the 5 cues maps to when a folder has no profile.json (D-15).
    - resolve_cue performs a STRICT PER-CUE MERGE (D-16): folder-supplied
      value wins when present; otherwise DEFAULT_CUE_CALIBRATION; otherwise
      the literal "no constraint". Missing keys silently fall back — never
      crash on a partial profile.
    - profile.json is fully optional (D-17). resolve_cue({}, cue) returns the
      DEFAULT_CUE_CALIBRATION entry without raising.
    - The implementation is one expression (D-18):
          profile.get("cue_calibration", {}).get(
              cue, DEFAULT_CUE_CALIBRATION.get(cue, "no constraint")
          )

REQ-IDs: CUE-04 (consumer-side cue → constraint mapping).
"""
from typing import Any

# Single in-code source of truth for default cue → constraint mappings (D-15).
# Keys MUST be a subset of pipeline.config.CUE_LABELS — verified by tests.
DEFAULT_CUE_CALIBRATION: dict[str, str] = {
    "thumbs_up":    "affirmative — confirm and continue",
    "thumbs_down":  "strong disagreement — push back firmly but stay respectful",
    "head_shake":   "negative — disagree gently",
    "head_nod_neg": "negative — acknowledge and pivot",
    "smile":        "positive — warm tone",
    "frown":        "negative — disagree firmly, mirror the displeasure",
    "neutral":      "no constraint",
}

# Final-fallback string returned when neither folder profile nor
# DEFAULT_CUE_CALIBRATION knows the cue (e.g. an unknown cue label leaked
# from a misconfigured perception module). Kept as a module constant so
# Streamlit/other consumers can pin against the same string.
NO_CONSTRAINT = "no constraint"

# Backward-compat alias kept because some legacy call-sites may still import
# DEFAULT_CONSTRAINT. New code should use NO_CONSTRAINT.
DEFAULT_CONSTRAINT = NO_CONSTRAINT


def resolve_cue(profile: dict[str, Any], cue_event: str | None) -> str:
    """Map a cue label to its stylistic-constraint string for the prompt composer.

    D-16 strict per-cue merge:
        1. If cue_event is falsy (None / "") → NO_CONSTRAINT.
        2. Otherwise: folder profile's cue_calibration value if present;
           else DEFAULT_CUE_CALIBRATION value if present;
           else NO_CONSTRAINT.

    Never raises on a partial / empty profile (D-17).
    """
    if not cue_event:
        return NO_CONSTRAINT
    cal = profile.get("cue_calibration") or {}
    return cal.get(cue_event, DEFAULT_CUE_CALIBRATION.get(cue_event, NO_CONSTRAINT))
