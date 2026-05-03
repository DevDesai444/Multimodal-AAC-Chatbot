"""Per-folder fixtures regression test (post-pivot product surface).

Validates the layout produced by Plan 02-02 Task 1 — `data/aac_user_0{1,2,3}/`
each containing `profile.json`, `memories.json`, and `eval_queries.json` —
and asserts the M2-schema invariants the JSON ingest fast-path (D-10b) and
the eval harness (Phase 4) depend on.

This test does NOT touch Groq / cv2 / mediapipe / chromadb. It runs in the
`--smoke-offline` default mode and uses no markers.

REQ-IDs validated indirectly:
  - UI-01 post-pivot: folder-driven AAC product surface (folder_slug ↔ display_name binding)
  - D-03: display_name precedence
  - D-10b: M2-schema JSON files bypass LLM classification (the fast-path detects this exact shape)
  - D-17: profile.json schema is fully optional + forgiving
"""
from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

import pytest

from pipeline.config import BUCKETS, CUE_LABELS

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

EXPECTED_DISPLAY_NAMES = {
    "aac_user_01": "Alex Carter",
    "aac_user_02": "Maria Santos",
    "aac_user_03": "Jamie Park",
}


@pytest.mark.parametrize("slug", ["aac_user_01", "aac_user_02", "aac_user_03"])
def test_profile_has_display_name(slug):
    """D-03: every fixture profile carries display_name; titlecased fallback never needed."""
    path = DATA_DIR / slug / "profile.json"
    assert path.exists(), f"{path} missing"
    p = json.loads(path.read_text())
    assert isinstance(p.get("display_name"), str), f"{slug}: display_name must be a str"
    assert p["display_name"] == EXPECTED_DISPLAY_NAMES[slug]


@pytest.mark.parametrize("slug", ["aac_user_01", "aac_user_02", "aac_user_03"])
def test_memories_m2_schema(slug):
    """D-10b: memories.json is a top-level list of {bucket,text,id} — JSON fast-path bypasses LLM classify on this shape."""
    path = DATA_DIR / slug / "memories.json"
    m = json.loads(path.read_text())
    assert isinstance(m, list)
    assert len(m) == 25
    for doc in m:
        assert {"bucket", "text", "id"} <= set(doc.keys())
        assert doc["bucket"] in BUCKETS


@pytest.mark.parametrize("slug", ["aac_user_01", "aac_user_02", "aac_user_03"])
def test_memories_bucket_distribution(slug):
    """Bucket distribution invariant: 5 docs per bucket × 5 buckets = 25 docs total."""
    path = DATA_DIR / slug / "memories.json"
    m = json.loads(path.read_text())
    counts = Counter(d["bucket"] for d in m)
    assert counts == {b: 5 for b in BUCKETS}


@pytest.mark.parametrize("slug", ["aac_user_01", "aac_user_02", "aac_user_03"])
def test_eval_queries_shape(slug):
    """eval_queries.json is a list of 20 labelled queries with M2 schema."""
    path = DATA_DIR / slug / "eval_queries.json"
    q = json.loads(path.read_text())
    assert isinstance(q, list)
    assert len(q) == 20
    for item in q:
        assert {"query", "intent", "bucket", "expected_keywords"} <= set(item.keys())


@pytest.mark.parametrize("slug", ["aac_user_01", "aac_user_02", "aac_user_03"])
def test_profile_cue_calibration_complete(slug):
    """All 5 cue labels present in cue_calibration so the per-cue merge (D-15..D-18) finds a folder-supplied value for each."""
    path = DATA_DIR / slug / "profile.json"
    cal = json.loads(path.read_text()).get("cue_calibration", {})
    for cue in CUE_LABELS:
        assert cue in cal, f"{slug}: cue_calibration missing label {cue!r}"


def test_legacy_flat_files_removed():
    """Single source of truth: the old flat files must be gone after Task 1."""
    legacy = [
        "all_memories.json",
        "eval_queries.json",
        "profile_aac_user_01.json",
        "profile_aac_user_02.json",
        "profile_aac_user_03.json",
    ]
    for name in legacy:
        path = DATA_DIR / name
        assert not path.exists(), (
            f"Legacy flat file {path} still exists — should be removed after migration. "
            f"Per-folder copies are the single source of truth post-pivot."
        )
