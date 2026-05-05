"""BON-04: Structured-conflict resolver (whisper-FREE fail-safe).

Per .planning/phases/03-bonus-features/03-CONTEXT.md, we ship the
structured-conflict UI ONLY — no whisper-tiny, no microphone capture,
no openai-whisper / ffmpeg dependency. The user-spoken-intent comes
from the 'I said yes' / 'I said no' button pair in app.py rather than
from an audio transcript.

Public API:
    detect_conflict(user_spoken_intent, cue_label) -> bool
    prepend_clarification_candidate(candidates, conflict_detected, cue_label) -> list[str]

Design constraints:
- Pure-stdlib module (no third-party imports). Adds zero runtime
  dependencies and stays out of every lazy-import-discipline gate.
- Tolerates None / unknown values across both args. detect_conflict
  returns False on any unrecognized input — never raises — so the
  orchestrator's call site does not need a guard around the call.

Disagreement matrix (returned by detect_conflict as True):

    spoken=yes + cue in {head_shake, thumbs_down, head_nod_neg, frown} -> True
    spoken=no  + cue in {thumbs_up, smile}                              -> True
    anything else (incl. neutral cue / None spoken / unknown)           -> False
"""
from __future__ import annotations

from typing import Optional


# Categorisation aligned with pipeline.config.CUE_LABELS. "neutral" is
# intentionally excluded from BOTH sets — a neutral cue can never produce
# a conflict because there is no positive/negative leaning to disagree with.
CUE_POSITIVE = frozenset(["thumbs_up", "smile"])
CUE_NEGATIVE = frozenset(["thumbs_down", "head_shake", "head_nod_neg", "frown"])

SPOKEN_YES = "yes"
SPOKEN_NO = "no"
SPOKEN_VALID = frozenset([SPOKEN_YES, SPOKEN_NO])


def detect_conflict(
    user_spoken_intent: Optional[str],
    cue_label: Optional[str],
) -> bool:
    """Return True iff user_spoken_intent contradicts the active cue.

    Disagreement matrix:
        spoken=yes + cue in CUE_NEGATIVE  -> True
        spoken=no  + cue in CUE_POSITIVE  -> True
        anything else                     -> False

    Tolerates None / unknown values: returns False when spoken is None,
    when spoken is not in {"yes", "no"} (case-insensitive), or when
    cue_label is None / "neutral" / any string outside the positive +
    negative cue sets (e.g. "gaze_hit:family" from PLAN 03-03 — those
    do not encode a positive/negative leaning, so no conflict possible).
    """
    if user_spoken_intent is None or cue_label is None:
        return False
    spoken = user_spoken_intent.strip().lower()
    if spoken not in SPOKEN_VALID:
        return False
    if spoken == SPOKEN_YES and cue_label in CUE_NEGATIVE:
        return True
    if spoken == SPOKEN_NO and cue_label in CUE_POSITIVE:
        return True
    return False


def prepend_clarification_candidate(
    candidates: list[str],
    conflict_detected: bool,
    cue_label: Optional[str],  # noqa: ARG001 — reserved for future cue-aware copy
) -> list[str]:
    """Return candidates with a 'Did you mean…?' clarification prepended on conflict.

    When conflict_detected is False, returns candidates unchanged.
    When True, prepends ONE candidate of the form:
        'Did you mean: "<existing top candidate>"?'

    This phrasing surfaces the disagreement to the partner without forcing
    a model re-call; the partner can pick this clarification candidate to
    reset the gesture/spoken signal pair.

    The cue_label arg is reserved (future enhancement: cue-aware copy such
    as "Did you mean to disagree?" when the cue says no but the mouth said
    yes). The 22 BON-04 tests pin the current minimal behaviour.
    """
    if not conflict_detected:
        return candidates
    if not candidates:
        # Edge case: no existing candidates to quote. Provide a minimal stub
        # so the candidate row still surfaces SOMETHING flagged as a conflict.
        return ['Did you mean: (no alternative response generated)?']
    top = candidates[0]
    # Trim + truncate to 200 chars so the clarification card stays visually
    # compact in the candidate row (per app.py _render_candidates layout).
    snippet = top.strip()
    if len(snippet) > 200:
        snippet = snippet[:197] + "..."
    clarification = f'Did you mean: "{snippet}"?'
    return [clarification, *candidates]
