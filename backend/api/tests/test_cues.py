"""WebSocket cue-stream tests.

CueStream is mocked: spinning up the real BRIDGE pipeline pulls in
MediaPipe and is timing-sensitive. The mock records start/stop and
push_frame_rgb calls so we can assert the manager wires things up the
way the route expects.
"""
from __future__ import annotations

import time

import pytest

from backend.api import ws_manager


class FakeCueStream:
    """Drop-in for perception.mediapipe_pipeline.CueStream in BRIDGE mode."""

    def __init__(self, mode: str, persona_id: str, **_: object) -> None:
        self.mode = mode
        self.persona_id = persona_id
        self.started = False
        self.stopped = False
        self.frames_pushed = 0
        self._latest = ("neutral", 0.0)

    def start(self) -> None:
        self.started = True

    def stop(self, timeout_s: float = 1.0) -> None:
        self.stopped = True

    def latest_cue(self) -> tuple[str, float]:
        return self._latest

    def push_frame_rgb(self, frame_rgb, ts_ms=None) -> None:
        self.frames_pushed += 1


@pytest.fixture(autouse=True)
def _mock_cuestream(monkeypatch):
    """Swap CueStream in the manager module for every test in this file."""
    monkeypatch.setattr(ws_manager, "CueStream", FakeCueStream)
    yield


def _wait_for(predicate, timeout_s: float = 2.0, interval_s: float = 0.02) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval_s)
    return False


def test_ws_open_creates_cue_stream(client):
    slug = "myaac_open"
    with client.websocket_connect(f"/ws/cues/{slug}") as ws:
        assert _wait_for(lambda: ws_manager.MANAGER.is_connected(slug))
        cs = ws_manager.MANAGER.cue_stream(slug)
        assert isinstance(cs, FakeCueStream)
        assert cs.started is True
        # Read the first cue heartbeat so we know the poll loop is alive.
        msg = ws.receive_json()
        assert "label" in msg and "age_s" in msg


def test_ws_push_jpeg_frame_does_not_crash(client):
    import cv2
    import numpy as np

    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpg", frame)
    assert ok
    jpeg_bytes = buf.tobytes()

    slug = "myaac_push"
    with client.websocket_connect(f"/ws/cues/{slug}") as ws:
        assert _wait_for(lambda: ws_manager.MANAGER.is_connected(slug))
        cs = ws_manager.MANAGER.cue_stream(slug)
        assert isinstance(cs, FakeCueStream)

        ws.send_bytes(jpeg_bytes)
        assert _wait_for(lambda: cs.frames_pushed >= 1)


def test_ws_close_cleans_up_state(client):
    slug = "myaac_close"
    with client.websocket_connect(f"/ws/cues/{slug}"):
        assert _wait_for(lambda: ws_manager.MANAGER.is_connected(slug))
        cs = ws_manager.MANAGER.cue_stream(slug)

    assert _wait_for(lambda: not ws_manager.MANAGER.is_connected(slug))
    assert cs.stopped is True
