"""Unit tests for perception.gesture_classifier (CUE-01).

All inputs are synthetic landmark dicts; nothing imports mediapipe or
cv2. Mirrors the pytest convention from tests/test_pipeline_smoke.py
(no `network` marker; runs in default --smoke-offline mode).
"""
from __future__ import annotations

import pytest

from perception.gesture_classifier import (
    THUMBS_DOWN,
    THUMBS_UP,
    classify_hand,
)


def _lm(y_by_idx: dict[int, float]) -> dict[int, dict[str, float]]:
    """Build a landmark dict with only y filled (sufficient for the rules)."""
    return {idx: {"x": 0.5, "y": y, "z": 0.0} for idx, y in y_by_idx.items()}


# In MediaPipe normalised coords, y grows downward.
# Curled = tip y > pip y (tip BELOW pip).
_CURLED_FINGERS = {
    8: 0.6, 6: 0.4,    # index curled
    12: 0.6, 10: 0.4,  # middle curled
    16: 0.6, 14: 0.4,  # ring curled
    20: 0.6, 18: 0.4,  # pinky curled
}
_EXTENDED_FINGERS = {
    8: 0.2, 6: 0.4,    # index extended
    12: 0.2, 10: 0.4,
    16: 0.2, 14: 0.4,
    20: 0.2, 18: 0.4,
}


def test_none_returns_none():
    assert classify_hand(None) is None


def test_empty_dict_returns_none():
    assert classify_hand({}) is None


def test_thumbs_up_classified():
    # thumb tip ABOVE thumb IP (lower y) ⇒ thumb up; other fingers curled
    landmarks = _lm({4: 0.1, 3: 0.3, **_CURLED_FINGERS})
    assert classify_hand(landmarks) == THUMBS_UP


def test_thumbs_down_classified():
    # thumb tip BELOW thumb IP (higher y) ⇒ thumb down; other fingers curled
    landmarks = _lm({4: 0.5, 3: 0.3, **_CURLED_FINGERS})
    assert classify_hand(landmarks) == THUMBS_DOWN


def test_open_palm_returns_none():
    # All five fingers extended ⇒ neither thumbs_up nor thumbs_down
    landmarks = _lm({4: 0.1, 3: 0.3, **_EXTENDED_FINGERS})
    assert classify_hand(landmarks) is None


def test_peace_sign_returns_none():
    # Index + middle extended; ring + pinky curled
    landmarks = _lm({
        4: 0.5, 3: 0.3,        # thumb tucked
        8: 0.2, 6: 0.4,        # index extended
        12: 0.2, 10: 0.4,      # middle extended
        16: 0.6, 14: 0.4,      # ring curled
        20: 0.6, 18: 0.4,      # pinky curled
    })
    assert classify_hand(landmarks) is None


def test_partial_landmarks_returns_none():
    # Missing thumb data
    landmarks = _lm(_CURLED_FINGERS)
    assert classify_hand(landmarks) is None


@pytest.mark.parametrize(
    "thumb_tip_y,thumb_ip_y,expected",
    [
        (0.10, 0.30, THUMBS_UP),     # clearly up
        (0.50, 0.30, THUMBS_DOWN),   # clearly down
        (0.30, 0.30, None),          # exactly equal ⇒ ambiguous
    ],
)
def test_thumb_orientation_table(thumb_tip_y, thumb_ip_y, expected):
    landmarks = _lm({4: thumb_tip_y, 3: thumb_ip_y, **_CURLED_FINGERS})
    assert classify_hand(landmarks) == expected
