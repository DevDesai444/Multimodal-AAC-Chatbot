"""Pure-Python finger-state rules for MediaPipe hand landmarks.

Implements CUE-01 from .planning/REQUIREMENTS.md:
    Classify a single hand-landmark snapshot into one of
    {"thumbs_up", "thumbs_down", None} via deterministic rules
    over MediaPipe Hands index ordering.

Source of truth for thresholds: .planning/phases/02-multimodal-streamlit-demo/
02-CONTEXT.md `<decisions>` "Gesture classification".

Landmark indices (MediaPipe Hands convention, 0-20):
    4  = thumb tip,    3 = thumb IP
    8  = index tip,    6 = index PIP
    12 = middle tip,  10 = middle PIP
    16 = ring tip,    14 = ring PIP
    20 = pinky tip,   18 = pinky PIP

Each landmark is a dict {"x": float, "y": float, "z": float} with y
increasing downward (MediaPipe normalised coords). A finger is
considered "curled" when its tip y > pip y (tip below the joint).

Inputs are plain dicts so the unit test never imports mediapipe.
"""
from __future__ import annotations

from typing import Optional

THUMBS_UP = "thumbs_up"
THUMBS_DOWN = "thumbs_down"

# Landmark indices we care about (MediaPipe Hands ordering)
_THUMB_TIP = 4
_THUMB_IP = 3
_INDEX_TIP, _INDEX_PIP = 8, 6
_MIDDLE_TIP, _MIDDLE_PIP = 12, 10
_RING_TIP, _RING_PIP = 16, 14
_PINKY_TIP, _PINKY_PIP = 20, 18

_CURLED_PAIRS = (
    (_INDEX_TIP, _INDEX_PIP),
    (_MIDDLE_TIP, _MIDDLE_PIP),
    (_RING_TIP, _RING_PIP),
    (_PINKY_TIP, _PINKY_PIP),
)


def _y(landmarks: dict[int, dict[str, float]], idx: int) -> Optional[float]:
    lm = landmarks.get(idx)
    if not isinstance(lm, dict):
        return None
    return lm.get("y")


def _all_other_fingers_curled(landmarks: dict[int, dict[str, float]]) -> bool:
    for tip_idx, pip_idx in _CURLED_PAIRS:
        tip_y = _y(landmarks, tip_idx)
        pip_y = _y(landmarks, pip_idx)
        if tip_y is None or pip_y is None:
            return False
        # Tip BELOW pip on screen ⇒ curled (MediaPipe y grows downward)
        if not (tip_y > pip_y):
            return False
    return True


def classify_hand(landmarks: Optional[dict[int, dict[str, float]]]) -> Optional[str]:
    """Return 'thumbs_up', 'thumbs_down', or None.

    Args:
        landmarks: dict mapping MediaPipe hand-landmark index (0-20) to
            {"x", "y", "z"} dicts in normalised image coords. None or
            empty dict ⇒ no hand detected ⇒ return None.

    Returns:
        'thumbs_up' if thumb pointing up AND remaining four fingers
        curled. 'thumbs_down' if thumb pointing down AND remaining four
        curled. None otherwise (open palm, peace sign, partial hand).
    """
    if not landmarks:
        return None

    thumb_tip_y = _y(landmarks, _THUMB_TIP)
    thumb_ip_y = _y(landmarks, _THUMB_IP)
    if thumb_tip_y is None or thumb_ip_y is None:
        return None

    if not _all_other_fingers_curled(landmarks):
        return None

    if thumb_tip_y < thumb_ip_y:
        return THUMBS_UP
    if thumb_tip_y > thumb_ip_y:
        return THUMBS_DOWN
    return None
