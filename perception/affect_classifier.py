"""Pure-Python mouth/pitch/yaw rules for MediaPipe FaceMesh landmarks.

Implements CUE-02 from .planning/REQUIREMENTS.md:
    smile        : mouth-corner uplift heuristic (distance shrink vs
                   first-second baseline >= SMILE_UPLIFT_PCT)
    frown        : mouth-corner downturn heuristic (distance grow vs
                   first-second baseline >= FROWN_DROP_PCT) — geometric
                   inverse of smile, used as a face-based disagreement cue
    head_shake   : >= HEAD_SHAKE_FLIPS yaw sign-flips of magnitude
                   >= HEAD_SHAKE_YAW_DEG within HEAD_SHAKE_WINDOW_MS
    head_nod_neg : >= HEAD_NOD_FLIPS pitch sign-flips of magnitude
                   >= HEAD_NOD_PITCH_DEG within HEAD_NOD_WINDOW_MS

Pure-Python; no numpy / mediapipe import. The state-holding class
shape mirrors pipeline.bucket_priors.BucketPriors (private dict
state + small public surface). Source of truth: 02-CONTEXT.md
`<decisions>` "Affect classification".

Input format (synthetic in tests, real-time in mediapipe_pipeline):
    landmarks = {
        "mouth_corner_left": (x, y),     # FaceMesh idx 61
        "mouth_corner_right": (x, y),    # FaceMesh idx 291
        "eye_left": (x, y),              # FaceMesh idx 33
        "eye_right": (x, y),             # FaceMesh idx 263
        "yaw_deg": float,                # signed yaw, +right / -left
        "pitch_deg": float,              # signed pitch, +up / -down
    }

Priority order on multi-trigger ties: head_shake > frown > head_nod_neg > smile.
"""
from __future__ import annotations

import math
from collections import deque
from typing import Any, Optional

from perception import config

SMILE = "smile"
FROWN = "frown"
HEAD_SHAKE = "head_shake"
HEAD_NOD_NEG = "head_nod_neg"

_REQUIRED_KEYS = (
    "mouth_corner_left",
    "mouth_corner_right",
    "eye_left",
    "eye_right",
    "yaw_deg",
    "pitch_deg",
)


def _euclid(p: tuple[float, float], q: tuple[float, float]) -> float:
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _mouth_to_eye_distance(lm: dict[str, Any]) -> float:
    """Average Euclidean distance from each mouth corner to its same-side eye."""
    d_left = _euclid(lm["mouth_corner_left"], lm["eye_left"])
    d_right = _euclid(lm["mouth_corner_right"], lm["eye_right"])
    return (d_left + d_right) / 2.0


class AffectClassifier:
    """Stateful affect classifier over a rolling window of FaceMesh frames.

    Holds:
        _baseline_dist: average mouth-to-eye distance across the
            first SMILE_BASELINE_WINDOW_S seconds of frames. Set
            once after the baseline window expires; not recomputed.
        _baseline_samples: list of (ts_s, dist) collected during
            the baseline window.
        _yaw_history / _pitch_history: rolling deques of (ts_ms, deg)
            used for sign-flip detection.
        _start_ts_s: timestamp of the first frame seen (s).
    """

    def __init__(self) -> None:
        self._baseline_dist: Optional[float] = None
        self._baseline_samples: list[tuple[float, float]] = []
        self._yaw_history: deque[tuple[int, float]] = deque(maxlen=64)
        self._pitch_history: deque[tuple[int, float]] = deque(maxlen=64)
        self._start_ts_s: Optional[float] = None

    # -- public --

    def update(self, landmarks: dict[str, Any], ts_ms: int) -> Optional[str]:
        """Feed one frame of FaceMesh-derived landmarks; return label or None.

        Args:
            landmarks: see module docstring for required keys.
            ts_ms: frame timestamp in ms (int(time.time() * 1000)).

        Returns:
            One of {"smile", "frown", "head_shake", "head_nod_neg", None}.
            Priority order on tie: head_shake > frown > head_nod_neg > smile.

        Raises:
            ValueError: malformed landmarks dict (missing required key).
        """
        self._validate(landmarks)

        ts_s = ts_ms / 1000.0
        if self._start_ts_s is None:
            self._start_ts_s = ts_s

        # Baseline collection (no emission during this window)
        elapsed_s = ts_s - self._start_ts_s
        dist = _mouth_to_eye_distance(landmarks)
        if elapsed_s < config.SMILE_BASELINE_WINDOW_S:
            self._baseline_samples.append((ts_s, dist))
            # Still update head history so flips spanning the boundary count
            self._yaw_history.append((ts_ms, float(landmarks["yaw_deg"])))
            self._pitch_history.append((ts_ms, float(landmarks["pitch_deg"])))
            return None

        if self._baseline_dist is None and self._baseline_samples:
            self._baseline_dist = sum(d for _, d in self._baseline_samples) / len(
                self._baseline_samples
            )

        self._yaw_history.append((ts_ms, float(landmarks["yaw_deg"])))
        self._pitch_history.append((ts_ms, float(landmarks["pitch_deg"])))

        # Head shake (yaw) takes priority over nod and smile
        if self._has_sign_flips(
            self._yaw_history,
            ts_ms,
            window_ms=config.HEAD_SHAKE_WINDOW_MS,
            min_flips=config.HEAD_SHAKE_FLIPS,
            min_mag_deg=config.HEAD_SHAKE_YAW_DEG,
        ):
            return HEAD_SHAKE

        if self._has_sign_flips(
            self._pitch_history,
            ts_ms,
            window_ms=config.HEAD_NOD_WINDOW_MS,
            min_flips=config.HEAD_NOD_FLIPS,
            min_mag_deg=config.HEAD_NOD_PITCH_DEG,
        ):
            return HEAD_NOD_NEG

        if self._baseline_dist is not None and self._baseline_dist > 0:
            shrink_pct = (self._baseline_dist - dist) / self._baseline_dist
            # Frown is checked BEFORE smile: a downturn (negative shrink_pct)
            # is a higher-priority disagreement signal than a positive uplift.
            if shrink_pct <= -config.FROWN_DROP_PCT:
                return FROWN
            if shrink_pct >= config.SMILE_UPLIFT_PCT:
                return SMILE

        return None

    # -- internal --

    @staticmethod
    def _validate(landmarks: Any) -> None:
        if not isinstance(landmarks, dict):
            raise ValueError(
                f"affect_classifier: landmarks must be a dict, got {type(landmarks).__name__}"
            )
        missing = [k for k in _REQUIRED_KEYS if k not in landmarks]
        if missing:
            raise ValueError(
                f"affect_classifier: malformed landmarks; missing keys {missing}. "
                f"Expected {list(_REQUIRED_KEYS)}"
            )

    @staticmethod
    def _has_sign_flips(
        history: "deque[tuple[int, float]]",
        now_ms: int,
        window_ms: int,
        min_flips: int,
        min_mag_deg: float,
    ) -> bool:
        """Count sign flips in the last `window_ms` ms whose individual peak
        magnitudes BOTH exceed `min_mag_deg`.

        02-CONTEXT.md `<decisions>` "Affect classification" specifies
        "magnitude > 8°" per flip — i.e. each yaw extremum on either side
        of the zero-crossing must exceed the threshold. A swing between
        ±5° (peak-to-peak diff = 10°) must NOT count, because neither
        peak exceeds 8°. We therefore gate on `abs(v_a) >= min_mag_deg
        AND abs(v_b) >= min_mag_deg`, not on `abs(v_a - v_b)`.
        """
        recent = [(t, v) for (t, v) in history if now_ms - t <= window_ms]
        if len(recent) < 2:
            return False
        flips = 0
        for (t_a, v_a), (t_b, v_b) in zip(recent, recent[1:]):
            if v_a == 0 or v_b == 0:
                continue
            same_sign = (v_a > 0) == (v_b > 0)
            if same_sign:
                continue
            if abs(v_a) >= min_mag_deg and abs(v_b) >= min_mag_deg:
                flips += 1
            if flips >= min_flips:
                return True
        return False
