"""Folder route tests.

We monkeypatch pipeline.ingest.ingest_folder to a stub that emits two
fake IngestProgress events, then asserts the bind -> status -> list
flow against the in-memory deps store. No real filesystem walk, no
chroma_db writes.
"""
from __future__ import annotations

import time

from backend.api.routes import folders as folders_route
from pipeline import ingest


def _fake_ingest_folder(abs_path, folder_slug, *, embedder_name=None, progress_cb=None):
    if progress_cb is not None:
        progress_cb(ingest.IngestProgress(ingest.IngestPhase.READING, "fake start", 0.0))
        progress_cb(ingest.IngestProgress(ingest.IngestPhase.DONE, "fake end", 1.0))
    return ingest.IngestResult(
        folder_slug=folder_slug,
        abs_path=str(abs_path),
        file_count=0,
        chunk_count=0,
        classified_count=0,
        cached_chunk_count=0,
        collections_written=[],
    )


def test_bind_kicks_off_ingest_and_status_is_readable(client, monkeypatch, tmp_path):
    monkeypatch.setattr(folders_route.ingest, "ingest_folder", _fake_ingest_folder)

    folder = tmp_path / "myaac"
    folder.mkdir()

    r = client.post(
        "/api/folders/bind",
        json={"abs_path": str(folder), "folder_slug": "myaac"},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["folder_slug"] == "myaac"
    assert body["abs_path"] == str(folder)
    job_id = body["job_id"]
    assert job_id

    # The daemon thread should reach the DONE event within a beat.
    deadline = time.time() + 2.0
    last = None
    while time.time() < deadline:
        s = client.get(f"/api/folders/myaac/ingest-status/{job_id}")
        assert s.status_code == 200, s.text
        last = s.json()
        if last["phase"] == "done":
            break
        time.sleep(0.05)
    assert last is not None and last["phase"] == "done", last


def test_list_folders_returns_registered(client, monkeypatch, tmp_path):
    monkeypatch.setattr(folders_route.ingest, "ingest_folder", _fake_ingest_folder)
    folder = tmp_path / "alpha"
    folder.mkdir()

    client.post(
        "/api/folders/bind",
        json={"abs_path": str(folder), "folder_slug": "alpha"},
    )

    r = client.get("/api/folders")
    assert r.status_code == 200
    listed = r.json()
    assert any(entry["folder_slug"] == "alpha" for entry in listed)


def test_status_unknown_job_is_404(client):
    r = client.get("/api/folders/nope/ingest-status/missing-id")
    assert r.status_code == 404
