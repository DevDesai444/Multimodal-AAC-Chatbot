"""Plan 02-03 lifecycle test for perception.mediapipe_pipeline.CueStream.

Validates the SIMULATED-mode lifecycle (construct -> start -> first
event fires within 2 s -> latest_cue is non-neutral -> stop joins
cleanly) AND the LIVE-mode RuntimeError surface, both without
importing cv2 or mediapipe at any point.

REQ-IDs validated by this file:
  CUE-04: producer-side 'neutral' fallback when no cue has fired
  CUE-06: 2-second freshness window override to 'neutral'

The LIVE-mode RuntimeError path is exercised via the
_FORCE_LIVE_UNAVAILABLE_FOR_TESTS module-level flag in
perception.mediapipe_pipeline -- a unit-test hook that mirrors the
canonical missing-deps error without requiring cv2/mediapipe to be
absent on the runner.

No `network` marker: this test uses synthetic data only and does not
touch Groq / cv2 / mediapipe.
"""
from __future__ import annotations

import sys
import time

import pytest


def _check_no_cv_stack_loaded() -> None:
    """Hard rule: cv2 / mediapipe must not be in sys.modules at any
    point during this test file.
    """
    assert "cv2" not in sys.modules, (
        "cv2 leaked into sys.modules; mediapipe_pipeline must defer "
        "the cv2 import to the LIVE-mode runtime path only."
    )
    assert "mediapipe" not in sys.modules, (
        "mediapipe leaked into sys.modules; mediapipe_pipeline must "
        "defer the mediapipe import to the LIVE-mode runtime path only."
    )


def test_simulated_lifecycle_full_cycle():
    """Construct -> start -> wait <= 2 s -> has_fired -> non-neutral
    label -> stop -> thread joined. Must complete without importing
    cv2 / mediapipe.
    """
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream

    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01")
    assert cs.has_fired() is False, "has_fired() must be False before start"
    label_before, age_before = cs.latest_cue()
    assert label_before == "neutral"
    assert age_before == 0.0

    cs.start()
    try:
        # First event should fire within ~SIMULATED_INTERVAL_S = 1.5 s.
        # Allow a small safety margin -- 2 s is the spec ceiling.
        deadline = time.time() + 2.0
        while time.time() < deadline:
            if cs.has_fired():
                break
            time.sleep(0.05)
        assert cs.has_fired() is True, (
            "SIMULATED loop must fire >=1 event within 2 s of start()"
        )
        label, age = cs.latest_cue()
        assert isinstance(label, str)
        assert isinstance(age, float)
        # The very first event in the canonical sequence is 'thumbs_up'.
        # debounce should not collapse a single emission, so the first
        # latest_cue read after has_fired() must NOT be 'neutral'.
        assert label != "neutral", (
            f"First simulated event should not be 'neutral'; got {label!r}"
        )
    finally:
        cs.stop(timeout_s=1.0)

    # Producer thread must have joined.
    assert cs._thread is None, "stop() must clear self._thread"

    _check_no_cv_stack_loaded()


def test_simulated_latest_cue_returns_neutral_before_any_event():
    """has_fired False -> latest_cue returns ('neutral', 0.0) per CUE-04
    producer-side fallback contract.
    """
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream

    cs = CueStream(mode="SIMULATED", persona_id="aac_user_02")
    assert cs.has_fired() is False
    label, age = cs.latest_cue()
    assert label == "neutral"
    assert age == 0.0


def test_simulated_freshness_window_overrides_to_neutral():
    """CUE-06: when the most recent event is older than CUE_FRESHNESS_MS,
    latest_cue() must return ('neutral', age_seconds) where age is the
    actual age (not zero).
    """
    _check_no_cv_stack_loaded()
    from perception import config
    from perception.mediapipe_pipeline import CueStream
    from perception.types import CueEvent

    cs = CueStream(mode="SIMULATED", persona_id="aac_user_03")

    # Synthesise a stale event by injecting it directly via the
    # documented internal cache. This is the deterministic way to
    # exercise the freshness branch without sleeping for >2 s.
    stale_ts_ms = int(time.time() * 1000) - (config.CUE_FRESHNESS_MS + 500)
    cs._enqueue(CueEvent(label="thumbs_up", ts_ms=stale_ts_ms))

    label, age = cs.latest_cue()
    assert label == "neutral", (
        f"Stale event (age > {config.CUE_FRESHNESS_MS} ms) must override "
        f"to 'neutral'; got {label!r}"
    )
    assert age > config.CUE_FRESHNESS_MS / 1000.0


def test_simulated_fresh_event_returns_real_label():
    """Within the freshness window, latest_cue returns the real label."""
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream
    from perception.types import CueEvent

    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01")
    fresh_ts_ms = int(time.time() * 1000) - 100  # 100 ms old
    cs._enqueue(CueEvent(label="smile", ts_ms=fresh_ts_ms))

    label, age = cs.latest_cue()
    assert label == "smile"
    assert 0.0 <= age <= 2.0


def test_unknown_mode_raises_value_error():
    """Constructor rejects modes other than LIVE / SIMULATED."""
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream

    with pytest.raises(ValueError, match="Unknown CueStream mode"):
        CueStream(mode="OFFLINE", persona_id="aac_user_01")


def test_live_mode_unavailable_raises_runtime_error_from_init():
    """LIVE-mode RuntimeError MUST surface from __init__ with the
    canonical 'MediaPipe live mode unavailable' substring. Verified
    via the _FORCE_LIVE_UNAVAILABLE_FOR_TESTS hook so the test never
    needs cv2/mediapipe absent at runtime.
    """
    _check_no_cv_stack_loaded()
    from perception import mediapipe_pipeline as mp_mod

    mp_mod._FORCE_LIVE_UNAVAILABLE_FOR_TESTS = True
    try:
        with pytest.raises(RuntimeError, match="MediaPipe live mode unavailable"):
            mp_mod.CueStream(mode="LIVE", persona_id="aac_user_01")
    finally:
        mp_mod._FORCE_LIVE_UNAVAILABLE_FOR_TESTS = False


def test_lazy_factory_resolves_to_mediapipe_pipeline_class():
    """from perception import CueStream must resolve to the same
    class as direct import from perception.mediapipe_pipeline.
    """
    _check_no_cv_stack_loaded()
    from perception import CueStream as FactoryCueStream
    from perception.mediapipe_pipeline import CueStream as DirectCueStream

    cs = FactoryCueStream(mode="SIMULATED", persona_id="aac_user_01")
    assert isinstance(cs, DirectCueStream)
    _check_no_cv_stack_loaded()


def test_stop_is_idempotent_and_thread_joins_within_timeout():
    """stop() can be called multiple times; producer thread joins
    within the documented 1 s timeout.
    """
    _check_no_cv_stack_loaded()
    from perception.mediapipe_pipeline import CueStream

    cs = CueStream(mode="SIMULATED", persona_id="aac_user_01")
    cs.start()
    # Capture the thread handle BEFORE stop() clears it.
    producer = cs._thread
    assert producer is not None
    assert producer.daemon is True, "Producer thread must be daemon=True"
    assert producer.is_alive()

    t0 = time.perf_counter()
    cs.stop(timeout_s=1.0)
    elapsed = time.perf_counter() - t0
    assert elapsed < 1.5, f"stop() should join within ~1 s, took {elapsed:.2f} s"
    assert not producer.is_alive(), "producer thread must have exited"

    # Idempotent: a second stop() is a no-op.
    cs.stop(timeout_s=1.0)
    assert cs._thread is None
