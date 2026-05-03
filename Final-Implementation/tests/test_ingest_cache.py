"""Cache round-trip tests for pipeline.ingest (Plan 02-06; D-13).

Covers: first-ingest writes cache; second ingest with unchanged files is
free (zero classifier calls); modified file triggers re-process; added
file appended; corrupt / wrong-schema cache treated as empty.

No Groq calls — classify_chunk is stubbed via monkeypatch.

Note: pytest does NOT auto-import fixtures across files unless they're
in conftest.py. The stub_classifier and cleanup_chroma fixtures are
re-declared here so this module is self-contained without touching
conftest.py.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import pipeline.ingest as ingest_mod
from pipeline.ingest import (
    INDEX_FILENAME,
    INDEX_SCHEMA_VERSION,
    ingest_folder,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def stub_classifier(monkeypatch):
    container = {"calls": 0}

    def _stub(text: str) -> str:
        container["calls"] += 1
        return "preferences"

    monkeypatch.setattr(ingest_mod, "classify_chunk", _stub)
    return container


@pytest.fixture
def cleanup_chroma():
    created_slugs: list[str] = []
    yield created_slugs
    for slug in created_slugs:
        path = PROJECT_ROOT / "chroma_db" / slug
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)


def test_second_ingest_is_cache_only_when_files_unchanged(
    tmp_path: Path, stub_classifier, cleanup_chroma,
):
    """First ingest classifies; second ingest with unchanged content does NOT
    invoke the classifier and reports cached_chunk_count == chunk_count."""
    slug = "test-cache-hit"
    cleanup_chroma.append(slug)
    (tmp_path / "foo.txt").write_text("alpha beta gamma delta epsilon", encoding="utf-8")

    r1 = ingest_folder(str(tmp_path), slug)
    classifier_calls_first = stub_classifier["calls"]
    assert classifier_calls_first >= 1, "First ingest must invoke classifier on bucket=None chunks"
    assert r1.classified_count >= 1
    assert r1.cached_chunk_count == 0

    # Reset call counter; second ingest should be cache-only.
    stub_classifier["calls"] = 0
    r2 = ingest_folder(str(tmp_path), slug)
    assert stub_classifier["calls"] == 0, "Cache hit must skip the classifier entirely"
    assert r2.classified_count == 0
    assert r2.cached_chunk_count == r2.chunk_count
    assert r2.chunk_count == r1.chunk_count


def test_modified_file_triggers_reclassification(
    tmp_path: Path, stub_classifier, cleanup_chroma,
):
    slug = "test-cache-mod"
    cleanup_chroma.append(slug)
    f = tmp_path / "doc.txt"
    f.write_text("first content text", encoding="utf-8")
    ingest_folder(str(tmp_path), slug)

    stub_classifier["calls"] = 0
    f.write_text("second content totally different from first", encoding="utf-8")
    r2 = ingest_folder(str(tmp_path), slug)
    assert stub_classifier["calls"] >= 1, "Modified file must re-trigger classification"
    assert r2.classified_count >= 1


def test_added_file_is_appended_unchanged_files_use_cache(
    tmp_path: Path, stub_classifier, cleanup_chroma,
):
    """When a new file is added to the folder, only the new file's chunks
    go through the classifier; unchanged files are served from cache."""
    slug = "test-cache-add"
    cleanup_chroma.append(slug)
    (tmp_path / "first.txt").write_text("first file content text", encoding="utf-8")
    r1 = ingest_folder(str(tmp_path), slug)
    chunks_first = r1.chunk_count

    stub_classifier["calls"] = 0
    (tmp_path / "second.txt").write_text("second file added later text", encoding="utf-8")
    r2 = ingest_folder(str(tmp_path), slug)
    assert r2.file_count == 2
    assert r2.chunk_count >= chunks_first + 1
    # Only the new file should have been classified.
    assert stub_classifier["calls"] >= 1
    # Old file's chunks should be reported as cached.
    assert r2.cached_chunk_count >= chunks_first


def test_corrupt_index_treated_as_empty_cache(
    tmp_path: Path, stub_classifier, cleanup_chroma,
):
    """Threat T-02-06-01: malformed .aac_index.json must not crash ingest."""
    slug = "test-cache-corrupt"
    cleanup_chroma.append(slug)
    (tmp_path / "doc.txt").write_text("alpha bravo charlie", encoding="utf-8")
    (tmp_path / INDEX_FILENAME).write_text("{not valid json at all", encoding="utf-8")
    r = ingest_folder(str(tmp_path), slug)
    assert r.classified_count >= 1, "Corrupt cache must NOT block re-classification"
    # Cache file is rewritten with the correct schema version.
    new_data = json.loads((tmp_path / INDEX_FILENAME).read_text(encoding="utf-8"))
    assert new_data["schema_version"] == INDEX_SCHEMA_VERSION


def test_schema_version_mismatch_treated_as_empty_cache(
    tmp_path: Path, stub_classifier, cleanup_chroma,
):
    """Threat T-02-06-01: stale schema_version must be treated as empty cache."""
    slug = "test-cache-schema"
    cleanup_chroma.append(slug)
    (tmp_path / "doc.txt").write_text("alpha bravo charlie", encoding="utf-8")
    (tmp_path / INDEX_FILENAME).write_text(
        json.dumps({"schema_version": 99, "files": {}, "chunks": {}}),
        encoding="utf-8",
    )
    r = ingest_folder(str(tmp_path), slug)
    assert r.classified_count >= 1
    new_data = json.loads((tmp_path / INDEX_FILENAME).read_text(encoding="utf-8"))
    assert new_data["schema_version"] == INDEX_SCHEMA_VERSION


def test_cache_preserves_chunk_buckets_across_reopens(
    tmp_path: Path, stub_classifier, cleanup_chroma,
):
    """The bucket assigned on first ingest is the same one served from cache
    on the second ingest — no drift across re-opens."""
    from pipeline.config import BUCKETS

    slug = "test-cache-stable-bucket"
    cleanup_chroma.append(slug)
    (tmp_path / "doc.txt").write_text("recurring text content stays the same", encoding="utf-8")

    ingest_folder(str(tmp_path), slug)
    first_index = json.loads((tmp_path / INDEX_FILENAME).read_text(encoding="utf-8"))
    first_buckets = {cid: rec["bucket"] for cid, rec in first_index["chunks"].items()}
    assert all(b in BUCKETS for b in first_buckets.values())

    # Second ingest: stub returns the SAME label, but cache should bypass it
    # entirely, so even if the stub returned something different, the cached
    # bucket would survive. We assert the file-level chunk_id stays stable.
    ingest_folder(str(tmp_path), slug)
    second_index = json.loads((tmp_path / INDEX_FILENAME).read_text(encoding="utf-8"))
    second_buckets = {cid: rec["bucket"] for cid, rec in second_index["chunks"].items()}
    # All previously-seen chunk_ids retain their bucket assignment.
    for cid, b in first_buckets.items():
        assert second_buckets.get(cid) == b
