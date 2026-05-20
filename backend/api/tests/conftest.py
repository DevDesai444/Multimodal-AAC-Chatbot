"""Shared fixtures for backend route tests.

`client` returns a FastAPI TestClient bound to backend.api.main.app, and
also clears the in-memory deps maps + the pipeline.data_loader registry
between tests so per-test monkeypatches don't leak.
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.api import deps
from backend.api.main import app
from pipeline import data_loader


@pytest.fixture
def client():
    with deps.lock():
        deps.INGEST_JOBS.clear()
        deps.SESSION_PREFERRED.clear()
        deps.FOLDER_LABELS.clear()
    data_loader._FOLDER_REGISTRY.clear()
    with TestClient(app) as c:
        yield c
