"""Data access layer for Phase 1. Reads JSON files mirrored from Milestone2/data/."""
import json
import os
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_profile(persona_id: str) -> dict[str, Any]:
    """Load one persona profile JSON. persona_id e.g. 'aac_user_01'."""
    if persona_id not in {"aac_user_01", "aac_user_02", "aac_user_03"}:
        raise ValueError(f"Unknown persona_id: {persona_id}")
    path = DATA_DIR / f"profile_{persona_id}.json"
    with open(path) as f:
        return json.load(f)


def load_memories(persona_id: str | None = None) -> dict[str, list[dict]] | list[dict]:
    """Load 75-doc memory corpus. If persona_id is given, returns just that persona's list of {bucket, text, id}."""
    path = DATA_DIR / "all_memories.json"
    with open(path) as f:
        all_mems = json.load(f)
    if persona_id is None:
        return all_mems
    if persona_id not in all_mems:
        raise ValueError(f"Unknown persona_id: {persona_id}")
    return all_mems[persona_id]


def load_eval_queries(persona_id: str | None = None) -> dict[str, list[dict]] | list[dict]:
    """Load 60 labelled eval queries. Each query has keys: query, intent, bucket, expected_keywords."""
    path = DATA_DIR / "eval_queries.json"
    with open(path) as f:
        all_q = json.load(f)
    if persona_id is None:
        return all_q
    if persona_id not in all_q:
        raise ValueError(f"Unknown persona_id: {persona_id}")
    return all_q[persona_id]
