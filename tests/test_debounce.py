"""Unit tests for perception.debounce (CUE-03)."""
from __future__ import annotations

from perception.config import DEBOUNCE_MS
from perception.debounce import debounce
from perception.types import CueEvent


def test_empty_input_yields_nothing():
    assert list(debounce([])) == []


def test_single_event_passes_through():
    ev = CueEvent("smile", 0)
    assert list(debounce([ev])) == [ev]


def test_run_of_identical_labels_collapsed():
    events = [
        CueEvent("smile", 0),
        CueEvent("smile", 100),
        CueEvent("smile", 200),
    ]
    out = list(debounce(events))
    assert len(out) == 1
    assert out[0].ts_ms == 0


def test_within_window_different_label_suppressed():
    events = [
        CueEvent("smile", 0),
        CueEvent("thumbs_up", 100),  # within 600 ms ⇒ suppressed
    ]
    out = list(debounce(events))
    assert len(out) == 1
    assert out[0].label == "smile"


def test_outside_window_different_label_emitted():
    events = [
        CueEvent("smile", 0),
        CueEvent("thumbs_up", 700),  # 700 > 600 ⇒ emitted
    ]
    out = list(debounce(events))
    assert len(out) == 2
    assert [e.label for e in out] == ["smile", "thumbs_up"]


def test_at_window_boundary_suppressed():
    # Strictly less than window_ms is suppressed; exactly equal is emitted
    events = [
        CueEvent("smile", 0),
        CueEvent("thumbs_up", DEBOUNCE_MS),  # ts_b - ts_a == window_ms ⇒ NOT < window_ms ⇒ emit
    ]
    out = list(debounce(events))
    assert len(out) == 2


def test_custom_window_ms_overrides_default():
    events = [
        CueEvent("smile", 0),
        CueEvent("thumbs_up", 200),
    ]
    # window=100 means 200 ms gap is outside ⇒ both emit
    out = list(debounce(events, window_ms=100))
    assert len(out) == 2
    # window=300 means 200 ms gap is inside ⇒ second suppressed
    out = list(debounce(events, window_ms=300))
    assert len(out) == 1


def test_default_window_is_600_ms():
    # Belt-and-braces: ensure the imported default matches CONTEXT.md
    assert DEBOUNCE_MS == 600


def test_long_alternating_stream():
    events = [
        CueEvent("smile", 0),
        CueEvent("smile", 100),       # collapsed (run)
        CueEvent("thumbs_up", 700),   # emit (700 > 600)
        CueEvent("thumbs_up", 800),   # collapsed (run)
        CueEvent("smile", 900),       # suppressed (900 - 700 = 200 < 600)
        CueEvent("smile", 1500),      # emit (1500 - 700 = 800 > 600)
    ]
    out = list(debounce(events))
    assert [(e.label, e.ts_ms) for e in out] == [
        ("smile", 0),
        ("thumbs_up", 700),
        ("smile", 1500),
    ]
