"""CueStream.is_healthy() lifecycle test (Plan 02-08; D-21).

Validates the stream-health flag without importing cv2/mediapipe.
Uses SIMULATED mode + the existing _check_no_cv_stack_loaded()
regression assertion from tests/test_cuestream_simulated.py.

REQ-IDs: CUE-04 (cue producer-side fallback) + post-pivot stall recovery.
"""
from __future__ import annotations

import sys
import threading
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


def test_live_health_uses_frame_activity_not_recent_cue():
    """LIVE mode should stay healthy while frames keep arriving, even with no cue event."""
    from perception.mediapipe_pipeline import CueStream

    class _AliveThread:
        def is_alive(self) -> bool:
            return True

    cs = CueStream.__new__(CueStream)
    cs.mode = "LIVE"
    cs._thread = _AliveThread()
    cs._latest_lock = threading.Lock()
    now_ms = int(time.time() * 1000)
    cs._start_ts_ms = now_ms - 5000
    cs._last_activity_ts_ms = now_ms
    assert cs.is_healthy() is True


def test_lazy_import_discipline_after_health_tests():
    """These health tests must not import the cv stack."""
    _check_no_cv_stack_loaded()
