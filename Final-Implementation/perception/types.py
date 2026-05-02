"""Phase 2 perception type contracts.

Mirrors the role of pipeline/types.py for the perception package:
a dataclass-based event shape consumed by debounce.py,
simulated_cue.py, and mediapipe_pipeline.py. Also imported by the
Streamlit app for type hints on cue_stream.latest_cue() callers
(UI-02 cue badge rendering).

Implements the typed event surface required by CUE-01, CUE-02,
CUE-03, CUE-05, CUE-06. Source of truth: 02-CONTEXT.md `<decisions>`
cue label vocabulary + `<specifics>` debounce + freshness windows.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CueEvent:
    """One discrete cue observation with millisecond-resolution timestamp.

    Attributes:
        label: One of pipeline.config.CUE_LABELS — i.e. one of
            {"thumbs_up", "head_nod_neg", "smile", "head_shake",
            "neutral"}. The cue resolver in pipeline.cue_resolver
            only understands these five strings; emitting any other
            label is a contract violation. The classifier helpers
            (gesture_classifier, affect_classifier) MAY return their
            own pre-mapping labels (e.g. "thumbs_down") but MUST
            translate before constructing a CueEvent.
        ts_ms: Unix timestamp in milliseconds (int(time.time() *
            1000)). Used by debounce window comparisons and by
            CueStream.latest_cue() to compute age_seconds.
    """

    label: str
    ts_ms: int
