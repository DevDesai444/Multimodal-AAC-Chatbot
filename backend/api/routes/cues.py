"""WebSocket route that bridges browser JPEG frames into a BRIDGE-mode
CueStream and streams cue events back."""
from __future__ import annotations

import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from backend.api.ws_manager import MANAGER

router = APIRouter(prefix="/cues", tags=["cues"])

_logger = logging.getLogger("backend.cues")


@router.websocket("/{slug}")
async def cues_ws(websocket: WebSocket, slug: str) -> None:
    await MANAGER.connect(slug, websocket)
    try:
        while True:
            frame = await websocket.receive_bytes()
            MANAGER.push_frame(slug, frame)
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        _logger.exception("cues_ws error for slug %s", slug)
    finally:
        await MANAGER.disconnect(slug)
