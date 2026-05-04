"""BON-03: Gaze classifier — map iris-landmark gaze point to bucket region.

Pure-Python module (stdlib only at import). cv2 / mediapipe / numpy stay out
of sys.modules so this module satisfies the lazy-import discipline. It only
consumes already-extracted iris landmark coordinates as plain (x, y) tuples.

Public API:
    estimate_gaze_xy(landmarks: dict) -> Optional[tuple[float, float]]
    classify_gaze(x: float, y: float) -> Optional[str]
    GazeHoldDetector.update(bucket: Optional[str], ts_ms: int) -> Optional[str]

Maps a normalized (x, y) point to one of 5 bucket regions defined in
perception.config.BON03_GAZE_REGIONS (5 vertical strips in pl_config.BUCKETS
order). When the user holds gaze on the same region for ≥ GAZE_HOLD_MS
(1500 ms), GazeHoldDetector.update fires once with the bucket name; subsequent
calls in the same hold are suppressed (single-fire cooldown).
"""
from __future__ import annotations

from typing import Optional

from perception import config


def estimate_gaze_xy(landmarks: dict) -> Optional[tuple[float, float]]:
    """Average left + right iris centres, mirror x (webcam mirror), return (x, y).

    Args:
        landmarks: dict with keys 'left_iris_center' and 'right_iris_center',
            each a (x, y) tuple of normalized floats in [0, 1].

    Returns:
        (x_mirrored, y_avg) in [0, 1]^2, or None if either landmark is missing
        or the resulting point falls outside the unit square.

    Mirroring: webcam frames are typically left-right mirrored vs the screen
    layout (so a user gazing screen-right corresponds to a frame-left iris
    position). We mirror x via `1 - x_avg` so that x in the returned point
    aligns with the page-coordinate region bboxes in BON03_GAZE_REGIONS.
    """
    left = landmarks.get("left_iris_center")
    right = landmarks.get("right_iris_center")
    if left is None or right is None:
        return None
    lx, ly = left
    rx, ry = right
    x_avg = (lx + rx) / 2.0
    y_avg = (ly + ry) / 2.0
    # Mirror x because webcam frames are typically mirrored vs the screen
    # (so the user gazing screen-right corresponds to frame-left iris).
    x_mirrored = 1.0 - x_avg
    if not (0.0 <= x_mirrored <= 1.0) or not (0.0 <= y_avg <= 1.0):
        return None
    return (x_mirrored, y_avg)


def classify_gaze(x: float, y: float) -> Optional[str]:
    """Map (x, y) in [0,1]^2 to a bucket name or None if out of any region.

    Iterates BON03_GAZE_REGIONS in dict-insertion order (which matches
    pipeline.config.BUCKETS). Returns the FIRST region whose bbox contains
    the point.
    """
    if not (0.0 <= x <= 1.0) or not (0.0 <= y <= 1.0):
        return None
    for bucket, (xmin, ymin, xmax, ymax) in config.BON03_GAZE_REGIONS.items():
        if xmin <= x <= xmax and ymin <= y <= ymax:
            return bucket
    return None


class GazeHoldDetector:
    """Track sustained gaze: emit bucket name when held ≥ GAZE_HOLD_MS in same region.

    State machine per (bucket, ts_ms) sample:
        - bucket=None (out-of-frame): clear active hold; no fire.
        - bucket changes vs last sample: restart hold timer at ts_ms; no fire.
        - bucket same as last + (ts_ms - hold_start) >= GAZE_HOLD_MS: fire ONCE
          (return bucket name) and enter cooldown until the bucket changes.
        - bucket same + still in cooldown: no fire.
    """

    def __init__(self) -> None:
        self._active_bucket: Optional[str] = None
        self._hold_start_ms: Optional[int] = None
        self._fired_for_current_hold: bool = False

    def update(self, bucket: Optional[str], ts_ms: int) -> Optional[str]:
        """Feed one (bucket | None, ts_ms) sample. Returns bucket name on first
        fire of a sustained hold; None otherwise (including subsequent samples
        in the same hold after the fire — single-fire cooldown).
        """
        if bucket is None:
            self._active_bucket = None
            self._hold_start_ms = None
            self._fired_for_current_hold = False
            return None
        if bucket != self._active_bucket:
            self._active_bucket = bucket
            self._hold_start_ms = ts_ms
            self._fired_for_current_hold = False
            return None
        # Same bucket as last sample
        if self._fired_for_current_hold:
            return None
        if self._hold_start_ms is None:
            self._hold_start_ms = ts_ms
            return None
        if (ts_ms - self._hold_start_ms) >= config.GAZE_HOLD_MS:
            self._fired_for_current_hold = True
            return bucket
        return None

    def reset(self) -> None:
        """Reset all internal state — used by tests and by stream restart."""
        self._active_bucket = None
        self._hold_start_ms = None
        self._fired_for_current_hold = False
