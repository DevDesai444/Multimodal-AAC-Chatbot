"""JSONL-backed simulated cue source. Same iterator interface as the
live MediaPipe pipeline (Plan 02-03), so the Streamlit app can swap
sources transparently via the `cue_mode` toggle.

Implements CUE-05 from .planning/REQUIREMENTS.md.

File path resolution mirrors pipeline.data_loader (DATA_DIR computed
relative to project root via parent.parent on __file__).
Unknown persona_id raises ValueError with the same message shape as
pipeline.data_loader.load_profile.

Default behaviour (no JSONL on disk):
    Yield an inline 8-event sequence at 5-second intervals:
        thumbs_up, smile, head_shake, neutral,
        thumbs_up, head_nod_neg, smile, neutral
    These labels are all in pipeline.config.CUE_LABELS (plus
    head_nod_neg + neutral). The sequence is canonical per
    02-CONTEXT.md `<decisions>` "Simulated cue source".

PERSONA_IDS is imported at the call-site (inside __init__) rather
than at module-top to keep import-time coupling between pipeline.*
and perception.* one-directional, matching the call-site discipline
established in PATTERNS.md ("Constants imported, never inlined" +
the broader rule that perception only depends on pipeline at the
single point where the closed cue/persona vocabulary is enforced).
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Iterator, Optional

from perception.types import CueEvent

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Canonical 8-event default sequence, 5-second spacing
# (02-CONTEXT.md `<decisions>` "Simulated cue source").
DEFAULT_INLINE_SEQUENCE: list[str] = [
    "thumbs_up",
    "smile",
    "head_shake",
    "neutral",
    "thumbs_up",
    "head_nod_neg",
    "smile",
    "neutral",
]
_DEFAULT_INTERVAL_S = 5.0


class SimulatedCueSource:
    """Yields CueEvent objects from a JSONL log or a hard-coded default."""

    def __init__(
        self,
        persona_id: str,
        path: Optional[Path] = None,
        replay: bool = False,
    ) -> None:
        # Call-site import: keeps the pipeline -> perception coupling
        # one-directional and avoids any chance of an import-time cycle
        # if pipeline.config ever needs a perception type later.
        from pipeline.config import PERSONA_IDS

        if persona_id not in PERSONA_IDS:
            raise ValueError(
                f"Unknown persona_id: {persona_id}. Expected one of {PERSONA_IDS}"
            )
        self.persona_id = persona_id
        self.path = (
            Path(path)
            if path is not None
            else DATA_DIR / f"cue_log_{persona_id}.jsonl"
        )
        self.replay = replay

    def stream(self) -> Iterator[CueEvent]:
        """Yield CueEvent instances.

        If `self.path` exists and is non-empty, parse JSONL
        `{"ts": <unix_seconds>, "cue": "<label>"}` lines. Otherwise
        yield the canonical 8-event default sequence stamped at
        5-second intervals starting from `time.time()`.

        When `self.replay` is True, sleep until each event's wall
        time (real-time playback). When False (default — used by
        unit tests and Phase 4 eval), yield immediately.
        """
        if self.path.exists() and self.path.stat().st_size > 0:
            yield from self._stream_from_file()
        else:
            yield from self._stream_inline_default()

    # -- internal --

    def _stream_from_file(self) -> Iterator[CueEvent]:
        with open(self.path) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                rec = json.loads(line)
                ts_ms = int(float(rec["ts"]) * 1000)
                label = str(rec["cue"])
                if self.replay:
                    wait_s = (ts_ms / 1000.0) - time.time()
                    if wait_s > 0:
                        time.sleep(wait_s)
                yield CueEvent(label=label, ts_ms=ts_ms)

    def _stream_inline_default(self) -> Iterator[CueEvent]:
        t0 = time.time()
        for i, label in enumerate(DEFAULT_INLINE_SEQUENCE):
            ts_s = t0 + i * _DEFAULT_INTERVAL_S
            ts_ms = int(ts_s * 1000)
            if self.replay:
                wait_s = ts_s - time.time()
                if wait_s > 0:
                    time.sleep(wait_s)
            yield CueEvent(label=label, ts_ms=ts_ms)
