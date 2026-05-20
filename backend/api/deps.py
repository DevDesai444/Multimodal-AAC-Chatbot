"""Shared in-memory state for the backend routes.

Three stores live here so routes and tests can monkeypatch them in one
place:

* `INGEST_JOBS` — {(slug, job_id): latest IngestProgress dict}. The
  /folders bind handler creates a job_id; the background thread writes
  the most recent progress event into this map; the status route reads
  it.
* `SESSION_PREFERRED` — {slug: list[(query_emb, response_emb)]}. BON-02
  accept events append (np.ndarray, np.ndarray) tuples here; respond
  reads the list for the same slug and passes it through to
  pipeline.respond.
* `FOLDER_LABELS` — {slug: abs_path} mirror of pipeline.data_loader's
  registry, kept locally so the /folders list route doesn't need to
  walk the filesystem.
"""
from __future__ import annotations

from threading import Lock
from typing import Any

INGEST_JOBS: dict[tuple[str, str], dict[str, Any]] = {}
SESSION_PREFERRED: dict[str, list[tuple[Any, Any]]] = {}
FOLDER_LABELS: dict[str, str] = {}

_LOCK = Lock()


def lock() -> Lock:
    """Single process-wide lock guarding the three dicts above."""
    return _LOCK
