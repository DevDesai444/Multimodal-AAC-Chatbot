"""JSON chunker M2-fast-path tests (Plan 02-05; D-10b).

Real-fixture parity test (`test_real_fixture_is_m2_fast_path`) is
conditional on the per-folder fixture layout existing — that fixture is
written by sibling Plan 02-02 and may not exist in this worktree.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from pipeline.chunkers.json_chunker import chunk_json


def test_shape_a_list_of_m2_docs(tmp_path: Path):
    p = tmp_path / "memories.json"
    p.write_text(json.dumps([
        {"bucket": "family", "text": "wife works at OHSU", "id": "1"},
        {"bucket": "medical", "text": "Riluzole 50mg", "id": "2"},
    ]), encoding="utf-8")
    chunks = list(chunk_json(p))
    assert [c["bucket"] for c in chunks] == ["family", "medical"]
    assert [c["text"] for c in chunks] == ["wife works at OHSU", "Riluzole 50mg"]
    assert all(c["page"] is None and c["file"] == "memories.json" for c in chunks)


def test_shape_b_dict_keyed_by_persona(tmp_path: Path):
    p = tmp_path / "all.json"
    p.write_text(json.dumps({
        "aac_user_01": [{"bucket": "social", "text": "book club", "id": "1"}],
        "aac_user_02": [{"bucket": "preferences", "text": "loves jazz", "id": "2"}],
    }), encoding="utf-8")
    chunks = list(chunk_json(p))
    buckets = sorted(c["bucket"] for c in chunks)
    assert buckets == ["preferences", "social"]


def test_shape_c_dict_keyed_by_bucket(tmp_path: Path):
    p = tmp_path / "bucketed.json"
    p.write_text(json.dumps({
        "family":  [{"text": "Sam is wife", "id": "1"}],
        "medical": [{"text": "BiPAP at night", "id": "2"}],
    }), encoding="utf-8")
    chunks = list(chunk_json(p))
    found = {(c["bucket"], c["text"]) for c in chunks}
    assert ("family", "Sam is wife") in found
    assert ("medical", "BiPAP at night") in found


def _real_fixture_path() -> Path:
    return Path(__file__).resolve().parent.parent / "data" / "aac_user_01" / "memories.json"


@pytest.mark.skipif(
    not _real_fixture_path().exists(),
    reason="Plan 02-02 per-folder fixture data/aac_user_01/memories.json not yet present in this worktree",
)
def test_real_fixture_is_m2_fast_path():
    """The Plan-02-02 fixture memories.json must be detected as M2-shape A."""
    p = _real_fixture_path()
    chunks = list(chunk_json(p))
    assert len(chunks) == 25
    assert all(c["bucket"] in {"family", "medical", "daily_routine", "preferences", "social"} for c in chunks)
