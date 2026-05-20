from __future__ import annotations

from fastapi import APIRouter

from backend.api.schemas import PriorsSnapshot
from pipeline import orchestrator

router = APIRouter(prefix="/priors", tags=["priors"])


@router.get("/{slug}", response_model=PriorsSnapshot)
def priors(slug: str) -> PriorsSnapshot:
    snap = orchestrator.snapshot_priors(slug)
    return PriorsSnapshot(folder_slug=slug, priors=snap)
