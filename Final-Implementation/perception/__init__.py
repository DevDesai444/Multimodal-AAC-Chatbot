"""Phase 2 multimodal perception package.

Public surface:
    CueEvent  — dataclass; eagerly imported (zero-dep, light).
    CueStream — class wrapping the producer thread that feeds cue
                events; lazily imported via factory function so that
                `import perception` does NOT transitively load cv2 or
                mediapipe (heavy deps for Live mode only).

Implements the package boundary required by CUE-01..06. The lazy
surface mirrors pipeline.__init__.py's `respond()` factory shape —
see .planning/phases/02-multimodal-streamlit-demo/02-PATTERNS.md.
"""
from __future__ import annotations

from perception.types import CueEvent

__all__ = ["CueStream", "CueEvent"]


def CueStream(*args, **kwargs):
    """Lazy factory. Defers cv2 / mediapipe imports until first call.

    Returns:
        A perception.mediapipe_pipeline.CueStream instance. Plan 02-03
        wires the actual class; until then this raises ImportError
        with a clear message.

    See 02-CONTEXT.md `<decisions>` for the constructor contract:
        CueStream(mode="LIVE" | "SIMULATED", persona_id: str, ...)
    """
    from perception.mediapipe_pipeline import CueStream as _CueStream
    return _CueStream(*args, **kwargs)
