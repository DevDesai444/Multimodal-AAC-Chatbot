"""Phase 3 BON-03 — gaze classifier unit tests.

Tests cover:
  - BON03_GAZE_REGIONS dict shape (5 keys, BUCKETS order, 4-tuple float values).
  - GAZE_HOLD_MS / GAZE_PRIOR_BUMP / GAZE_DECAY hex-pin constants.
  - classify_gaze() region mapping (centre of each band).
  - classify_gaze() out-of-frame returns None.
  - estimate_gaze_xy() averages iris centers + mirrors x.
  - GazeHoldDetector hold semantics (1.5s threshold + single-fire / cooldown).
  - GazeHoldDetector switching regions resets the timer.
  - GazeHoldDetector None input clears the active hold.

Pure-stdlib + module-under-test only (no numpy/cv2/mediapipe at module level).
"""
from __future__ import annotations


# ---------------------------------------------------------------------------
# Region constant + ordering
# ---------------------------------------------------------------------------
def test_bon03_gaze_regions_shape_and_order():
    """BON03_GAZE_REGIONS is exactly 5 keys in pl_config.BUCKETS order; each
    value is a 4-tuple of floats in [0, 1]."""
    from perception.config import BON03_GAZE_REGIONS
    from pipeline.config import BUCKETS

    assert isinstance(BON03_GAZE_REGIONS, dict)
    assert len(BON03_GAZE_REGIONS) == 5
    assert list(BON03_GAZE_REGIONS.keys()) == BUCKETS
    for bucket, bbox in BON03_GAZE_REGIONS.items():
        assert isinstance(bbox, tuple), f"bbox for {bucket} not a tuple"
        assert len(bbox) == 4, f"bbox for {bucket} not length 4"
        for v in bbox:
            assert isinstance(v, float), f"bbox value for {bucket} not float: {v!r}"
            assert 0.0 <= v <= 1.0, f"bbox value out of [0,1] for {bucket}: {v}"


def test_bon03_gaze_constants_hex_pin():
    """GAZE_HOLD_MS == 1500 (int); GAZE_PRIOR_BUMP == 2.0 (float); GAZE_DECAY == 0.1 (float)."""
    from perception.config import GAZE_DECAY, GAZE_HOLD_MS, GAZE_PRIOR_BUMP

    assert isinstance(GAZE_HOLD_MS, int)
    assert GAZE_HOLD_MS == 1500
    assert isinstance(GAZE_PRIOR_BUMP, float)
    assert GAZE_PRIOR_BUMP == 2.0
    assert isinstance(GAZE_DECAY, float)
    assert GAZE_DECAY == 0.1


# ---------------------------------------------------------------------------
# classify_gaze region mapping
# ---------------------------------------------------------------------------
def test_classify_gaze_centre_of_each_band():
    """classify_gaze hits the centre of each 20%-wide vertical strip and
    returns the corresponding bucket name."""
    from perception.gaze_classifier import classify_gaze

    # Centre of each 20% strip at y=0.5
    assert classify_gaze(0.10, 0.5) == "family"
    assert classify_gaze(0.30, 0.5) == "medical"
    assert classify_gaze(0.50, 0.5) == "daily_routine"
    assert classify_gaze(0.70, 0.5) == "preferences"
    assert classify_gaze(0.90, 0.5) == "social"


def test_classify_gaze_out_of_frame_returns_none():
    """classify_gaze with out-of-[0,1] x or y returns None."""
    from perception.gaze_classifier import classify_gaze

    assert classify_gaze(-0.1, 0.5) is None
    assert classify_gaze(0.5, 1.5) is None
    assert classify_gaze(1.1, 0.5) is None
    assert classify_gaze(0.5, -0.01) is None


# ---------------------------------------------------------------------------
# estimate_gaze_xy averages + mirrors x
# ---------------------------------------------------------------------------
def test_estimate_gaze_xy_averages_and_mirrors():
    """estimate_gaze_xy averages left + right iris centres, then mirrors x:
    inputs (0.40, 0.50) and (0.42, 0.50) → x_avg=0.41 → x_mirrored=0.59; y=0.50.
    """
    from perception.gaze_classifier import estimate_gaze_xy

    pt = estimate_gaze_xy({
        "left_iris_center": (0.40, 0.50),
        "right_iris_center": (0.42, 0.50),
    })
    assert pt is not None
    x, y = pt
    assert abs(x - 0.59) < 1e-9, f"expected x≈0.59, got {x}"
    assert abs(y - 0.50) < 1e-9, f"expected y≈0.50, got {y}"


def test_estimate_gaze_xy_missing_landmark_returns_none():
    """estimate_gaze_xy returns None if either iris landmark is absent."""
    from perception.gaze_classifier import estimate_gaze_xy

    assert estimate_gaze_xy({}) is None
    assert estimate_gaze_xy({"left_iris_center": (0.4, 0.5)}) is None
    assert estimate_gaze_xy({"right_iris_center": (0.4, 0.5)}) is None


# ---------------------------------------------------------------------------
# GazeHoldDetector hold semantics
# ---------------------------------------------------------------------------
def test_gaze_hold_detector_fires_at_threshold():
    """update("family", t=0)→None; update("family", t=1499)→None;
    update("family", t=1500)→"family"; update("family", t=1600)→None (cooldown)."""
    from perception.gaze_classifier import GazeHoldDetector

    det = GazeHoldDetector()
    assert det.update("family", 0) is None
    assert det.update("family", 1499) is None
    assert det.update("family", 1500) == "family"
    # After firing, remaining hold reads should not re-fire (single-fire cooldown).
    assert det.update("family", 1600) is None
    assert det.update("family", 5000) is None


def test_gaze_hold_detector_switching_region_resets_timer():
    """Switching the active bucket restarts the hold timer."""
    from perception.gaze_classifier import GazeHoldDetector

    det = GazeHoldDetector()
    assert det.update("family", 0) is None
    # Switch to medical at t=100
    assert det.update("medical", 100) is None
    # 1500 ms after the switch is t=1600; still not fired
    assert det.update("medical", 1599) is None
    # 1500 ms after the switch (t=1600) — hits threshold
    assert det.update("medical", 1600) == "medical"


def test_gaze_hold_detector_none_clears_active_hold():
    """update(None, ...) (gaze out-of-frame) clears the active hold without firing."""
    from perception.gaze_classifier import GazeHoldDetector

    det = GazeHoldDetector()
    assert det.update("family", 0) is None
    assert det.update("family", 500) is None
    assert det.update(None, 800) is None  # out-of-frame clears hold
    # New family hold should start fresh from t=900, NOT inherit the old timer
    assert det.update("family", 900) is None
    assert det.update("family", 2399) is None  # would have fired at t=1500 if no clear
    assert det.update("family", 2400) == "family"  # 900 + 1500 = 2400
