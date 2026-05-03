"""Unit tests for perception.simulated_cue (CUE-05).

Synthetic JSONL files written into pytest tmp_path. No live wall-clock
sleeps (replay=False).
"""
from __future__ import annotations

import json

import pytest

from perception.simulated_cue import (
    DEFAULT_INLINE_SEQUENCE,
    SimulatedCueSource,
)
from perception.types import CueEvent


def test_arbitrary_persona_id_does_not_raise():
    """Post-pivot Plan 02-09 follow-up: SimulatedCueSource accepts ANY
    folder slug (Jeet's was 'jeet'); the previous 3-persona allowlist
    that crashed user-bound folders is removed."""
    src = SimulatedCueSource("jeet")            # arbitrary user-folder slug
    assert src.persona_id == "jeet"
    src2 = SimulatedCueSource("dev-desai")      # another arbitrary slug
    assert src2.persona_id == "dev-desai"
    src3 = SimulatedCueSource("aac_user_99")    # previously raised
    assert src3.persona_id == "aac_user_99"


def test_known_persona_id_constructs():
    src = SimulatedCueSource("aac_user_01")
    assert src.persona_id == "aac_user_01"
    assert src.replay is False


def test_default_inline_sequence_yielded_when_no_file(tmp_path):
    # Point at a path that does not exist
    path = tmp_path / "no_such.jsonl"
    src = SimulatedCueSource("aac_user_01", path=path)
    events = list(src.stream())
    # Expanded post-pivot: 16 events @ 4s spacing (was 8 @ 5s)
    assert len(events) == 16
    assert [e.label for e in events] == DEFAULT_INLINE_SEQUENCE
    assert all(isinstance(e, CueEvent) for e in events)
    # Each event 4 s apart in ms
    deltas = [
        events[i + 1].ts_ms - events[i].ts_ms for i in range(len(events) - 1)
    ]
    assert all(d == 4000 for d in deltas), f"deltas={deltas}"


def test_default_inline_sequence_covers_all_cue_labels():
    """Post-pivot expanded sequence: every label in CUE_LABELS appears at
    least twice across the 16 events. This is what gives the demo a
    'noticeably richer' Simulated cue log feel."""
    from pipeline.config import CUE_LABELS
    counts = {label: DEFAULT_INLINE_SEQUENCE.count(label) for label in CUE_LABELS}
    for label, n in counts.items():
        assert n >= 2, f"label {label!r} appears only {n}× in default sequence"
    assert len(DEFAULT_INLINE_SEQUENCE) == 16


def test_jsonl_file_parsed_when_present(tmp_path):
    path = tmp_path / "cue_log_aac_user_01.jsonl"
    records = [
        {"ts": 1700000000.0, "cue": "thumbs_up"},
        {"ts": 1700000003.5, "cue": "smile"},
        {"ts": 1700000010.0, "cue": "head_shake"},
    ]
    with open(path, "w") as f:
        for r in records:
            f.write(json.dumps(r) + "\n")
    src = SimulatedCueSource("aac_user_01", path=path)
    events = list(src.stream())
    assert len(events) == 3
    assert events[0].label == "thumbs_up"
    assert events[0].ts_ms == 1700000000000
    assert events[1].label == "smile"
    assert events[1].ts_ms == 1700000003500
    assert events[2].label == "head_shake"
    assert events[2].ts_ms == 1700000010000


def test_blank_lines_in_jsonl_skipped(tmp_path):
    path = tmp_path / "log.jsonl"
    path.write_text(
        "\n"
        + json.dumps({"ts": 1.0, "cue": "neutral"})
        + "\n\n"
        + json.dumps({"ts": 2.0, "cue": "smile"})
        + "\n"
    )
    src = SimulatedCueSource("aac_user_01", path=path)
    events = list(src.stream())
    assert len(events) == 2
    assert [e.label for e in events] == ["neutral", "smile"]


def test_empty_jsonl_falls_back_to_default(tmp_path):
    # Empty file ⇒ stat().st_size == 0 ⇒ inline default
    path = tmp_path / "empty.jsonl"
    path.touch()
    src = SimulatedCueSource("aac_user_01", path=path)
    events = list(src.stream())
    assert len(events) == 16  # post-pivot expanded sequence
    assert [e.label for e in events] == DEFAULT_INLINE_SEQUENCE


@pytest.mark.parametrize("persona_id", ["aac_user_01", "aac_user_02", "aac_user_03"])
def test_each_known_persona_id(persona_id):
    SimulatedCueSource(persona_id)  # should not raise
