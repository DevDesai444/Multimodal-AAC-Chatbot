"""JSONL-backed simulated cue source. Same iterator interface as the
live MediaPipe pipeline (Plan 02-03), so the Streamlit app can swap
sources transparently via the `cue_mode` toggle.

Implements CUE-05 from .planning/REQUIREMENTS.md.

File path resolution mirrors pipeline.data_loader. Per-persona JSONL
logs are looked up at `data/cue_log_<persona_id>.jsonl`; if no log
exists the inline default sequence is used.

Post-pivot Plan 02-09 follow-up: the previous 3-persona allowlist
guard was removed so user-bound folder slugs (e.g. `jeet`, `dev-desai`)
no longer crash SimulatedCueSource. Validation is now folder-existence
based via `data/cue_log_<slug>.jsonl` presence; unknown slugs fall
through to the inline default sequence (which is what the demo wants
anyway).

Default behaviour (no JSONL on disk): yield an inline 16-event
sequence at 4-second intervals exercising every cue in
pipeline.config.CUE_LABELS multiple times. The expanded sequence
gives a noticeably richer Simulated cue log mode for live demos
where the partner can submit ~30+ queries while the cues cycle.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Iterator, Optional

from perception.types import CueEvent

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Expanded 16-event default sequence, 4-second spacing.
# Covers all 6 CUE_LABELS at least 2x with realistic clusters
# (e.g. agreement burst: thumbs_up + smile; disagreement escalation:
# head_shake + head_nod_neg + thumbs_down). Long enough that a partner
# can submit ~30 queries before it loops back to the start.
DEFAULT_INLINE_SEQUENCE: list[str] = [
    "thumbs_up",     # 0s   — yes
    "smile",         # 4s   — warmth
    "neutral",       # 8s   — no constraint
    "head_shake",    # 12s  — no
    "head_nod_neg",  # 16s  — soft no
    "thumbs_down",   # 20s  — emphatic no (escalation)
    "thumbs_up",     # 24s  — recovery → yes
    "smile",         # 28s  — happy
    "neutral",       # 32s
    "head_shake",    # 36s  — no (cluster)
    "thumbs_down",   # 40s  — strong no (cluster)
    "head_nod_neg",  # 44s  — softer no
    "smile",         # 48s  — recovery
    "thumbs_up",     # 52s
    "neutral",       # 56s
    "smile",         # 60s
]
_DEFAULT_INTERVAL_S = 4.0


class SimulatedCueSource:
    """Yields CueEvent objects from a JSONL log or a hard-coded default."""

    def __init__(
        self,
        persona_id: str,
        path: Optional[Path] = None,
        replay: bool = False,
    ) -> None:
        # Post-pivot Plan 02-09 follow-up: NO allowlist check.
        # Arbitrary user-bound folder slugs are accepted; if there's no
        # cue_log_<slug>.jsonl on disk, the inline default sequence runs.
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
