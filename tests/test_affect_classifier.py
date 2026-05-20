"""Unit tests for perception.affect_classifier (CUE-02).

Synthetic FaceMesh-derived landmark dicts only — no mediapipe import.
"""
from __future__ import annotations

import pytest

from perception.affect_classifier import (
    HEAD_NOD_NEG,
    HEAD_SHAKE,
    SMILE,
    AffectClassifier,
)


def _lm(
    mouth_to_eye_dist: float,
    yaw_deg: float = 0.0,
    pitch_deg: float = 0.0,
) -> dict:
    # Place eyes at (0.4, 0.3) and (0.6, 0.3); place mouth corners directly
    # below at the requested distance.
    return {
        "eye_left": (0.4, 0.3),
        "eye_right": (0.6, 0.3),
        "mouth_corner_left": (0.4, 0.3 + mouth_to_eye_dist),
        "mouth_corner_right": (0.6, 0.3 + mouth_to_eye_dist),
        "yaw_deg": yaw_deg,
        "pitch_deg": pitch_deg,
    }


@pytest.fixture
def affect():
    return AffectClassifier()


def test_baseline_window_emits_none(affect):
    # First 1 s of frames at 10 Hz: 0..900 ms ⇒ all None
    for ts in range(0, 1000, 100):
        assert affect.update(_lm(0.20), ts) is None


def test_neutral_after_baseline_emits_none(affect):
    # Fill baseline (1 s)
    for ts in range(0, 1100, 100):
        affect.update(_lm(0.20), ts)
    # Same distance, same neutral pose ⇒ None
    assert affect.update(_lm(0.20), 1100) is None


def test_smile_detected_after_baseline(affect):
    # Baseline 1 s @ dist=0.20
    for ts in range(0, 1100, 100):
        affect.update(_lm(0.20), ts)
    # Now mouth uplift shrinks distance by 5% (> 4% threshold) ⇒ smile
    assert affect.update(_lm(0.20 * 0.95), 1200) == SMILE


def test_smile_below_threshold_returns_none(affect):
    for ts in range(0, 1100, 100):
        affect.update(_lm(0.20), ts)
    # Only 2% shrink — below 4% threshold
    assert affect.update(_lm(0.20 * 0.98), 1200) is None


def test_head_shake_detected(affect):
    # Pre-fill baseline first so we are out of the no-emit window
    for ts in range(0, 1100, 100):
        affect.update(_lm(0.20, yaw_deg=0.0), ts)
    # Now feed yaw oscillation: +10°, -10°, +10° within 1.5 s ⇒ 2 flips
    result = None
    for i, yaw in enumerate([10.0, -10.0, 10.0]):
        result = affect.update(_lm(0.20, yaw_deg=yaw), 1100 + i * 200) or result
    assert result == HEAD_SHAKE


def test_head_nod_detected(affect):
    for ts in range(0, 1100, 100):
        affect.update(_lm(0.20, pitch_deg=0.0), ts)
    result = None
    for i, pitch in enumerate([8.0, -8.0, 8.0]):
        result = affect.update(_lm(0.20, pitch_deg=pitch), 1100 + i * 200) or result
    assert result == HEAD_NOD_NEG


def test_small_head_movements_do_not_trigger(affect):
    # 5° yaw is below 8° head-shake threshold
    for ts in range(0, 1100, 100):
        affect.update(_lm(0.20), ts)
    result = None
    for i, yaw in enumerate([5.0, -5.0, 5.0]):
        result = affect.update(_lm(0.20, yaw_deg=yaw), 1100 + i * 200) or result
    assert result is None


def test_malformed_landmarks_raise(affect):
    with pytest.raises(ValueError, match="malformed landmarks"):
        affect.update({"yaw_deg": 0.0}, 0)


def test_non_dict_landmarks_raise(affect):
    with pytest.raises(ValueError, match="must be a dict"):
        affect.update("not a dict", 0)
