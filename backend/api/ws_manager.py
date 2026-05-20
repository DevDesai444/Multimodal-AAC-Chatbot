"""WebSocket connection manager for live cue streaming.

One slot per folder_slug holds the WebSocket, the BRIDGE-mode CueStream,
and the asyncio task that polls the stream and forwards events to the
browser. push_frame() decodes JPEG bytes from the browser and pushes the
RGB ndarray into the CueStream.

The manager is a process-global singleton (`MANAGER`) so the WS route
and the tests can reach the same state.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Optional

from fastapi import WebSocket

from perception.mediapipe_pipeline import CueStream

_logger = logging.getLogger("backend.ws_manager")

CUE_POLL_INTERVAL_S = 0.25


@dataclass
class _Slot:
    ws: WebSocket
    cs: CueStream
    cue_task: asyncio.Task


class ConnectionManager:
    def __init__(self) -> None:
        self._slots: dict[str, _Slot] = {}
        self._lock = asyncio.Lock()

    def is_connected(self, slug: str) -> bool:
        return slug in self._slots

    def cue_stream(self, slug: str) -> Optional[CueStream]:
        slot = self._slots.get(slug)
        return slot.cs if slot is not None else None

    async def connect(self, slug: str, ws: WebSocket) -> None:
        """Accept the websocket, spin up a BRIDGE CueStream, and start the
        poll task. If a slot for `slug` already exists, evict it first."""
        async with self._lock:
            if slug in self._slots:
                await self._teardown(slug)
            cs = CueStream(mode="BRIDGE", persona_id=slug)
            await ws.accept()
            cs.start()
            task = asyncio.create_task(self._poll_loop(slug, ws, cs))
            self._slots[slug] = _Slot(ws=ws, cs=cs, cue_task=task)

    async def disconnect(self, slug: str) -> None:
        async with self._lock:
            await self._teardown(slug)

    async def _teardown(self, slug: str) -> None:
        slot = self._slots.pop(slug, None)
        if slot is None:
            return
        slot.cue_task.cancel()
        try:
            await slot.cue_task
        except (asyncio.CancelledError, Exception):  # noqa: BLE001
            pass
        try:
            slot.cs.stop()
        except Exception:  # noqa: BLE001
            _logger.exception("cs.stop failed for %s", slug)
        try:
            await slot.ws.close()
        except Exception:  # noqa: BLE001
            # Connection may already be closed by the client; not fatal.
            pass

    def push_frame(self, slug: str, frame_bytes: bytes) -> None:
        """Decode a JPEG frame and push it into the BRIDGE CueStream.

        cv2.imdecode returns a BGR ndarray; CueStream expects RGB.
        """
        slot = self._slots.get(slug)
        if slot is None:
            return
        import cv2  # local import; cv2 is heavy
        import numpy as np

        arr = np.frombuffer(frame_bytes, dtype=np.uint8)
        bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
        if bgr is None:
            _logger.warning("push_frame: imdecode failed for slug %s", slug)
            return
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        slot.cs.push_frame_rgb(rgb, ts_ms=int(time.time() * 1000))

    async def _poll_loop(self, slug: str, ws: WebSocket, cs: CueStream) -> None:
        """Forward (label, age_s) to the browser every CUE_POLL_INTERVAL_S."""
        try:
            while True:
                await asyncio.sleep(CUE_POLL_INTERVAL_S)
                label, age_s = cs.latest_cue()
                await ws.send_json({"label": label, "age_s": age_s})
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001
            # Most likely the client hung up mid-send; the WS route's
            # finally-block will call disconnect().
            _logger.debug("poll_loop ended for slug %s", slug, exc_info=True)


MANAGER = ConnectionManager()
