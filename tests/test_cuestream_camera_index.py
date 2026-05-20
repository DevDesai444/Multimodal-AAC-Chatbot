"""CueStream camera_index kwarg test (Plan 02-08; D-19 perception side).

Validates the new camera_index keyword-only argument:
  - default fallback to config.WEBCAM_INDEX when omitted
  - storage on self._camera_index regardless of mode
  - SIMULATED mode is unaffected by the value
  - LIVE-error path under the existing _FORCE_LIVE_UNAVAILABLE_FOR_TESTS
    test hook still surfaces the canonical RuntimeError
  - keyword-only enforcement (positional 3rd arg raises TypeError)

REQ-IDs: CUE-04 / CUE-06 regression (existing perception layer untouched).
"""
from __future__ import annotations

import sys

import pytest


def _check_no_cv_stack_loaded() -> None:
    assert "cv2" not in sys.modules
    assert "mediapipe" not in sys.modules


def test_default_camera_index_falls_back_to_config():
    _check_no_cv_stack_loaded()
    from perception import config
    from perception.mediapipe_pipeline import CueStream
    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01")
    assert cs._camera_index == config.WEBCAM_INDEX
    assert cs._camera_index == 0  # config.WEBCAM_INDEX seeded as 0


def test_explicit_camera_index_stored_on_simulated():
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream
    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01", camera_index=2)
    assert cs._camera_index == 2


def test_camera_index_is_keyword_only():
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream
    with pytest.raises(TypeError):
        # Third positional arg is rejected — camera_index requires kwarg form.
        CueStream("SIMULATED", "aac_user_01", 3)  # noqa  type: ignore


def test_simulated_mode_ignores_camera_index_value():
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream
    # SIMULATED never opens a camera; even an absurd index must not raise.
    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01", camera_index=99)
    assert cs._camera_index == 99


def test_live_error_path_under_test_hook_still_fires():
    _check_no_cv_stack_loaded()
    import perception.mediapipe_pipeline as mp_mod
    mp_mod._FORCE_LIVE_UNAVAILABLE_FOR_TESTS = True
    try:
        with pytest.raises(RuntimeError) as exc_info:
            mp_mod.CueStream(mode="LIVE", persona_id="aac_user_01", camera_index=7)
        assert "MediaPipe live mode unavailable" in str(exc_info.value)
    finally:
        mp_mod._FORCE_LIVE_UNAVAILABLE_FOR_TESTS = False
    # cv2/mediapipe MUST remain unloaded — the test hook short-circuits before any heavy import.
    _check_no_cv_stack_loaded()


def test_lazy_import_discipline_after_camera_index_tests():
    _check_no_cv_stack_loaded()
