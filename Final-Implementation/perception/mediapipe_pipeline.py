"""CueStream: unified producer for live MediaPipe + simulated modes.

Implements:
    CUE-01 wiring  : MediaPipe Hands -> gesture_classifier.classify_hand
    CUE-02 wiring  : MediaPipe FaceMesh -> AffectClassifier.update
    CUE-03 wiring  : debounce(window_ms=DEBOUNCE_MS) over emitted events
    CUE-04         : 'neutral' fallback when no fresh cue is available
                     (producer half - consumer half lives in Plan 02-05
                     where latest_cue() is plumbed into respond())
    CUE-05 wiring  : mode='SIMULATED' uses SimulatedCueSource
    CUE-06         : freshness window CUE_FRESHNESS_MS = 2000 ms;
                     older cues override to 'neutral' on read
    D-19         : NEW camera_index kwarg accepted by __init__; threaded
                   through to cv2.VideoCapture in _preflight + _live_loop.
                   Falls back to config.WEBCAM_INDEX when None.
    D-21         : NEW is_healthy() returns False if no event has fired
                   within STREAM_HEALTH_WINDOW_S = 2.0 s since start().
                   Drives Plan 02-09's automatic stall banner.
    BON-03       : iris-landmark gaze emitter. FaceMesh now uses
                   refine_landmarks=True so iris centres (468, 473) are
                   present; _classify_gaze_frame + GazeHoldDetector emit
                   CueEvent(label="gaze_hit:<bucket>") when the user
                   holds gaze on a region for ≥ GAZE_HOLD_MS = 1500 ms.
    BRIDGE       : NEW mode for streamlit-webrtc → MediaPipe wiring
                   (cues-stalled-and-stuck debug fix, 2026-05-04).
                   No cv2.VideoCapture, no daemon thread; the producer
                   is a passive consumer of frames pushed in via
                   push_frame_rgb() from streamlit-webrtc's
                   video_frame_callback. Solves the macOS dual-camera-
                   tap conflict — single browser-side camera tap, same
                   per-frame MediaPipe pipeline as LIVE.

All cv2 / mediapipe imports are deferred inside the LIVE branch so
`from perception.mediapipe_pipeline import CueStream` is safe on a
machine without the CV stack.

Process-wide single-instance discipline: each Streamlit session
creates a fresh CueStream via @st.cache_resource keyed by
(persona_id, mode). Mode toggle invalidates the cache; the old
stream's stop() runs in the cache eviction path.
"""
from __future__ import annotations

import base64
import logging
import queue
import threading
import time
from typing import Literal, Optional

from perception import config
from perception.affect_classifier import AffectClassifier
from perception.debounce import debounce
from perception.gesture_classifier import THUMBS_DOWN, THUMBS_UP, classify_hand
from perception.simulated_cue import SimulatedCueSource
from perception.types import CueEvent
from pipeline.config import CUE_LABELS

_logger = logging.getLogger("perception.mediapipe_pipeline")

Mode = Literal["LIVE", "SIMULATED", "BRIDGE"]
NEUTRAL = "neutral"
SIMULATED_INTERVAL_S = 1.5  # see _simulated_loop -- keep badge updating

# Test hook: when set True, _preflight_live_imports() will raise the
# canonical RuntimeError as if cv2/mediapipe were missing. Tests use
# this to exercise the LIVE-mode error path without uninstalling deps.
_FORCE_LIVE_UNAVAILABLE_FOR_TESTS: bool = False


class CueStream:
    """Background producer + thread-safe latest-cue accessor.

    Three modes:
        LIVE      : opens cv2.VideoCapture(WEBCAM_INDEX), runs
                    mp.solutions.hands + face_mesh per frame at
                    FRAME_HZ, classifies gesture/affect, debounces,
                    and pushes CueEvent objects into self._queue.
                    PRESERVED unchanged for tests / eval harness /
                    non-WebRTC environments.
        SIMULATED : wraps SimulatedCueSource(persona_id) and pushes
                    its yielded events into the same queue. Useful
                    for headless eval (Phase 4) and as the demo
                    fallback when LIVE construction fails.
        BRIDGE    : passive — no daemon thread, no cv2 capture. Frames
                    are pushed in by the caller via push_frame_rgb().
                    Used by streamlit-webrtc's video_frame_callback
                    so the cue classifier processes the SAME stream
                    the browser displays (single camera tap on macOS).

    Public surface (locked by 02-CONTEXT.md `<decisions>`):
        CueStream(mode, persona_id)
        start()
        stop()
        latest_cue() -> tuple[str, float]
        has_fired() -> bool                          # NEW -- see Issue #2 fix
        latest_frame_rgb() -> Optional[np.ndarray]   # LIVE/BRIDGE only; None otherwise
        push_frame_rgb(frame_rgb, ts_ms=None)        # BRIDGE only

    Threading model:
        - LIVE / SIMULATED : one daemon producer thread per CueStream.
        - BRIDGE           : no producer thread. push_frame_rgb runs
                             on whatever thread streamlit-webrtc-aiortc
                             schedules the frame callback (typically a
                             dedicated aiortc worker). _enqueue is
                             lock-protected so this is safe.
        - Stop signal: self._stop_evt; the LIVE / SIMULATED loop
          checks it after each frame / event so a mode-toggle in
          Streamlit can swap producers cleanly within <= 1 second.
        - Frame buffer (LIVE / BRIDGE): self._latest_frame_rgb,
          guarded by self._frame_lock.
    """

    def __init__(
        self,
        mode: Mode,
        persona_id: str,
        *,
        camera_index: Optional[int] = None,
        simulated_path: Optional[str] = None,
    ) -> None:
        if mode not in ("LIVE", "SIMULATED", "BRIDGE"):
            raise ValueError(
                f"Unknown CueStream mode: {mode!r}. "
                f"Expected 'LIVE', 'SIMULATED', or 'BRIDGE'."
            )
        self.mode: Mode = mode
        self.persona_id = persona_id
        self.simulated_path = simulated_path
        # D-19: runtime-supplied camera index; falls back to config.WEBCAM_INDEX when None.
        self._camera_index: int = camera_index if camera_index is not None else config.WEBCAM_INDEX
        # D-21: timestamp (ms) of start() call so is_healthy() has a startup-grace anchor.
        self._start_ts_ms: Optional[int] = None

        self._queue: queue.Queue[CueEvent] = queue.Queue(
            maxsize=config.CUE_QUEUE_MAX
        )
        self._stop_evt = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._frame_lock = threading.Lock()
        self._latest_frame_rgb = None  # numpy ndarray (RGB) or None

        # Cached most-recent fresh event (label, ts_ms)
        self._latest_label: Optional[str] = None
        self._latest_ts_ms: Optional[int] = None
        # Activity heartbeat for stream health:
        #   - LIVE / BRIDGE update this on every captured/pushed frame, even if no cue fires.
        #   - SIMULATED updates this when an event is enqueued.
        self._last_activity_ts_ms: Optional[int] = None
        self._latest_lock = threading.Lock()

        # BRIDGE-mode per-frame state (created on first push_frame_rgb).
        # LIVE keeps these LOCAL inside _live_loop — that path is unchanged.
        self._bridge_lock = threading.Lock()  # serialises push_frame_rgb work
        self._bridge_initialised: bool = False
        self._bridge_hands = None
        self._bridge_face_mesh = None
        self._bridge_affect: Optional[AffectClassifier] = None
        self._bridge_gaze_detector = None
        self._bridge_raw_event_buffer: list[CueEvent] = []
        self._bridge_consecutive_thumbs: dict[str, int] = {THUMBS_UP: 0, THUMBS_DOWN: 0}
        self._bridge_last_hand_emit_ts_ms: Optional[int] = None
        # Throttle: webrtc delivers frames at ~30fps; MediaPipe per-frame
        # work is ~30-50 ms with face+hands. Process every Nth frame to
        # stay comfortably real-time without dropping frames in the WebRTC
        # pipeline. 3 ⇒ ~10 Hz, matching FRAME_HZ in LIVE mode.
        self._bridge_frame_skip: int = 3
        self._bridge_frame_counter: int = 0

        # If LIVE, eagerly verify the heavy stack is importable AND
        # that cv2.VideoCapture can actually open the camera, so the
        # Streamlit app can fall back to SIMULATED before entering its
        # render loop. The canonical RuntimeError MUST raise from
        # __init__, not silently from inside the producer thread.
        # BRIDGE mode does NOT preflight — it never opens cv2, and
        # mediapipe is imported lazily on first push_frame_rgb.
        if self.mode == "LIVE":
            self._preflight_live_imports()

    # ---- preflight ----

    def _preflight_live_imports(self) -> None:
        """Raise RuntimeError with the canonical message if cv2 / mediapipe / camera unavailable.

        This MUST raise -- not log-and-return -- so app.py's
        `try: cs = CueStream(...) except RuntimeError:` fallback
        actually fires. CONTEXT.md `<decisions>` (line 39) explicitly
        requires the camera-open failure path to surface the canonical
        'MediaPipe live mode unavailable' RuntimeError.
        """
        # Test hook: allow unit tests to force the error path without
        # uninstalling cv2/mediapipe. Mirrors the canonical missing-deps
        # error so tests can grep on the exact substring.
        if _FORCE_LIVE_UNAVAILABLE_FOR_TESTS:
            raise RuntimeError(
                "MediaPipe live mode unavailable: forced by "
                "_FORCE_LIVE_UNAVAILABLE_FOR_TESTS. Use Simulated mode "
                "or unset the test flag."
            )

        # 1. Importability -- cv2 + mediapipe are not on the laptop / venv
        try:
            import cv2  # noqa: F401
            import mediapipe as mp  # noqa: F401
        except ImportError as e:
            raise RuntimeError(
                f"MediaPipe live mode unavailable: missing dependency "
                f"({getattr(e, 'name', None) or e}). Install mediapipe + "
                f"opencv-python or use Simulated mode."
            ) from e

        # 2. Camera availability -- lid closed, permission denied,
        #    another process holds the device, etc. Open + check +
        #    immediately release so _live_loop() can re-open from its
        #    own thread without contention.
        cap = None
        try:
            cap = cv2.VideoCapture(self._camera_index)
            opened = cap.isOpened()
        except Exception as e:  # cv2 can raise on macOS / permissions
            raise RuntimeError(
                f"MediaPipe live mode unavailable: cv2.VideoCapture("
                f"{self._camera_index}) raised {type(e).__name__}: {e}. "
                f"Grant camera permission or use Simulated mode."
            ) from e
        finally:
            try:
                if cap is not None:
                    cap.release()
            except Exception:
                pass
        if not opened:
            raise RuntimeError(
                f"MediaPipe live mode unavailable: cv2.VideoCapture("
                f"{self._camera_index}) could not open the camera. "
                f"Check that the lid is open / a webcam is connected / "
                f"camera permission is granted, or use Simulated mode."
            )

    # ---- public API ----

    def start(self) -> None:
        """Launch the producer thread (LIVE/SIMULATED) or arm the start clock (BRIDGE).

        Idempotent.
        """
        # BRIDGE: no thread to spawn. Just record the start anchor so
        # is_healthy() has a startup-grace window before the first
        # frame callback lands.
        if self.mode == "BRIDGE":
            self._stop_evt.clear()
            self._start_ts_ms = int(time.time() * 1000)
            with self._latest_lock:
                self._last_activity_ts_ms = None
            return

        if self._thread is not None and self._thread.is_alive():
            return
        target = self._live_loop if self.mode == "LIVE" else self._simulated_loop
        self._thread = threading.Thread(
            target=target,
            name=f"CueStream-{self.mode}-{self.persona_id}",
            daemon=True,
        )
        self._stop_evt.clear()
        self._start_ts_ms = int(time.time() * 1000)  # D-21: anchor for is_healthy() startup grace
        with self._latest_lock:
            self._last_activity_ts_ms = None
        self._thread.start()

    def stop(self, timeout_s: float = 1.0) -> None:
        """Signal the producer to exit and join. Idempotent."""
        self._stop_evt.set()
        t = self._thread
        if t is not None:
            t.join(timeout=timeout_s)
        self._thread = None
        # BRIDGE: close mediapipe handles if they were created. Subsequent
        # push_frame_rgb calls will short-circuit because _stop_evt is set.
        if self.mode == "BRIDGE":
            with self._bridge_lock:
                try:
                    if self._bridge_hands is not None:
                        self._bridge_hands.close()
                except Exception:
                    pass
                try:
                    if self._bridge_face_mesh is not None:
                        self._bridge_face_mesh.close()
                except Exception:
                    pass
                self._bridge_hands = None
                self._bridge_face_mesh = None
                self._bridge_initialised = False

    def has_fired(self) -> bool:
        """Return True iff at least one CueEvent has ever been enqueued.

        Used by `app.py._cue_badge_html` to disambiguate the
        'never-fired' state (render 'cue: -- (waiting)') from the
        'most-recent-event-was-neutral' state. Cheap -- just a lock-
        guarded read of self._latest_label.
        """
        with self._latest_lock:
            return self._latest_label is not None

    def is_healthy(self) -> bool:
        """D-21 stream-health probe.

        Returns False when:
          - Producer has not started (no `start()` call yet), OR
          - More than STREAM_HEALTH_WINDOW_S seconds have elapsed since the
            last event/activity, OR
          - More than STREAM_HEALTH_WINDOW_S seconds have elapsed since
            start() was called AND no event has yet fired (startup-grace window).

        Returns True when recent stream activity has been observed OR the
        stream is still inside its startup-grace window.

        Streamlit's app.py (Plan 02-09) polls this at the same cadence as
        latest_cue() and surfaces a yellow "Live stream stalled - click ↻
        Restart stream." banner whenever it returns False.

        BRIDGE mode: there is no producer thread, so we skip the
        thread-alive check and rely on _last_activity_ts_ms being
        bumped by push_frame_rgb. If the WebRTC stream is paused or
        the user has not yet clicked START, push_frame_rgb won't be
        called, _last_activity_ts_ms stays None / stale, and the
        startup-grace / stall banner behaviour is the same as LIVE.
        """
        if self.mode != "BRIDGE":
            if self._thread is None or not self._thread.is_alive():
                return False
        else:
            # BRIDGE: started => start_ts_ms was set; not started => False.
            if self._start_ts_ms is None:
                return False
        now_ms = int(time.time() * 1000)
        window_ms = int(config.STREAM_HEALTH_WINDOW_S * 1000)
        with self._latest_lock:
            last_ts = self._last_activity_ts_ms
            start_ts = self._start_ts_ms
        if last_ts is not None:
            return (now_ms - last_ts) <= window_ms
        # No event yet — give the producer the startup grace window.
        if start_ts is None:
            return False
        return (now_ms - start_ts) <= window_ms

    def latest_cue(self) -> tuple[str, float]:
        """Drain queue, update cache, and return (label, age_seconds).

        Freshness window (CUE-06): if the most recent event's age
        exceeds CUE_FRESHNESS_MS / 1000 seconds, the returned label
        is forced to 'neutral' but the age is the actual age (used
        by the UI to render 'cue: neutral (stale)').

        If no event has ever fired, returns ('neutral', 0.0). Callers
        that need to distinguish this from a freshly-emitted neutral
        should use `has_fired()` instead of inspecting the label.
        """
        # Drain: keep only the newest event seen
        try:
            while True:
                ev = self._queue.get_nowait()
                with self._latest_lock:
                    self._latest_label = ev.label
                    self._latest_ts_ms = ev.ts_ms
        except queue.Empty:
            pass

        with self._latest_lock:
            label = self._latest_label
            ts_ms = self._latest_ts_ms

        now_ms = int(time.time() * 1000)
        if label is None or ts_ms is None:
            # No cue ever fired
            return (NEUTRAL, 0.0)
        age_s = max(0.0, (now_ms - ts_ms) / 1000.0)
        if (now_ms - ts_ms) > config.CUE_FRESHNESS_MS:
            return (NEUTRAL, age_s)
        return (label, age_s)

    def latest_frame_rgb(self):
        """Return the most recent webcam frame (RGB ndarray) or None.

        Meaningful in LIVE and BRIDGE modes. SIMULATED returns None.
        """
        with self._frame_lock:
            return self._latest_frame_rgb

    def latest_frame_data_uri(self) -> Optional[str]:
        """Return the most recent frame as a base64 JPEG data URI, or None.

        Bypasses Streamlit's MemoryMediaFileStorage so high-frequency fragment
        reruns don't accumulate orphaned media file IDs that surface as
        broken-image icons in the UI when the browser fetches a URL whose
        backing file has already been evicted. cv2.imencode JPEG at quality
        70 takes ~1-2 ms on a 320x240 frame.

        Meaningful in LIVE and BRIDGE modes. SIMULATED returns None.
        """
        with self._frame_lock:
            frame = self._latest_frame_rgb
        if frame is None:
            return None
        try:
            import cv2  # local import — never at module level
            bgr = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
            ok, buf = cv2.imencode(
                ".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 70]
            )
            if not ok:
                return None
            b64 = base64.b64encode(buf.tobytes()).decode("ascii")
            return f"data:image/jpeg;base64,{b64}"
        except Exception:
            _logger.exception("latest_frame_data_uri: encoding failed")
            return None

    # ---- BRIDGE-mode public push API ----

    def push_frame_rgb(self, frame_rgb, ts_ms: Optional[int] = None) -> None:
        """BRIDGE mode: consume a single RGB frame pushed in by the caller.

        Intended call-site: streamlit-webrtc's video_frame_callback in
        app.py. The callback converts av.VideoFrame → ndarray RGB and
        invokes this method. We update _last_activity_ts_ms unconditionally
        (even on skipped/throttled frames) so is_healthy() reflects "the
        WebRTC stream is alive" rather than "MediaPipe processed a frame".

        Throttling: only every Nth frame (self._bridge_frame_skip) goes
        through the full MediaPipe pipeline. WebRTC delivers ~30fps;
        every-3rd ⇒ ~10 Hz, matching LIVE's FRAME_HZ. Other frames just
        cache the latest pixels + bump activity.

        Threading: streamlit-webrtc-aiortc invokes this from its own
        worker thread. self._bridge_lock serialises the MediaPipe call
        site so consecutive callbacks can't overlap. Skipped frames
        return immediately.

        Errors are caught and logged once — we never re-raise into the
        WebRTC callback chain (would spam stderr every frame).
        """
        if self.mode != "BRIDGE":
            return
        if self._stop_evt.is_set():
            return
        if frame_rgb is None:
            return

        if ts_ms is None:
            ts_ms = int(time.time() * 1000)

        # Always cache the latest pixel buffer (cheap; backs latest_frame_rgb()).
        with self._frame_lock:
            self._latest_frame_rgb = frame_rgb
        # Always bump the activity heartbeat — the stream is alive even on
        # frames we skip from MediaPipe processing.
        with self._latest_lock:
            self._last_activity_ts_ms = ts_ms

        # Throttle: process every Nth frame.
        self._bridge_frame_counter += 1
        if (self._bridge_frame_counter % self._bridge_frame_skip) != 0:
            return

        # Serialise per-frame MediaPipe work.
        if not self._bridge_lock.acquire(blocking=False):
            # Previous frame still being processed; drop this one rather
            # than queueing — keeps latency bounded under load.
            return
        try:
            self._bridge_initialise_if_needed()
            self._process_one_frame_rgb(
                frame_rgb,
                ts_ms,
                hands=self._bridge_hands,
                face_mesh=self._bridge_face_mesh,
                affect=self._bridge_affect,
                gaze_detector=self._bridge_gaze_detector,
                raw_event_buffer=self._bridge_raw_event_buffer,
                consecutive_thumbs=self._bridge_consecutive_thumbs,
                last_hand_emit_ts_ms_ref=self,
            )
        except AttributeError as e:
            if "GetPrototype" in str(e) or "SymbolDatabase" in str(e):
                _logger.error(
                    "BRIDGE cue path disabled: mediapipe/protobuf "
                    "incompatibility (%s). To restore: pip install "
                    "--upgrade --force-reinstall 'protobuf>=4.25.3,<5'",
                    e,
                )
                # Stop processing further frames in BRIDGE mode.
                self._stop_evt.set()
            else:
                _logger.exception("BRIDGE per-frame processing crashed")
        except Exception:
            _logger.exception("BRIDGE per-frame processing crashed")
        finally:
            self._bridge_lock.release()

    def _bridge_initialise_if_needed(self) -> None:
        """Lazily create the MediaPipe handles + classifiers for BRIDGE mode."""
        if self._bridge_initialised:
            return
        import mediapipe as mp  # local import — kept off module top
        from perception.gaze_classifier import GazeHoldDetector

        self._bridge_hands = mp.solutions.hands.Hands(
            max_num_hands=1, model_complexity=0, min_detection_confidence=0.5
        )
        self._bridge_face_mesh = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,  # iris ON -- BON-03 Plan 03-03
            min_detection_confidence=0.5,
        )
        self._bridge_affect = AffectClassifier()
        self._bridge_gaze_detector = GazeHoldDetector()
        self._bridge_initialised = True

    # ---- producer loops ----

    def _simulated_loop(self) -> None:
        """Drive SimulatedCueSource -> debounce -> queue, looping the
        default 8-event sequence indefinitely so the cue badge keeps
        updating throughout the demo (ROADMAP success criterion #5
        requires the toggle to keep updating; a one-shot 8-event
        sequence with 5-s spacing would silence the badge after ~40 s
        and leave the first event 5 s late).

        Implementation:
            - replay flag is False: SimulatedCueSource yields events
              without internal sleep; THIS loop controls the cadence
              so the first event lands within ~SIMULATED_INTERVAL_S
              of start().
            - while-not-stop: when the iterator exhausts, re-create
              the source and stream again, until stop() is signalled.
            - SIMULATED_INTERVAL_S = 1.5 s between debounced events
              (debounce window is DEBOUNCE_MS = 600 ms, so this is
              comfortably above the floor).
        """
        try:
            while not self._stop_evt.is_set():
                src = SimulatedCueSource(
                    self.persona_id,
                    path=self.simulated_path,
                    replay=False,  # WE control the cadence (issue #9 fix)
                )
                for ev in debounce(src.stream()):
                    if self._stop_evt.is_set():
                        return
                    if ev.label not in CUE_LABELS:
                        continue  # drop labels not in pipeline.config.CUE_LABELS
                    # Re-stamp the event to "now" so latest_cue()'s
                    # freshness window is computed against wall-clock
                    # time of emission (not the synthetic timestamps
                    # baked into the inline default sequence, which
                    # would otherwise look 5+ seconds stale on read).
                    fresh_ev = CueEvent(label=ev.label, ts_ms=int(time.time() * 1000))
                    self._enqueue(fresh_ev)
                    # Sleep AFTER enqueue so the first event lands
                    # promptly (~debounce-window after start).
                    if self._stop_evt.wait(timeout=SIMULATED_INTERVAL_S):
                        return
                # Source exhausted -- loop back and re-create it.
        except Exception:  # never break the demo
            _logger.exception("Simulated cue loop crashed")

    def _live_loop(self) -> None:
        """Capture frames, run hands + face_mesh, classify, debounce -> queue.

        By the time this runs, _preflight_live_imports() has already
        verified cv2 + mediapipe + camera are all available. We
        re-import here only because the modules are not held alive
        at module level (per the deferred-import discipline).

        If something fails here mid-stream (camera disconnected, etc.)
        we log and exit cleanly; we do NOT re-raise into a thread
        with no Streamlit-side handler.

        PRESERVED unchanged for the cues-stalled-and-stuck fix
        (2026-05-04). BRIDGE mode is the new default in app.py for
        the live cue source; LIVE remains a working fallback for
        non-WebRTC environments (tests, eval harness, headless).

        Per-frame event ordering (debug session gaze-silent-frown-overfire,
        2026-05-04):
            1. classify hand → raw_event_buffer
            2. classify affect → raw_event_buffer (gated on hand cooldown)
            3. classify gaze → gaze_bucket (deferred enqueue)
            4. flush raw_event_buffer (hand + affect) to _enqueue
            5. THEN enqueue gaze last, so on a frame where both gaze AND
               affect fire, _latest_label ends up as gaze (the user-visible
               cue badge reads from _latest_label). Combined with the
               same-label collapse guard in _enqueue, this prevents a
               continuous frown stream from clobbering brief gaze hits.
        """
        try:
            import cv2
            import mediapipe as mp
        except ImportError as e:
            # Should be unreachable post-preflight; defend anyway.
            _logger.error("Live mode dependency vanished post-preflight: %s", e)
            return

        cap = cv2.VideoCapture(self._camera_index)
        if not cap.isOpened():
            # Should be unreachable post-preflight; defend anyway.
            _logger.error(
                "Live mode camera vanished post-preflight: cv2.VideoCapture(%d) "
                "could not open the camera.",
                self._camera_index,
            )
            cap.release()
            return

        hands = mp.solutions.hands.Hands(
            max_num_hands=1, model_complexity=0, min_detection_confidence=0.5
        )
        face_mesh = mp.solutions.face_mesh.FaceMesh(
            max_num_faces=1,
            refine_landmarks=True,  # iris ON -- BON-03 Plan 03-03
            min_detection_confidence=0.5,
        )
        affect = AffectClassifier()
        # BON-03: GazeHoldDetector tracks 1.5 s sustained gaze on each region.
        from perception.gaze_classifier import GazeHoldDetector
        gaze_detector = GazeHoldDetector()
        raw_event_buffer: list[CueEvent] = []
        consecutive_thumbs: dict[str, int] = {THUMBS_UP: 0, THUMBS_DOWN: 0}
        # NOTE: last_hand_emit_ts_ms is mutated inside _process_one_frame_rgb
        # via the _LiveLoopState shim below so the per-frame helper can update it.
        loop_state = _LiveLoopState()

        try:
            while not self._stop_evt.is_set():
                t0 = time.perf_counter()
                ok, frame_bgr = cap.read()
                if not ok or frame_bgr is None:
                    time.sleep(config.FRAME_INTERVAL_S)
                    continue

                frame_bgr = cv2.resize(
                    frame_bgr, (config.WEBCAM_FRAME_W, config.WEBCAM_FRAME_H)
                )
                frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
                with self._frame_lock:
                    self._latest_frame_rgb = frame_rgb

                ts_ms = int(time.time() * 1000)
                with self._latest_lock:
                    self._last_activity_ts_ms = ts_ms

                # Delegate per-frame work to the shared helper used by both
                # LIVE and BRIDGE — keeps the classification logic in ONE
                # place. The helper updates raw_event_buffer / consecutive_thumbs
                # / loop_state.last_hand_emit_ts_ms in place and enqueues
                # events directly.
                self._process_one_frame_rgb(
                    frame_rgb,
                    ts_ms,
                    hands=hands,
                    face_mesh=face_mesh,
                    affect=affect,
                    gaze_detector=gaze_detector,
                    raw_event_buffer=raw_event_buffer,
                    consecutive_thumbs=consecutive_thumbs,
                    last_hand_emit_ts_ms_ref=loop_state,
                )

                elapsed = time.perf_counter() - t0
                sleep_for = config.FRAME_INTERVAL_S - elapsed
                if sleep_for > 0:
                    time.sleep(sleep_for)
        except AttributeError as e:
            # Known mediapipe-protobuf mismatch surface (mediapipe 0.10 +
            # protobuf 6.x): packet_getter calls SymbolDatabase.GetPrototype
            # which was removed in protobuf 5+. Log ONCE per loop and exit
            # cleanly so stderr isn't spammed every frame. The UI radio
            # ("Cue source") lets the user pick "Simulated cue log" — that
            # path doesn't go through mediapipe at all.
            if "GetPrototype" in str(e) or "SymbolDatabase" in str(e):
                _logger.error(
                    "Live cue loop disabled: mediapipe/protobuf incompatibility (%s). "
                    "Switch to 'Simulated cue log' in the UI to use cue events. "
                    "To restore LIVE: pip install --upgrade --force-reinstall "
                    "'protobuf>=4.25.3,<5'",
                    e,
                )
            else:
                _logger.exception("Live cue loop crashed")
        except Exception:
            _logger.exception("Live cue loop crashed")
        finally:
            try:
                hands.close()
                face_mesh.close()
            except Exception:
                pass
            cap.release()

    # ---- shared per-frame pipeline (used by LIVE _live_loop AND BRIDGE push_frame_rgb) ----

    def _process_one_frame_rgb(
        self,
        frame_rgb,
        ts_ms: int,
        *,
        hands,
        face_mesh,
        affect: AffectClassifier,
        gaze_detector,
        raw_event_buffer: list,
        consecutive_thumbs: dict,
        last_hand_emit_ts_ms_ref,
    ) -> None:
        """Single-frame classification: hands → affect → gaze → enqueue.

        Hoisted out of _live_loop so BRIDGE mode can run the SAME logic
        on streamlit-webrtc-pushed frames (cues-stalled-and-stuck fix,
        2026-05-04). LIVE mode still owns frame capture + the time loop;
        this helper only handles the per-frame work.

        Args:
            frame_rgb: H×W×3 ndarray, RGB.
            ts_ms: wall-clock timestamp of the frame.
            hands / face_mesh / affect / gaze_detector: stateful classifier
                instances. The caller owns their lifetime (LIVE: locals
                in _live_loop; BRIDGE: instance attrs on CueStream).
            raw_event_buffer / consecutive_thumbs: per-frame mutable state.
                Caller owns these too — they accumulate across frames.
            last_hand_emit_ts_ms_ref: an object with a `.last_hand_emit_ts_ms`
                attribute (None | int). The helper reads it to gate affect
                emission and writes it on hand fires. Use _LiveLoopState
                (LIVE) or `self` (BRIDGE) — both expose the same attr.
        """
        # Gesture
        hand_label = self._classify_hand_frame(hands, frame_rgb)
        raw = self._stabilise_thumbs(hand_label, consecutive_thumbs)
        if raw is not None:
            raw_event_buffer.append(CueEvent(label=raw, ts_ms=ts_ms))
            last_hand_emit_ts_ms_ref.last_hand_emit_ts_ms = ts_ms

        # Affect — always fed to classifier so rolling state is preserved,
        # but gated on the hand-cue cooldown so continuous smile/frown
        # frames don't override an explicit thumbs_up/thumbs_down.
        affect_label = self._classify_face_frame(
            face_mesh, frame_rgb, ts_ms, affect
        )
        prev_hand_ts = getattr(last_hand_emit_ts_ms_ref, "last_hand_emit_ts_ms", None)
        in_hand_cooldown = (
            prev_hand_ts is not None
            and (ts_ms - prev_hand_ts) <= config.HAND_GESTURE_COOLDOWN_MS
        )
        if affect_label is not None and not in_hand_cooldown:
            raw_event_buffer.append(
                CueEvent(label=affect_label, ts_ms=ts_ms)
            )

        # BON-03: iris-landmark gaze classification. Returns the bucket
        # name when the 1.5 s gaze hold fires.
        gaze_bucket = self._classify_gaze_frame(
            face_mesh, frame_rgb, ts_ms, gaze_detector
        )

        # Map any non-CUE_LABELS labels to the closed set, and enqueue
        # FIRST so that gaze (enqueued last below) wins in
        # _latest_label on shared frames. See _live_loop docstring.
        for ev in self._map_to_closed_set(raw_event_buffer):
            self._enqueue(ev)
        raw_event_buffer.clear()

        # Gaze last (gaze-priority-on-frame).
        if gaze_bucket is not None:
            self._enqueue(
                CueEvent(label=f"gaze_hit:{gaze_bucket}", ts_ms=ts_ms)
            )

    # BRIDGE-mode: expose a `last_hand_emit_ts_ms` attr-shaped slot on
    # `self` so _process_one_frame_rgb's reference protocol works
    # uniformly for both LIVE (uses _LiveLoopState) and BRIDGE
    # (uses self).
    @property
    def last_hand_emit_ts_ms(self) -> Optional[int]:
        return self._bridge_last_hand_emit_ts_ms

    @last_hand_emit_ts_ms.setter
    def last_hand_emit_ts_ms(self, value: Optional[int]) -> None:
        self._bridge_last_hand_emit_ts_ms = value

    # ---- frame helpers ----

    @staticmethod
    def _classify_hand_frame(hands, frame_rgb) -> Optional[str]:
        res = hands.process(frame_rgb)
        if not res.multi_hand_landmarks:
            return None
        # Convert MediaPipe NormalizedLandmark list -> indexed dict
        lms = {
            i: {"x": p.x, "y": p.y, "z": p.z}
            for i, p in enumerate(res.multi_hand_landmarks[0].landmark)
        }
        return classify_hand(lms)

    @staticmethod
    def _stabilise_thumbs(
        label: Optional[str], counts: dict[str, int]
    ) -> Optional[str]:
        """Require THUMBS_UP_CONSECUTIVE_FRAMES of the same label before emit."""
        for k in (THUMBS_UP, THUMBS_DOWN):
            if label != k:
                counts[k] = 0
        if label in counts:
            counts[label] += 1
            if counts[label] >= config.THUMBS_UP_CONSECUTIVE_FRAMES:
                counts[label] = 0  # reset so we don't double-emit on next frame
                return label
        return None

    @staticmethod
    def _classify_face_frame(face_mesh, frame_rgb, ts_ms, affect) -> Optional[str]:
        res = face_mesh.process(frame_rgb)
        if not res.multi_face_landmarks:
            return None
        face = res.multi_face_landmarks[0].landmark
        try:
            landmarks = {
                "mouth_corner_left": (face[61].x, face[61].y),
                "mouth_corner_right": (face[291].x, face[291].y),
                "eye_left": (face[33].x, face[33].y),
                "eye_right": (face[263].x, face[263].y),
                # Cheap pose proxies: yaw via eye-x asymmetry, pitch via nose-y
                "yaw_deg": (face[263].x - face[33].x) * 90.0,
                "pitch_deg": (face[1].y - face[10].y) * 90.0,
            }
        except (IndexError, AttributeError):
            return None
        return affect.update(landmarks, ts_ms)

    @staticmethod
    def _classify_gaze_frame(face_mesh, frame_rgb, ts_ms, detector):
        """BON-03: Process iris landmarks into a (bucket | None) gaze hit.

        Re-runs face_mesh.process(frame_rgb) — yes, the affect classifier
        already ran process() on this same frame; mediapipe FaceMesh is
        stateful enough that re-calling process() is safe + cheap on the
        ~10 Hz frame budget. A future perf pass could refactor to share the
        FaceMesh result across affect+gaze.

        Iris centres (refine_landmarks=True required):
            face[468] = LEFT iris centre (5-point ring 468–472, index 0 = centre)
            face[473] = RIGHT iris centre (5-point ring 473–477, index 0 = centre)

        Returns the bucket name on a sustained-gaze fire; None otherwise
        (including out-of-frame and no-face frames — which clear the
        detector's active-hold state).
        """
        from perception.gaze_classifier import classify_gaze, estimate_gaze_xy

        res = face_mesh.process(frame_rgb)
        if not res.multi_face_landmarks:
            return detector.update(None, ts_ms)
        face = res.multi_face_landmarks[0].landmark
        try:
            left_center = (face[468].x, face[468].y)
            right_center = (face[473].x, face[473].y)
        except (IndexError, AttributeError):
            return detector.update(None, ts_ms)
        pt = estimate_gaze_xy({
            "left_iris_center": left_center,
            "right_iris_center": right_center,
        })
        if pt is None:
            return detector.update(None, ts_ms)
        bucket = classify_gaze(*pt)
        return detector.update(bucket, ts_ms)

    @staticmethod
    def _map_to_closed_set(events: list[CueEvent]) -> list[CueEvent]:
        """Translate gesture/affect labels into pipeline.config.CUE_LABELS.

        Post-pivot: thumbs_down is now a first-class member of the closed
        set (CUE_LABELS) so it flows through unchanged. Labels that are not
        in CUE_LABELS are silently dropped.
        """
        return [
            CueEvent(label=ev.label, ts_ms=ev.ts_ms)
            for ev in events
            if ev.label in CUE_LABELS
        ]

    # ---- queue helper ----

    def _enqueue(self, ev: CueEvent) -> None:
        """Push event to queue and update _latest_label.

        Same-label collapse (debug session gaze-silent-frown-overfire,
        2026-05-04): if `ev.label` matches the most-recent enqueued
        label and the previous enqueue was within
        SAME_LABEL_COLLAPSE_MS, the queue push still happens (so
        downstream consumers see the run) but `_latest_label` /
        `_latest_ts_ms` are NOT updated. This prevents 10 Hz repaint
        of identical labels (e.g. continuous "frown") from clobbering
        a brief gaze hit that was just placed in `_latest_label`.
        """
        try:
            self._queue.put_nowait(ev)
        except queue.Full:
            # Drop oldest by draining one and pushing the new one
            try:
                self._queue.get_nowait()
                self._queue.put_nowait(ev)
            except (queue.Empty, queue.Full):
                pass
        with self._latest_lock:
            prev_label = self._latest_label
            prev_ts_ms = self._latest_ts_ms
            collapse = (
                prev_label is not None
                and prev_ts_ms is not None
                and ev.label == prev_label
                and (ev.ts_ms - prev_ts_ms) <= config.SAME_LABEL_COLLAPSE_MS
            )
            if not collapse:
                self._latest_label = ev.label
                self._latest_ts_ms = ev.ts_ms
            self._last_activity_ts_ms = ev.ts_ms


class _LiveLoopState:
    """Shim object holding the LIVE loop's mutable per-frame state slot.

    _process_one_frame_rgb reads/writes `last_hand_emit_ts_ms` on a
    caller-supplied object. LIVE uses this thin shim (a local in the
    loop function); BRIDGE uses the CueStream instance itself, which
    exposes a property of the same name backed by
    _bridge_last_hand_emit_ts_ms. Same protocol, same semantics.
    """
    __slots__ = ("last_hand_emit_ts_ms",)

    def __init__(self) -> None:
        self.last_hand_emit_ts_ms: Optional[int] = None
