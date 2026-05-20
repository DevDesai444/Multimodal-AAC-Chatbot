"""Data access layer (post-pivot Plan 02-07). Reads per-folder fixture layout
+ runtime slug -> abs_path registry for user-bound folders outside `data/`.

Post-pivot, every AAC user is a local folder. Each folder contains:

    <folder_root>/
        profile.json        # display_name, cue_calibration (D-15..D-18), ...   OPTIONAL (D-17)
        memories.json       # M2 schema: list of {bucket, text, id}
        eval_queries.json   # 20 labelled queries (Phase 4 eval-only)

Folder roots are resolved by `_resolve_folder(slug) -> Path`:
  1. If the slug was previously registered via `register_folder(slug, abs_path)`,
     return the registered abs_path. Plan 02-09's bind handler calls
     register_folder() on every successful bind AND on startup-restore from
     `.streamlit/folder_history.json`.
  2. Else fall back to `DATA_DIR / slug` (the project's `data/` directory).
     This makes the 3 eval fixtures (`aac_user_0{1,2,3}`) work without any
     explicit registration.
  3. Else raise ValueError("Unknown folder slug: ...").

Validation is folder-existence, NOT allowlist membership -- this is what
makes the folder-driven product work: `dev-desai`, `my-aac`, `aac_user_42`
all resolve through the same code path. The Plan 02-02 eval fixtures
(`aac_user_0{1,2,3}`) live on as one such folder triple under DATA_DIR.

REQ-IDs touched: post-pivot UI-04 (the partner-input form's pipeline.respond
call ultimately reads load_profile + load_memories indirectly).
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# D-04 / D-05 / D-13 runtime registry. Plan 02-09 seeds this on bind +
# startup-restore. Pipeline does NOT read `.streamlit/folder_history.json`
# directly -- that file is Streamlit-owned. Registration is the contract.
_FOLDER_REGISTRY: dict[str, Path] = {}


def register_folder(folder_slug: str, abs_path: str | Path) -> None:
    """Register a slug -> abs_path mapping for a user-bound folder.

    Plan 02-09's bind handler calls this on every successful bind. Plan
    02-09's startup-restore loop iterates `folder_history.json["folders"]`
    and calls register_folder for each entry's (slug, abs_path) pair so
    re-opening a previously-bound folder works without re-binding.

    Idempotent: re-registering the same slug overwrites the abs_path
    (the user might have moved the folder).
    """
    p = Path(abs_path).expanduser().resolve()
    _FOLDER_REGISTRY[folder_slug] = p


def unregister_folder(folder_slug: str) -> None:
    """Remove a slug -> abs_path mapping. Used by tests + folder-history
    eviction (when an entry ages out of the cap-10 list)."""
    _FOLDER_REGISTRY.pop(folder_slug, None)


def registered_folders() -> dict[str, Path]:
    """Return a copy of the current registry. Used by tests."""
    return dict(_FOLDER_REGISTRY)


def _resolve_folder(folder_slug: str) -> Path:
    """Return the on-disk path for a folder slug. Validate existence.

    Resolution order:
      1. Runtime registry (Plan 02-09 seeded).
      2. DATA_DIR / folder_slug (fixture-folder fallback).
      3. raise ValueError.
    """
    # 1. Registry hit (user-bound folders outside `data/`)
    if folder_slug in _FOLDER_REGISTRY:
        p = _FOLDER_REGISTRY[folder_slug]
        if p.is_dir():
            return p
        # Registered path no longer exists on disk -- surface a clear error
        # so the UI can offer to re-bind.
        raise ValueError(
            f"Registered folder slug {folder_slug!r} resolves to {p} "
            f"but that directory no longer exists. Re-bind the folder via the picker."
        )
    # 2. Fixture-folder fallback (eval harness path)
    p = DATA_DIR / folder_slug
    if p.is_dir():
        return p
    # 3. Nothing found
    raise ValueError(
        f"Unknown folder slug: {folder_slug!r}. "
        f"Either register it via pipeline.data_loader.register_folder(slug, abs_path) "
        f"or place a directory at {DATA_DIR / folder_slug}."
    )


def load_profile(folder_slug: str) -> dict[str, Any]:
    """Load `<folder_root>/profile.json`.

    profile.json is OPTIONAL per D-17. If the folder exists but profile.json
    is missing, return an empty dict (the cue resolver's per-cue merge will
    fall back to DEFAULT_CUE_CALIBRATION via Plan 02-03's resolve_cue).
    """
    folder = _resolve_folder(folder_slug)
    path = folder / "profile.json"
    if not path.exists():
        return {}
    with open(path) as f:
        return json.load(f)


def load_memories(folder_slug: str | None = None) -> list[dict] | dict[str, list[dict]]:
    """Load `<folder_root>/memories.json`.

    M2 schema: top-level list of {bucket, text, id}. If folder_slug is None
    (legacy callsite path used by some eval helpers), aggregate ALL fixture
    folders under DATA_DIR into the legacy persona-keyed dict shape so
    Phase 1 smoke test + Phase 4 eval harness keep working with the same
    return type. Registered (user-bound) folders are NOT included in the
    aggregate -- eval is fixture-only by design.
    """
    if folder_slug is None:
        # Legacy aggregate shape: {persona_id: [docs, ...]} -- used by eval scripts.
        # Walk every immediate subdirectory of data/ that contains memories.json.
        result: dict[str, list[dict]] = {}
        if DATA_DIR.is_dir():
            for child in sorted(DATA_DIR.iterdir()):
                if child.is_dir() and (child / "memories.json").exists():
                    with open(child / "memories.json") as f:
                        result[child.name] = json.load(f)
        return result

    folder = _resolve_folder(folder_slug)
    path = folder / "memories.json"
    if not path.exists():
        return []
    with open(path) as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise TypeError(
            f"{path} must be a top-level list (M2 schema); got {type(data).__name__}"
        )
    return data


def load_eval_queries(folder_slug: str | None = None) -> list[dict] | dict[str, list[dict]]:
    """Load `<folder_root>/eval_queries.json`.

    Same legacy aggregate shape behaviour as load_memories when folder_slug
    is None -- preserved so Phase 4 eval scripts that iterate
    `pipeline.config.PERSONA_IDS` continue working unchanged.
    """
    if folder_slug is None:
        result: dict[str, list[dict]] = {}
        if DATA_DIR.is_dir():
            for child in sorted(DATA_DIR.iterdir()):
                if child.is_dir() and (child / "eval_queries.json").exists():
                    with open(child / "eval_queries.json") as f:
                        result[child.name] = json.load(f)
        return result

    folder = _resolve_folder(folder_slug)
    path = folder / "eval_queries.json"
    if not path.exists():
        return []
    with open(path) as f:
        data = json.load(f)
    if not isinstance(data, list):
        raise TypeError(
            f"{path} must be a top-level list of query dicts; got {type(data).__name__}"
        )
    return data
