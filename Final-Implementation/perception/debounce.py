"""Stateless debouncer over CueEvent streams.

Implements CUE-03 from .planning/REQUIREMENTS.md:
    Collapse runs of identical labels and suppress any new event
    whose ts_ms is within window_ms of the previous emitted event.

Pure-Python generator; no I/O. Unit-testable on synthetic event lists.
Default window: perception.config.DEBOUNCE_MS = 600 ms.
"""
from __future__ import annotations

from typing import Iterable, Iterator, Optional

from perception.config import DEBOUNCE_MS
from perception.types import CueEvent


def debounce(
    events: Iterable[CueEvent],
    window_ms: int = DEBOUNCE_MS,
) -> Iterator[CueEvent]:
    """Yield events with run-collapse + within-window suppression.

    Args:
        events: any iterable of CueEvent (list, generator, queue-drain).
        window_ms: minimum ms between consecutive emissions. Defaults
            to perception.config.DEBOUNCE_MS = 600.

    Yields:
        CueEvent in source order, with the rules above applied.
    """
    last_label: Optional[str] = None
    last_ts_ms: Optional[int] = None
    for ev in events:
        if last_label == ev.label:
            continue  # collapse run of identical labels
        if last_ts_ms is not None and (ev.ts_ms - last_ts_ms) < window_ms:
            continue  # suppress within window
        yield ev
        last_label = ev.label
        last_ts_ms = ev.ts_ms
