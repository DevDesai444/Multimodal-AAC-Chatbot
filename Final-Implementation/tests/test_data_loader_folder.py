"""Per-folder data_loader regression test (Plan 02-07).

Validates the post-pivot folder-existence semantics + the Plan 02-02
fixture-folder happy path + the legacy aggregate shape preserved for
Phase 4 eval + the runtime registry pattern (BLOCKER 2 closure).

REQ-IDs touched: post-pivot UI-04 (orchestrator's respond() ultimately
goes through load_profile / load_memories).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import pipeline.data_loader as dl_mod
from pipeline.data_loader import (
    DATA_DIR,
    load_eval_queries,
    load_memories,
    load_profile,
    register_folder,
    unregister_folder,
    registered_folders,
)


# ---- Fixture-folder happy path ----------------------------------------

@pytest.mark.parametrize("slug,name", [
    ("aac_user_01", "Alex Carter"),
    ("aac_user_02", "Maria Santos"),
    ("aac_user_03", "Jamie Park"),
])
def test_fixture_profile_loads(slug, name):
    p = load_profile(slug)
    assert p["display_name"] == name


@pytest.mark.parametrize("slug", ["aac_user_01", "aac_user_02", "aac_user_03"])
def test_fixture_memories_returns_list_of_25(slug):
    m = load_memories(slug)
    assert isinstance(m, list)
    assert len(m) == 25


@pytest.mark.parametrize("slug", ["aac_user_01", "aac_user_02", "aac_user_03"])
def test_fixture_eval_queries_returns_list_of_20(slug):
    q = load_eval_queries(slug)
    assert isinstance(q, list)
    assert len(q) == 20


# ---- Legacy aggregate shape (Phase 4 eval depends on this) ------------

def test_load_memories_no_slug_returns_aggregate_dict():
    agg = load_memories()
    assert isinstance(agg, dict)
    assert set(agg.keys()) == {"aac_user_01", "aac_user_02", "aac_user_03"}
    for slug, docs in agg.items():
        assert isinstance(docs, list) and len(docs) == 25


def test_load_eval_queries_no_slug_returns_aggregate_dict():
    agg = load_eval_queries()
    assert isinstance(agg, dict)
    assert set(agg.keys()) == {"aac_user_01", "aac_user_02", "aac_user_03"}
    for slug, qs in agg.items():
        assert isinstance(qs, list) and len(qs) == 20


# ---- Folder-existence check ------------------------------------------

def test_missing_folder_raises_valueerror():
    # Pre-flight: ensure no leftover registration from another test
    unregister_folder("definitely_not_a_real_slug_12345")
    with pytest.raises(ValueError) as exc_info:
        load_profile("definitely_not_a_real_slug_12345")
    assert "Unknown folder slug" in str(exc_info.value)


# ---- Arbitrary folder via DATA_DIR monkeypatch (legacy path) ---------

def test_arbitrary_folder_works(tmp_path: Path, monkeypatch):
    """A user-supplied folder name resolved through the DATA_DIR fallback."""
    isolated_data = tmp_path / "data"
    custom = isolated_data / "dev-desai"
    custom.mkdir(parents=True)
    (custom / "profile.json").write_text(json.dumps({
        "display_name": "Dev Desai",
        "cue_calibration": {"thumbs_up": "go for it"},
    }), encoding="utf-8")
    (custom / "memories.json").write_text(json.dumps([
        {"bucket": "preferences", "text": "loves coffee", "id": "x1"},
    ]), encoding="utf-8")

    monkeypatch.setattr(dl_mod, "DATA_DIR", isolated_data)

    p = load_profile("dev-desai")
    assert p["display_name"] == "Dev Desai"
    assert p["cue_calibration"]["thumbs_up"] == "go for it"
    m = load_memories("dev-desai")
    assert isinstance(m, list)
    assert len(m) == 1
    assert m[0]["bucket"] == "preferences"


# ---- D-17: profile.json optional --------------------------------------

def test_profile_optional_returns_empty_dict(tmp_path: Path, monkeypatch):
    isolated_data = tmp_path / "data"
    custom = isolated_data / "no-profile-folder"
    custom.mkdir(parents=True)
    (custom / "memories.json").write_text(json.dumps([
        {"bucket": "family", "text": "x", "id": "1"},
    ]), encoding="utf-8")
    monkeypatch.setattr(dl_mod, "DATA_DIR", isolated_data)

    p = load_profile("no-profile-folder")
    assert p == {}


# ---- Empty folder cases -----------------------------------------------

def test_missing_memories_returns_empty_list(tmp_path: Path, monkeypatch):
    isolated_data = tmp_path / "data"
    custom = isolated_data / "no-memories"
    custom.mkdir(parents=True)
    (custom / "profile.json").write_text(json.dumps({"display_name": "X"}), encoding="utf-8")
    monkeypatch.setattr(dl_mod, "DATA_DIR", isolated_data)

    assert load_memories("no-memories") == []


def test_wrong_shape_memories_raises_typeerror(tmp_path: Path, monkeypatch):
    isolated_data = tmp_path / "data"
    custom = isolated_data / "wrong-shape"
    custom.mkdir(parents=True)
    (custom / "memories.json").write_text(json.dumps({"family": []}), encoding="utf-8")
    monkeypatch.setattr(dl_mod, "DATA_DIR", isolated_data)

    with pytest.raises(TypeError) as exc_info:
        load_memories("wrong-shape")
    assert "M2 schema" in str(exc_info.value) or "list" in str(exc_info.value)


# ---- Registry round-trip (BLOCKER 2 closure) -------------------------

def test_register_folder_round_trip(tmp_path: Path):
    """register_folder + load_profile resolves a user-bound folder OUTSIDE data/."""
    user_folder = tmp_path / "MyAAC"
    user_folder.mkdir()
    (user_folder / "profile.json").write_text(json.dumps({
        "display_name": "Test User",
        "cue_calibration": {"thumbs_up": "yes please"},
    }), encoding="utf-8")
    (user_folder / "memories.json").write_text(json.dumps([
        {"bucket": "preferences", "text": "likes tea", "id": "t1"},
    ]), encoding="utf-8")

    register_folder("test-user-slug", user_folder)
    try:
        # The registered slug resolves the user-supplied path WITHOUT looking
        # under DATA_DIR/test-user-slug/ (which doesn't exist).
        assert "test-user-slug" in registered_folders()
        p = load_profile("test-user-slug")
        assert p["display_name"] == "Test User"
        m = load_memories("test-user-slug")
        assert isinstance(m, list)
        assert len(m) == 1
    finally:
        unregister_folder("test-user-slug")


def test_n7_walkthrough_ingest_then_load_profile(tmp_path: Path):
    """N7 (Plan 02-10 walkthrough): bind a folder OUTSIDE data/ with a profile.json
    and confirm load_profile reads the profile from that path, NOT from data/<slug>/.

    This is the exact end-to-end scenario the plan-checker flagged as failing
    today: app.py records abs_path in folder_history.json but the orchestrator
    pipeline never reads abs_path back. Post-Plan-02-07: register_folder()
    closes the gap.
    """
    folder = tmp_path / "tmp-dev-aac"
    folder.mkdir()
    (folder / "profile.json").write_text(json.dumps({
        "display_name": "Tmp Dev AAC",
    }), encoding="utf-8")
    (folder / "memories.json").write_text(json.dumps([
        {"bucket": "family", "text": "x", "id": "1"},
    ]), encoding="utf-8")

    register_folder("tmp-dev-aac", folder)
    try:
        # MUST NOT raise ValueError — the registered abs_path is honored.
        p = load_profile("tmp-dev-aac")
        assert p["display_name"] == "Tmp Dev AAC"
        # MUST NOT have looked in data/tmp-dev-aac/ (which doesn't exist).
        assert not (DATA_DIR / "tmp-dev-aac").exists()
    finally:
        unregister_folder("tmp-dev-aac")


def test_registry_takes_precedence_over_data_dir(tmp_path: Path):
    """If a slug is BOTH registered AND present under DATA_DIR, registry wins."""
    other_folder = tmp_path / "Other"
    other_folder.mkdir()
    (other_folder / "profile.json").write_text(json.dumps({
        "display_name": "Override",
    }), encoding="utf-8")

    # aac_user_01 exists under DATA_DIR with display_name "Alex Carter"
    register_folder("aac_user_01", other_folder)
    try:
        p = load_profile("aac_user_01")
        # Registry wins: we see "Override", not the on-disk fixture's "Alex Carter"
        assert p["display_name"] == "Override"
    finally:
        unregister_folder("aac_user_01")
    # After unregister, the DATA_DIR fallback works again
    p2 = load_profile("aac_user_01")
    assert p2["display_name"] == "Alex Carter"


def test_registered_path_no_longer_on_disk_raises_clear_error(tmp_path: Path):
    """If a registered folder was deleted out from under us, surface a clear error."""
    register_folder("gone-slug", "/totally/nonexistent/path/xyz/abc")
    try:
        with pytest.raises(ValueError) as exc_info:
            load_profile("gone-slug")
        msg = str(exc_info.value).lower()
        assert "no longer exists" in msg or "re-bind" in msg or "re bind" in msg
    finally:
        unregister_folder("gone-slug")
