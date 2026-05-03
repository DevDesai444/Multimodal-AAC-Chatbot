"""CueStream.is_healthy() lifecycle test (Plan 02-08; D-21).

Validates the stream-health flag without importing cv2/mediapipe.
Uses SIMULATED mode + the existing _check_no_cv_stack_loaded()
regression assertion from tests/test_cuestream_simulated.py.

REQ-IDs: CUE-04 (cue producer-side fallback) + post-pivot stall recovery.
"""
from __future__ import annotations

import sys
import time

import pytest


def _check_no_cv_stack_loaded() -> None:
    assert "cv2" not in sys.modules, "cv2 leaked into sys.modules"
    assert "mediapipe" not in sys.modules, "mediapipe leaked into sys.modules"


def test_is_healthy_false_before_start():
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream
    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01")
    assert cs.is_healthy() is False


def test_is_healthy_true_during_startup_grace():
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream
    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01")
    cs.start()
    try:
        # Within the startup grace window even if no event has fired yet
        assert cs.is_healthy() is True
    finally:
        cs.stop(timeout_s=1.0)


def test_is_healthy_true_after_first_event_fires():
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream
    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01")
    cs.start()
    try:
        deadline = time.time() + 2.0
        while time.time() < deadline and not cs.has_fired():
            time.sleep(0.05)
        assert cs.has_fired() is True
        assert cs.is_healthy() is True
    finally:
        cs.stop(timeout_s=1.0)


def test_is_healthy_false_after_stop():
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream
    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01")
    cs.start()
    time.sleep(0.05)
    cs.stop(timeout_s=1.0)
    assert cs.is_healthy() is False


def test_lazy_import_discipline_after_health_tests():
    """All four tests above used SIMULATED mode; cv2/mediapipe must remain unloaded."""
    _check_no_cv_stack_loaded()
