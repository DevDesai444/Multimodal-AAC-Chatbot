"""JSON chunker generic-path tests (Plan 02-05; D-10 fallback path)."""
from __future__ import annotations

import json
from pathlib import Path

from pipeline.chunkers.json_chunker import chunk_json


def test_non_m2_dict_flattens_with_bucket_none(tmp_path: Path):
    p = tmp_path / "notes.json"
    p.write_text(json.dumps({
        "hobbies": "hiking and painting",
        "favorite_movies": ["Inception", "The Wire"],
    }), encoding="utf-8")
    chunks = list(chunk_json(p))
    assert len(chunks) >= 1
    for c in chunks:
        assert c["bucket"] is None
        assert c["page"] is None
    combined = " ".join(c["text"] for c in chunks)
    assert "hiking and painting" in combined
    assert "Inception" in combined


def test_unknown_bucket_label_falls_through_to_generic(tmp_path: Path):
    """Shape-A-looking input with a bucket value outside BUCKETS must NOT take the fast-path."""
    p = tmp_path / "weird.json"
    p.write_text(json.dumps([{"bucket": "vacation", "text": "Paris", "id": "1"}]),
                 encoding="utf-8")
    chunks = list(chunk_json(p))
    # Falls through to generic; bucket field becomes None so bucket_classifier handles it.
    assert all(c["bucket"] is None for c in chunks)


def test_unparseable_json_yields_no_chunks(tmp_path: Path):
    p = tmp_path / "bad.json"
    p.write_text("{not valid json", encoding="utf-8")
    assert list(chunk_json(p)) == []
