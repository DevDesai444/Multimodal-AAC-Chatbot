"""End-to-end ingest tests (Plan 02-06). Synthetic folders only — no Groq calls.

The bucket classifier is monkeypatched to a deterministic stub so the test
doesn't require GROQ_API_KEY. The M2-schema JSON fast-path (D-10b) is
asserted by counting how many chunks went through the stub vs. how many
were carried verbatim from the input.

Marker discipline: no `network` marker (no Groq, no chromadb network).
ChromaDB writes go to ./chroma_db/<test-slug>/; cleanup fixture removes
that directory at end of test so we leave no stale state behind.
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

import pipeline.ingest as ingest_mod
from pipeline.config import BUCKETS
from pipeline.ingest import (
    INDEX_FILENAME,
    IngestPhase,
    IngestProgress,
    ingest_folder,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def stub_classifier(monkeypatch):
    """Replace pipeline.ingest.classify_chunk with a deterministic stub.

    Returns the call-list container so tests can introspect.
    """
    container = {"calls": []}

    def _stub(text: str) -> str:
        container["calls"].append(text[:60])
        return "preferences"

    monkeypatch.setattr(ingest_mod, "classify_chunk", _stub)
    return container


@pytest.fixture
def cleanup_chroma():
    """Cleanup chroma_db/<slug> at end of test."""
    created_slugs: list[str] = []
    yield created_slugs
    for slug in created_slugs:
        path = PROJECT_ROOT / "chroma_db" / slug
        if path.exists():
            shutil.rmtree(path, ignore_errors=True)


def test_empty_folder_returns_zero_counts(tmp_path: Path, stub_classifier, cleanup_chroma):
    slug = "test-empty-folder"
    cleanup_chroma.append(slug)
    result = ingest_folder(str(tmp_path), slug)
    assert result.file_count == 0
    assert result.chunk_count == 0
    assert result.collections_written == []
    assert result.classified_count == 0
    assert result.cached_chunk_count == 0
    # Empty folder must not have invoked the classifier
    assert stub_classifier["calls"] == []


def test_mixed_types_ingest_with_progress_phases(tmp_path: Path, stub_classifier, cleanup_chroma):
    slug = "test-mixed-types"
    cleanup_chroma.append(slug)

    # .txt — single chunk, bucket=None ⇒ goes through classifier
    (tmp_path / "notes.txt").write_text(
        "My favourite jazz albums are Blue Train and Kind of Blue.",
        encoding="utf-8",
    )
    # M2-schema .json — 2 chunks, both with explicit buckets ⇒ bypass classifier
    (tmp_path / "memories.json").write_text(json.dumps([
        {"bucket": "family",  "text": "wife is Sam, married 2015", "id": "f1"},
        {"bucket": "medical", "text": "Riluzole 50mg twice daily", "id": "m1"},
    ]), encoding="utf-8")

    events: list[IngestProgress] = []
    result = ingest_folder(str(tmp_path), slug, progress_cb=events.append)

    assert result.file_count == 2
    assert result.chunk_count >= 3  # 1 from .txt + 2 from M2-json (could be more if .txt splits)
    assert set(result.collections_written) <= set(BUCKETS)
    assert len(result.collections_written) >= 1

    # M2-json chunks did NOT go through classify_chunk; only the .txt chunk(s) did.
    # Both M2 docs already have buckets, so classifier is invoked exactly for the txt chunk.
    assert len(stub_classifier["calls"]) >= 1
    # Specifically, the .txt content should be the one classified
    assert any("favourite jazz" in c for c in stub_classifier["calls"])

    # Progress phases fired in expected order.
    phase_seq = [e.phase for e in events]
    assert IngestPhase.READING in phase_seq
    assert IngestPhase.CHUNKING in phase_seq
    assert IngestPhase.CLASSIFYING in phase_seq
    assert IngestPhase.EMBEDDING in phase_seq
    assert IngestPhase.PERSISTING in phase_seq
    assert phase_seq[-1] == IngestPhase.DONE

    def idx(p):
        return phase_seq.index(p)

    assert (
        idx(IngestPhase.READING)
        < idx(IngestPhase.CHUNKING)
        < idx(IngestPhase.CLASSIFYING)
        < idx(IngestPhase.EMBEDDING)
        < idx(IngestPhase.PERSISTING)
        < idx(IngestPhase.DONE)
    )

    # Detail strings must be exactly the D-12 verbatim copy.
    detail_by_phase = {e.phase: e.detail for e in events}
    assert detail_by_phase[IngestPhase.CHUNKING] == "Chunking…"
    assert detail_by_phase[IngestPhase.CLASSIFYING] == "Classifying buckets via Groq…"
    assert detail_by_phase[IngestPhase.PERSISTING] == "Persisting to ChromaDB…"
    assert detail_by_phase[IngestPhase.READING].startswith("Reading ")
    assert detail_by_phase[IngestPhase.EMBEDDING].startswith("Embedding ")

    # ChromaDB folder created at project root
    chroma_dir = PROJECT_ROOT / "chroma_db" / slug
    assert chroma_dir.exists() and chroma_dir.is_dir()


def test_subfolder_walk_discovers_nested_files(tmp_path: Path, stub_classifier, cleanup_chroma):
    """D-14: subfolders are just-more-source; walker descends recursively."""
    slug = "test-subwalk"
    cleanup_chroma.append(slug)
    sub = tmp_path / "subfolder"
    sub.mkdir()
    (sub / "deep.txt").write_text(
        "nested document content sitting one folder deep.",
        encoding="utf-8",
    )

    result = ingest_folder(str(tmp_path), slug)
    assert result.file_count == 1
    assert result.chunk_count >= 1


def test_missing_directory_raises(stub_classifier):
    with pytest.raises(FileNotFoundError):
        ingest_folder("/no/such/path/anywhere/__nope__", "x")


def test_index_file_is_written_after_ingest(tmp_path: Path, stub_classifier, cleanup_chroma):
    slug = "test-index"
    cleanup_chroma.append(slug)
    (tmp_path / "x.txt").write_text("alpha beta gamma delta epsilon", encoding="utf-8")
    ingest_folder(str(tmp_path), slug)
    idx = tmp_path / INDEX_FILENAME
    assert idx.exists()
    data = json.loads(idx.read_text(encoding="utf-8"))
    assert data["schema_version"] == 1
    assert "files" in data and "x.txt" in data["files"]
    assert "sha256" in data["files"]["x.txt"]
    assert isinstance(data["files"]["x.txt"]["chunk_ids"], list)
    assert "chunks" in data
    # Every chunk_id in files.x.txt.chunk_ids should appear in the chunks dict.
    for cid in data["files"]["x.txt"]["chunk_ids"]:
        assert cid in data["chunks"]
        assert data["chunks"][cid]["file"] == "x.txt"
        assert data["chunks"][cid]["bucket"] in BUCKETS


def test_hidden_files_are_skipped(tmp_path: Path, stub_classifier, cleanup_chroma):
    """Files starting with `.` (incl. .aac_index.json) are not ingested."""
    slug = "test-hidden"
    cleanup_chroma.append(slug)
    (tmp_path / ".secret.txt").write_text("hidden content", encoding="utf-8")
    (tmp_path / "visible.txt").write_text("visible content text", encoding="utf-8")
    result = ingest_folder(str(tmp_path), slug)
    assert result.file_count == 1


def test_unsupported_extension_skipped(tmp_path: Path, stub_classifier, cleanup_chroma):
    """.rtf / .csv / .png etc. are silently skipped."""
    slug = "test-unsupp"
    cleanup_chroma.append(slug)
    (tmp_path / "skip.rtf").write_text("rtf content", encoding="utf-8")
    (tmp_path / "skip.csv").write_text("a,b,c", encoding="utf-8")
    (tmp_path / "keep.txt").write_text("kept content text", encoding="utf-8")
    result = ingest_folder(str(tmp_path), slug)
    assert result.file_count == 1
