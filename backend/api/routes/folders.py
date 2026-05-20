"""Folder bind / list / ingest-status routes.

Bind registers the slug with pipeline.data_loader and kicks off
pipeline.ingest.ingest_folder in a daemon thread. The thread reports
progress via a callback that writes the latest IngestProgress dict
into backend.api.deps.INGEST_JOBS keyed by (slug, job_id). The status
route returns whatever is currently in that slot.
"""
from __future__ import annotations

import logging
import uuid
from threading import Thread

from fastapi import APIRouter, HTTPException

from backend.api import deps
from backend.api.schemas import (
    BindFolderRequest,
    BindFolderResponse,
    FolderEntry,
    IngestStatusResponse,
)
from pipeline import data_loader, ingest

router = APIRouter(prefix="/folders", tags=["folders"])

_logger = logging.getLogger("backend.folders")


def _run_ingest(abs_path: str, slug: str, job_id: str) -> None:
    """Background-thread target. Writes IngestProgress events into
    deps.INGEST_JOBS[(slug, job_id)] as dicts."""
    key = (slug, job_id)

    def cb(progress: ingest.IngestProgress) -> None:
        with deps.lock():
            deps.INGEST_JOBS[key] = progress.as_dict()

    try:
        ingest.ingest_folder(abs_path, slug, progress_cb=cb)
    except Exception as exc:  # noqa: BLE001
        _logger.exception("ingest failed for %s", slug)
        with deps.lock():
            deps.INGEST_JOBS[key] = {
                "phase": "error",
                "detail": str(exc),
                "pct": 1.0,
            }


@router.post("/bind", response_model=BindFolderResponse)
def bind_folder(req: BindFolderRequest) -> BindFolderResponse:
    data_loader.register_folder(req.folder_slug, req.abs_path)
    job_id = uuid.uuid4().hex
    key = (req.folder_slug, job_id)
    with deps.lock():
        deps.FOLDER_LABELS[req.folder_slug] = req.abs_path
        deps.INGEST_JOBS[key] = {
            "phase": ingest.IngestPhase.READING.value,
            "detail": "queued",
            "pct": 0.0,
        }
    Thread(
        target=_run_ingest,
        args=(req.abs_path, req.folder_slug, job_id),
        daemon=True,
    ).start()
    return BindFolderResponse(
        folder_slug=req.folder_slug,
        abs_path=req.abs_path,
        job_id=job_id,
    )


@router.get("", response_model=list[FolderEntry])
def list_folders() -> list[FolderEntry]:
    registered = data_loader.registered_folders()
    return [
        FolderEntry(folder_slug=slug, abs_path=str(path))
        for slug, path in sorted(registered.items())
    ]


@router.get(
    "/{slug}/ingest-status/{job_id}",
    response_model=IngestStatusResponse,
)
def ingest_status(slug: str, job_id: str) -> IngestStatusResponse:
    with deps.lock():
        progress = deps.INGEST_JOBS.get((slug, job_id))
    if progress is None:
        raise HTTPException(status_code=404, detail="unknown job_id")
    return IngestStatusResponse(
        folder_slug=slug,
        job_id=job_id,
        phase=progress["phase"],
        detail=progress["detail"],
        pct=progress["pct"],
    )
