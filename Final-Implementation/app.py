"""Multimodal AAC Demo - Streamlit shell.

Implements the folder-driven AAC demo surface:
    - folder picker + runtime ingest
    - live/simulated cue panel
    - partner input + 3 candidates + inspector
    - env-only secrets

Sources of truth:
    .planning/phases/02-multimodal-streamlit-demo/02-UI-SPEC.md
    .planning/phases/02-multimodal-streamlit-demo/02-CONTEXT.md
    .planning/phases/02-multimodal-streamlit-demo/02-PATTERNS.md

Hard rules:
    - No third-party Streamlit components (UI-SPEC Registry Safety).
    - GROQ_API_KEY is read from os.environ; never hard-coded.
    - The folder ../Multimodal AAC Implementation/ is OUT OF SCOPE.
    - No fine-tuning, no audio capture, no iris (Phase 3 BONUS).
    - Never mutate a widget-bound session_state key AFTER the widget
      has rendered on the same pass (issue #1 / #4 fix). Use the
      _pending_cue_mode key instead and fold it BEFORE the radio.
"""
from __future__ import annotations

import json
import logging
import os
import platform
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import streamlit as st

from pipeline import respond
from pipeline import config as pl_config
from pipeline.chunkers import SUPPORTED_EXTS
from pipeline.ingest import (
    IngestPhase,
    IngestProgress,
    IngestResult,
    ingest_folder,
)
from pipeline.orchestrator import accept_feedback, reset_priors, snapshot_priors
from perception import CueStream
from perception import config as p_config
from perception.config import BON03_GAZE_REGIONS  # PLAN 03-03 — gaze region rendering

_logger = logging.getLogger("app")

# Fragment refresh cadence for the live preview. Producer thread runs at
# perception.config.FRAME_HZ = 10 Hz; polling faster just re-encodes the
# same frame and saturates the websocket → flicker. 10 Hz matches the
# producer rate and is the practical ceiling for Streamlit's polling-based
# image streaming. The <img>↔<div> type-swap that caused the original
# flicker is fixed in _render_webcam_tile (LIVE branch always paints an <img>).
_PREVIEW_REFRESH_S = 0.1

# ---------- page config (must run before any st.* widget call) ----------
st.set_page_config(page_title="Multimodal AAC Demo", layout="wide")

# ---------- _pending_cue_mode FOLD (must run BEFORE the radio renders) ----------
# When the cache_resource factory catches the LIVE-mode RuntimeError
# it cannot write st.session_state["cue_mode"] directly because the
# radio with key="cue_mode" has already (or will shortly) render on
# the same pass. Instead the factory writes _pending_cue_mode and
# triggers a rerun. On the next pass we fold the pending value into
# the real key here, BEFORE any widget instantiation. This is the ONLY
# legal mutation path for st.session_state["cue_mode"] in this file.
if "_pending_cue_mode" in st.session_state:
    st.session_state["cue_mode"] = st.session_state.pop("_pending_cue_mode")

if "_pending_partner_q" in st.session_state:
    st.session_state["partner_q"] = st.session_state.pop("_pending_partner_q")

# Phase 3 BON-04 FOLD — fold the pending user-spoken-intent into the real key
# BEFORE any widget renders. The 'I said yes' / 'I said no' buttons (rendered
# next to the cue badge in _render_webcam_tile) write _pending_user_spoken_intent
# and trigger a rerun; on the next pass we land the value in
# st.session_state['user_spoken_intent'] (None | 'yes' | 'no'). _on_submit
# auto-clears the key after the respond() call, so the spoken intent does
# not leak across turns.
if "_pending_user_spoken_intent" in st.session_state:
    st.session_state["user_spoken_intent"] = st.session_state.pop("_pending_user_spoken_intent")

# Note: _pending_camera_index + _pending_folder_slug FOLDs live BELOW the
# folder-history helper block (those FOLDs call _set_history_camera_index
# and _load_folder_history; the helpers must be defined before the FOLDs
# fire on a rerun).

# ---------- one-shot CSS injection ----------
_CSS = """
<style>
/* Cue freshness pill */
.cue-pill {
  display: inline-block;
  padding: 6px 12px;
  border-radius: 999px;
  font-family: 'Roboto Mono', monospace;
  font-size: 13px;
  font-weight: 400;
  line-height: 1.4;
}
.cue-live    { background: #16A34A; color: #FFFFFF; }
.cue-stale   { background: #9CA3AF; color: #FFFFFF; }
.cue-missing { background: #F3F4F6; color: #6B7280; }
/* Webcam tile container */
.webcam-frame {
  border-radius: 8px;
  background: #F5F7FA;
  padding: 8px;
}
/* Anti-flicker: pin the SIMULATED-mode placeholder div height so the
   surrounding column doesn't reflow on fragment ticks. LIVE mode
   renders an inline base64 <img> with explicit width+height attrs,
   so it doesn't need a CSS floor. */
.webcam-frame {
  min-height: 240px;
}
/* Persona-switch caption */
.persona-caption {
  font-size: 14px;
  font-weight: 600;
  color: #6B7280;
  margin-top: 4px;
}
/* Banner shapes (warning + error) - Streamlit's st.error / st.warning
   already render with the right palette via .streamlit/config.toml,
   so no override needed here. */
/* PLAN 03-03 BON-03 — gaze-region tiles in the inspector */
.gaze-region {
  border-right: 1px solid rgba(255, 255, 255, 0.4);
}
.gaze-region:last-child {
  border-right: none;
}
</style>
"""
st.markdown(_CSS, unsafe_allow_html=True)

# ---------- folder history (D-05 / D-22) ---------------------------------
_FOLDER_HISTORY_PATH = Path(__file__).resolve().parent / ".streamlit" / "folder_history.json"
_FOLDER_HISTORY_CAP = 10
_FOLDER_HISTORY_SCHEMA_VERSION = 1
_SLUG_RE = re.compile(r"[^a-z0-9_-]+")


def _slug_from_basename(basename: str) -> str:
    """D-04 slug regex: lowercase ASCII; non-[a-z0-9_-] -> '-'; trim leading/trailing '-'."""
    s = _SLUG_RE.sub("-", basename.lower()).strip("-")
    return s or "unnamed"


def _suffix_slug_for_collision(base_slug: str, taken: set[str]) -> str:
    """D-04 collision: append `-2`, `-3`, ... until free."""
    if base_slug not in taken:
        return base_slug
    n = 2
    while f"{base_slug}-{n}" in taken:
        n += 1
    return f"{base_slug}-{n}"


def _load_folder_history() -> dict:
    """Read .streamlit/folder_history.json (or return empty default)."""
    if not _FOLDER_HISTORY_PATH.exists():
        return {
            "schema_version": _FOLDER_HISTORY_SCHEMA_VERSION,
            "camera_index": 0,
            "last_opened_slug": None,
            "folders": [],
        }
    try:
        data = json.loads(_FOLDER_HISTORY_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {
            "schema_version": _FOLDER_HISTORY_SCHEMA_VERSION,
            "camera_index": 0,
            "last_opened_slug": None,
            "folders": [],
        }
    # Schema sanity: silently coerce missing keys
    data.setdefault("schema_version", _FOLDER_HISTORY_SCHEMA_VERSION)
    data.setdefault("camera_index", 0)
    data.setdefault("last_opened_slug", None)
    data.setdefault("folders", [])
    for folder in data["folders"]:
        abs_path = folder.get("abs_path", "")
        if abs_path:
            folder["display_name"] = _folder_name_from_path(abs_path)
    return data


def _save_folder_history(history: dict) -> None:
    """Write the history file atomically (tmp + rename)."""
    _FOLDER_HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = _FOLDER_HISTORY_PATH.with_suffix(".json.tmp")
    try:
        tmp.write_text(json.dumps(history, indent=2, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, _FOLDER_HISTORY_PATH)
    except OSError:
        pass  # best-effort; never break the demo


def _record_folder_in_history(
    abs_path: str, display_name: str, file_count: int,
) -> tuple[str, dict]:
    """Append/update a folder entry; honour D-04 slug collision; cap at _FOLDER_HISTORY_CAP."""
    history = _load_folder_history()
    folders: list[dict] = history.get("folders", [])
    # Canonicalise abs_path (resolved)
    abs_path = str(Path(abs_path).resolve())
    # Did we already see this exact abs_path? Update its timestamp + display.
    for f in folders:
        if f.get("abs_path") == abs_path:
            f["display_name"] = display_name
            f["file_count"] = file_count
            f["last_opened_iso"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            history["last_opened_slug"] = f["slug"]
            _save_folder_history(history)
            return f["slug"], history
    # New entry — derive slug from basename + handle collision
    base_slug = _slug_from_basename(Path(abs_path).name)
    taken = {f.get("slug") for f in folders}
    slug = _suffix_slug_for_collision(base_slug, taken)
    entry = {
        "slug": slug,
        "display_name": display_name,
        "abs_path": abs_path,
        "last_opened_iso": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "file_count": file_count,
    }
    folders.insert(0, entry)
    folders = folders[:_FOLDER_HISTORY_CAP]
    history["folders"] = folders
    history["last_opened_slug"] = slug
    _save_folder_history(history)
    return slug, history


def _get_history_camera_index() -> int:
    return int(_load_folder_history().get("camera_index", 0))


def _set_history_camera_index(idx: int) -> None:
    history = _load_folder_history()
    history["camera_index"] = int(idx)
    _save_folder_history(history)


def _folder_name_from_path(abs_path: str) -> str:
    """Use the last path segment as the AAC user label."""
    name = Path(abs_path).name.strip()
    return name or "Unnamed"


def _resolve_display_name(abs_path: str, profile: dict) -> str:
    """Display the folder name from the selected path, not profile/history metadata."""
    del profile
    return _folder_name_from_path(abs_path)


def _folder_has_supported_files(abs_path: str) -> tuple[bool, int]:
    """D-07 validation: walk the folder for files matching SUPPORTED_EXTS."""
    p = Path(abs_path)
    if not p.is_dir():
        return False, 0
    n = 0
    for child in p.rglob("*"):
        if not child.is_file() or child.name.startswith("."):
            continue
        if child.suffix.lower() in SUPPORTED_EXTS:
            n += 1
    return n > 0, n


# ---------- camera enumeration (D-19) ------------------------------------
_PREFER_CAM_RE = re.compile(r"FaceTime|Built[-_ ]?in|Internal", re.IGNORECASE)
# Set AAC_ALLOW_EXTERNAL_CAMERAS=1 in the env to expose iPhone Continuity
# Camera, Desk View, and any USB webcams in the dropdown. Default is
# built-in only — keeps the demo predictable on macOS where Continuity
# Camera shows up as cv2 indices 1/2/3 alongside the FaceTime camera at
# index 0 and would otherwise be the persisted choice on relaunch.
_BUILTIN_ONLY = os.environ.get("AAC_ALLOW_EXTERNAL_CAMERAS", "").strip().lower() not in ("1", "true", "yes")


def _enumerate_cameras_cached() -> list[dict]:
    """Session-cached wrapper over _enumerate_cameras.

    Probing cv2.VideoCapture(i) for i in 0..3 prints `OpenCV: out device of
    bound (0-0): N` to stderr for each non-existent index. Without caching,
    that spam happens on every Streamlit rerun (boot guard + camera
    selectbox render = 2× per rerun). Cache once per session — physical
    camera attach/detach is rare during a demo; users can refresh the page
    if cameras change.
    """
    cached = st.session_state.get("_cached_cameras_list")
    if cached is not None:
        return cached
    result = _enumerate_cameras()
    st.session_state["_cached_cameras_list"] = result
    return result


def _enumerate_cameras() -> list[dict]:
    """Probe cv2.VideoCapture(i) for i in [0..3]; return [{index, name}].

    On any cv2 import / probe failure, returns []. Caller renders a numeric
    fallback `st.number_input` per D-19. Names fall back to "Camera {i}"
    when an OS-specific name is not available; the FaceTime / Built-in
    preference is applied as a stable sort.
    """
    detected: list[dict] = []
    try:
        import cv2  # local import — never load at app boot
    except ImportError:
        return detected
    # Hard-pinned to the built-in MacBook camera at index 0.
    # No retry loop across indices 1/2/3 — those probes spam the terminal
    # with "OpenCV: out device of bound" lines and are never the device we
    # want (iPhone Continuity Camera / Desk View / USB webcams). Override
    # only via AAC_ALLOW_EXTERNAL_CAMERAS=1 (handled at the bottom).
    probe_range = range(4) if not _BUILTIN_ONLY else range(1)
    for i in probe_range:
        cap = None
        try:
            cap = cv2.VideoCapture(i)
            if cap is not None and cap.isOpened():
                # Try to grab one frame to confirm the device works
                ok, _frame = cap.read()
                if ok:
                    name = _camera_friendly_name(cap, i)
                    detected.append({"index": i, "name": name})
        except Exception:
            pass
        finally:
            try:
                if cap is not None:
                    cap.release()
            except Exception:
                pass
    # Sort: FaceTime / Built-in / Internal first, then by index ascending
    detected.sort(key=lambda d: (0 if _PREFER_CAM_RE.search(d["name"]) else 1, d["index"]))
    # Built-in-only filter (default ON; set AAC_ALLOW_EXTERNAL_CAMERAS=1 to disable).
    # With BUILTIN_ONLY we already only probed index 0, so this filter is
    # a tautology — kept for symmetry with the override path.
    if _BUILTIN_ONLY:
        builtin = [d for d in detected if _PREFER_CAM_RE.search(d["name"])]
        if builtin:
            return builtin
        # Friendly-name extraction failed (e.g. system_profiler timeout) but
        # cv2 opened index 0 — return it anyway so the demo isn't blocked.
        return detected
    return detected


def _pick_folder_via_finder() -> Optional[str]:
    """Open a native macOS Finder folder-picker dialog (no third-party deps).

    Returns the absolute POSIX path of the picked folder, or None when the
    user cancels. Stdlib-only (subprocess + osascript) so this satisfies
    UI-SPEC Registry Safety: no Streamlit components added.

    Falls back gracefully on non-Darwin platforms with a clear error toast
    so the demo doesn't crash if the app is ever launched on Linux/Windows.
    """
    if platform.system() != "Darwin":
        st.error(
            "Native folder picker is macOS-only. Use Recent folders or "
            "add an entry to .streamlit/folder_history.json by hand."
        )
        return None
    # `choose folder` blocks until the user picks or cancels. POSIX path
    # coercion gives us a forward-slash absolute path identical to what
    # the previous text-input flow expected.
    script = (
        'POSIX path of (choose folder with prompt '
        '"Pick the folder named after the AAC user")'
    )
    try:
        result = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            timeout=300,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        st.error(f"Folder picker failed: {type(exc).__name__}: {exc}")
        return None
    if result.returncode != 0:
        # osascript exits non-zero on user-cancel ("User canceled."). Silent.
        return None
    path = result.stdout.strip()
    return path or None


def _camera_friendly_name(cap, index: int) -> str:
    """Friendly device name via perception.camera_enum (Plan 02-08 Warning-5 closure).

    On macOS / Linux this returns the canonical AVFoundation / V4L2 device name
    so `_PREFER_CAM_RE` actually distinguishes FaceTime / Built-in cameras from
    the iPhone Continuity Camera. On Windows / unknown platforms it falls
    back to `f"Camera {index}"` (cv2 + DirectShow does not expose names cleanly).
    """
    from perception.camera_enum import friendly_name_for_index  # local import — no cv2 leak
    return friendly_name_for_index(index)


# ---------- _pending_camera_index FOLD (must run BEFORE the camera selectbox renders) ----------
# Lives here (after the helpers block) so _set_history_camera_index is defined.
if "_pending_camera_index" in st.session_state:
    st.session_state["camera_index"] = int(st.session_state.pop("_pending_camera_index"))
    _set_history_camera_index(st.session_state["camera_index"])

# ---------- _pending_folder_slug FOLD (must run BEFORE any widget that consumes folder_slug renders) ----------
# Lives here (after the helpers block) so _load_folder_history is defined.
if "_pending_folder_slug" in st.session_state:
    st.session_state["folder_slug"] = st.session_state.pop("_pending_folder_slug")
    # The pending bind also pre-populates the abs_path / display_name from history.
    _hist_for_pending = _load_folder_history()
    for _f in _hist_for_pending.get("folders", []):
        if _f.get("slug") == st.session_state["folder_slug"]:
            st.session_state["folder_abs_path"] = _f.get("abs_path")
            st.session_state["folder_display_name"] = _folder_name_from_path(_f.get("abs_path", ""))
            st.session_state["folder_file_count"] = _f.get("file_count", 0)
            break


# ---------- session state defaults (UI-SPEC State Contracts) ----------
_DEFAULTS = {
    "folder_slug": None,                  # set after first successful bind (D-05 last_opened restore)
    "folder_abs_path": None,
    "folder_display_name": None,
    "folder_file_count": 0,
    "history": [],
    "cue_mode": "Live MediaPipe",
    "live_loop_run": True,
    "last_response": None,
    "last_cue_label": None,
    "last_cue_age_s": None,
}
for _k, _v in _DEFAULTS.items():
    st.session_state.setdefault(_k, _v)

# D-22: camera_index lives at the ROOT of folder_history.json (per-machine).
# Seed st.session_state["camera_index"] from history on first load so the
# selectbox / number_input has the correct default.
st.session_state.setdefault("camera_index", _get_history_camera_index())

# Hard guarantee: never bind to the iPhone Continuity Camera, Desk View, or
# any USB camera. Re-enumerate built-in cameras once per session and snap
# camera_index to the first FaceTime / Built-in / Internal device whenever
# the persisted index doesn't match a built-in (e.g. iPhone was paired in a
# prior session, then unplugged; or the index reordered when iPhone reconnected).
# Set AAC_ALLOW_EXTERNAL_CAMERAS=1 to bypass.
if _BUILTIN_ONLY and not st.session_state.get("_camera_index_validated"):
    _builtin_cams = _enumerate_cameras_cached()
    _builtin_indexes = [d["index"] for d in _builtin_cams]
    _current_idx = int(st.session_state.get("camera_index", 0))
    if _builtin_indexes and _current_idx not in _builtin_indexes:
        _new_idx = _builtin_indexes[0]
        st.session_state["camera_index"] = _new_idx
        _set_history_camera_index(_new_idx)
    st.session_state["_camera_index_validated"] = True

# D-05 / D-06 / D-22 auto-restore last-opened folder on launch + seed the
# pipeline.data_loader registry so EVERY recent folder resolves without
# re-binding (BLOCKER 2 closure — Plan 02-07 expects register_folder for
# any folder living outside data/).
from pipeline.data_loader import register_folder as _register_folder_at_boot
_hist_at_boot = _load_folder_history()
for _f in _hist_at_boot.get("folders", []):
    _abs = _f.get("abs_path")
    _slug = _f.get("slug")
    if _abs and _slug and Path(_abs).is_dir():
        _register_folder_at_boot(_slug, _abs)
if st.session_state.get("folder_slug") is None:
    if _hist_at_boot.get("last_opened_slug"):
        for _f in _hist_at_boot.get("folders", []):
            if _f.get("slug") == _hist_at_boot["last_opened_slug"]:
                if Path(_f.get("abs_path", "")).is_dir():
                    st.session_state["folder_slug"] = _f["slug"]
                    st.session_state["folder_abs_path"] = _f["abs_path"]
                    st.session_state["folder_display_name"] = _folder_name_from_path(_f["abs_path"])
                    st.session_state["folder_file_count"] = _f.get("file_count", 0)
                break


# ---------- shared session reset helper ----------
# Plan 02-05 will amend this helper to also clear _last_query (issue #6).
# Keep the signature stable so the amendment is a single-line addition.
def _reset_session(state) -> None:
    """Clear conversation history, last response, and last cue.

    Does NOT touch persona_id (the caller decides whether to keep
    or change it) and does NOT touch _live_unavailable (set by the
    cache_resource factory - only cleared when LIVE actually
    recovers, which is a manual restart in this build).

    Plan 02-05 amendment (closed): the helper now also clears the
    cached `_last_query` key so the Reset button cannot leave a stale
    partner query attached to the next history append (issue #6 fix).
    The signature `(state)` stays stable.
    """
    state["history"] = []
    state["last_response"] = None
    state["last_cue_label"] = None
    state["last_cue_age_s"] = None
    state.pop("_last_query", None)  # added by Plan 02-05 (issue #6)
    state.pop("session_preferred", None)  # Phase 3 BON-02 — clear per-session feedback
    # Phase 3 BON-04 — clear armed spoken intent + any pending FOLD value so a
    # mid-session reset does NOT carry an "I said yes" / "I said no" mark over
    # to the next turn.
    state.pop("user_spoken_intent", None)
    state.pop("_pending_user_spoken_intent", None)


# ---------- CueStream cache ----------
@st.cache_resource(show_spinner=False)
def _cue_stream(folder_slug: str, mode: str, camera_index: int) -> Optional[CueStream]:
    """Build (or fetch from cache) a CueStream for (folder_slug, mode, camera_index).

    The cache key now includes camera_index (D-19): switching the camera
    selectbox invalidates the cache and starts a fresh stream on the new
    device. The previous instance's stop() runs in the eviction path with
    a 2-second thread-join timeout (D-20).

    On LIVE-mode RuntimeError (cv2/mediapipe missing OR camera cannot
    open):
        1. Set st.session_state["_live_unavailable"] = reason.
        2. Set st.session_state["_pending_cue_mode"] = "Simulated cue log".
        3. Trigger st.rerun() so the next pass folds the pending key
           into cue_mode BEFORE any widget renders.
        4. Return None (this pass).

    NOTE: This is the ONLY function in this file that may write
    st.session_state["_pending_cue_mode"]. Any other write path is a
    contract violation.
    """
    try:
        cs_mode = "LIVE" if mode == "Live MediaPipe" else "SIMULATED"
        cs = CueStream(
            mode=cs_mode,
            persona_id=folder_slug,            # downstream consumes folder slug as persona_id
            camera_index=camera_index,          # D-19 thread-through
        )
        cs.start()
        return cs
    except RuntimeError as e:
        reason = str(e)
        _logger.warning("CueStream LIVE unavailable: %s", reason)
        st.session_state["_live_unavailable"] = reason
        st.session_state["_pending_cue_mode"] = "Simulated cue log"
        st.rerun()
        return None  # unreachable, but pleases the type checker


# ---------- top banner: missing GROQ_API_KEY (UI-08) ----------
def _render_groq_banner() -> None:
    """Render the destructive banner if GROQ_API_KEY is unset.

    Per UI-SPEC: the banner does NOT block the partner-input form (the
    form is still visible - submit just will not reach the LLM; that
    wiring is Plan 02-05's problem).
    """
    if not os.environ.get("GROQ_API_KEY"):
        st.error(
            "GROQ_API_KEY is not set in your environment. Generation will "
            "return placeholder text. Add it to .env and restart the app."
        )


# ---------- folder picker + ingest progress (D-02 / D-06 / D-07 / D-12) ----------
def _render_folder_picker(container, *, expanded: bool) -> None:
    """Render the folder picker inside `container`.

    expanded=True forces the picker open (first-run + 'Switch folder' click);
    expanded=False shows it inside an st.expander for re-binding without
    blowing away the current layout.
    """
    history = _load_folder_history()
    recent = history.get("folders", [])

    # `container` may be the streamlit module itself (passed from main() and _render_left),
    # which is NOT a context manager. Wrap it in container.container() so `with box:` works.
    box = container.container() if expanded else container.expander("Switch folder", expanded=False)
    with box:
        if expanded:
            st.markdown(
                "<h3 style='margin-bottom:4px;'>Pick a folder named after the person you're assisting</h3>"
                "<p style='color:#6B7280;margin-top:0;'>"
                "We'll index every PDF, JSON, text, or markdown file in it.</p>",
                unsafe_allow_html=True,
            )
        # Recent folders dropdown (only if any)
        recent_labels = [f"{_folder_name_from_path(f.get('abs_path', ''))}  —  {f.get('abs_path', '')}"
                         for f in recent]
        chosen_recent = st.selectbox(
            "Recent folders",
            options=[""] + recent_labels,
            index=0,
            help="Re-open a folder you've used before.",
            key="_recent_pick",
        )
        chosen_recent_path = ""
        if chosen_recent:
            idx = recent_labels.index(chosen_recent)
            chosen_recent_path = recent[idx].get("abs_path", "")
        # Two-button row: Browse (Finder) + Open recent.
        col_browse, col_open = st.columns([2, 1])
        with col_browse:
            if st.button(
                "📁 Browse for folder…",
                type="primary",
                key="_picker_browse_btn",
                use_container_width=True,
            ):
                picked = _pick_folder_via_finder()
                if picked:
                    _on_folder_open_clicked(picked)
        with col_open:
            if st.button(
                "Open recent",
                type="secondary",
                key="_picker_open_recent_btn",
                use_container_width=True,
                disabled=not chosen_recent_path,
            ):
                _on_folder_open_clicked(chosen_recent_path)


def _on_folder_open_clicked(path_input: str) -> None:
    """Validate (D-07), ingest (D-12), record in history (D-04 + D-05), rerun."""
    if not path_input or not path_input.strip():
        st.error("Please enter a folder path or pick from Recent folders.")
        return
    abs_path = str(Path(path_input.strip()).expanduser().resolve())
    if not Path(abs_path).is_dir():
        st.error(f"Path is not a folder: {abs_path}")
        return
    has_files, file_count = _folder_has_supported_files(abs_path)
    if not has_files:
        st.warning(
            "No supported documents found in this folder. "
            "Add some (.pdf .txt .md .json .docx) and click Open folder again."
        )
        return
    # Resolve a slug + display_name; check profile.json for D-03
    base_slug = _slug_from_basename(Path(abs_path).name)
    history = _load_folder_history()
    taken = {f.get("slug") for f in history.get("folders", []) if f.get("abs_path") != abs_path}
    candidate_slug = _suffix_slug_for_collision(base_slug, taken)
    profile_path = Path(abs_path) / "profile.json"
    profile: dict = {}
    if profile_path.exists():
        try:
            profile = json.loads(profile_path.read_text(encoding="utf-8"))
        except Exception:
            profile = {}
    display_name = _resolve_display_name(abs_path, profile)

    # Run ingest with phased progress
    progress_bar = st.progress(0.0, text="Starting ingest…")

    def _on_progress(p: IngestProgress) -> None:
        try:
            progress_bar.progress(min(max(p.pct, 0.0), 1.0), text=p.detail)
        except Exception:
            pass

    try:
        result: IngestResult = ingest_folder(
            abs_path=abs_path,
            folder_slug=candidate_slug,
            progress_cb=_on_progress,
        )
    except Exception as e:
        st.error(f"Ingest failed: {type(e).__name__}: {e}")
        return

    progress_bar.empty()
    final_slug, _hist = _record_folder_in_history(
        abs_path=abs_path,
        display_name=display_name,
        file_count=result.file_count,
    )
    # BLOCKER 2 closure (Plan 02-07): seed the pipeline.data_loader registry so
    # respond(final_slug, ...) -> load_profile(final_slug) resolves the correct
    # abs_path, NOT data/<final_slug>/ (which doesn't exist for user folders).
    from pipeline.data_loader import register_folder as _register_folder_on_bind
    _register_folder_on_bind(final_slug, abs_path)
    # FOLD: schedule the bind for the next rerun, then rerun.
    st.session_state["_pending_folder_slug"] = final_slug
    # Reset session-scoped state so the new folder doesn't inherit history/priors
    _reset_session(st.session_state)
    reset_priors(final_slug)
    st.toast(f"Bound folder: {display_name} ({result.chunk_count} chunks)", icon="✅")
    st.rerun()


def _render_hero_header() -> None:
    """D-03: hero header 'AAC user: {display_name}' shown when a folder is bound."""
    name = st.session_state.get("folder_display_name") or st.session_state.get("folder_slug") or "—"
    st.markdown(
        f"<h2 style='margin:0 0 8px 0;'>AAC user: <strong>{name}</strong></h2>",
        unsafe_allow_html=True,
    )


@st.fragment
def _render_live_preview_fragment() -> None:
    """Continuously refresh only the live preview and cue badge.

    Bug fix (webcam-blank-cues-stuck, 2026-05-04): the previous version
    used `@st.fragment(run_every=_PREVIEW_REFRESH_S)` which did NOT
    reliably re-render on Streamlit 1.53.1. The page painted once, saw
    `_latest_frame_rgb=None` (producer thread had not captured a frame
    yet), and stayed on the "Starting webcam..." placeholder forever.
    Same one-shot read explained the stuck cue badge.

    The fix is the canonical Streamlit live-video pattern: a fragment
    WITHOUT `run_every`, containing an internal `while True:` loop that
    polls the CueStream every _PREVIEW_REFRESH_S seconds and rewrites
    `st.empty()` placeholders in-place. The loop is isolated to this
    fragment, so widgets outside (Restart stream, camera selectbox, mode
    toggle, partner-input form, "I said yes"/"I said no" buttons) stay
    fully responsive. `time.sleep` releases the GIL so the WebSocket
    worker can flush placeholder updates to the browser.

    Hard rules preserved:
      - No third-party components (no streamlit-autorefresh).
      - Camera-index UI selector and Restart-stream button untouched.
      - Buttons "I said yes" / "I said no" rendered OUTSIDE this
        fragment (in _render_left) so their st.rerun() does not
        interfere with the loop.
    """
    folder_slug: str = st.session_state["folder_slug"]
    camera_index = int(st.session_state["camera_index"])

    st.subheader("Webcam")

    cs = _cue_stream(folder_slug, st.session_state["cue_mode"], camera_index)
    frame_slot = st.empty()
    cue_slot = st.empty()

    # First-tick warm-up: producer thread takes ~100 ms to populate
    # _latest_frame_rgb after start(). Do up to 5 quick polls (≤500 ms
    # total) so the very first paint shows a real frame instead of the
    # "Starting webcam..." placeholder. Subsequent ticks of the main
    # loop poll at _PREVIEW_REFRESH_S cadence (10 Hz).
    if cs is not None and cs.mode == "LIVE":
        for _ in range(5):
            if cs.latest_frame_data_uri() is not None:
                break
            time.sleep(0.1)

    # Stall warning + LIVE-unavailable banner are paint-once below the
    # placeholders. They are read from session_state / cs.is_healthy()
    # at fragment-entry time; transient unhealthiness during the live
    # loop does not re-trigger them, which matches the previous build's
    # behaviour (the "Restart stream" button is the recovery path).
    if cs is not None and st.session_state["cue_mode"] == "Live MediaPipe":
        if not cs.is_healthy():
            st.warning("Live stream stalled — click ↻ Restart stream.")

    reason = st.session_state.get("_live_unavailable")
    if reason:
        short = reason.split(":", 1)[-1].strip() if ":" in reason else reason
        st.warning(
            f"Live MediaPipe is unavailable on this machine ({short}). "
            "Falling back to Simulated cue log mode."
        )

    # Single-iteration paint + fragment-scoped rerun. Bug fix
    # (live-stalled-ui-stripped, 2026-05-04): the previous version
    # used `while True: ...; time.sleep(...)` here on the false
    # assumption that @st.fragment runs on a separate thread. It does
    # not — a bare @st.fragment executes inline in the parent script's
    # top-to-bottom pass, so the infinite loop wedged the script thread
    # and prevented every downstream widget (camera selectbox,
    # restart-stream, cue-source radio, reset-session) AND the entire
    # right column (_render_right) from painting; queued ChromaDB
    # ingest scripts also stalled behind the wedged thread.
    #
    # Fix: paint exactly once, sleep one frame interval, then call
    # st.rerun(scope='fragment') so Streamlit re-enters JUST this
    # fragment on the next event-loop tick. The surrounding script
    # (left-column tail widgets + right column) paints normally
    # because control returns from this function on every tick.
    # Try/except fallback handles older Streamlit builds that don't
    # accept the scope kwarg.
    _render_webcam_tile(cs, frame_slot, cue_slot)
    time.sleep(_PREVIEW_REFRESH_S)
    try:
        st.rerun(scope="fragment")
    except TypeError:
        # Streamlit < ~1.30 doesn't support the scope kwarg;
        # fall back to a full script rerun.
        st.rerun()


# ---------- left column: hero header, webcam, camera selectbox, cue badge, mode, reset ----------
def _render_left(left) -> None:
    """Render hero header + Switch-folder expander, webcam tile, camera selectbox,
    cue badge, ↻ Restart stream, stall banner, mode toggle, reset session."""
    with left:
        # Hero header + Switch-folder expander
        _render_hero_header()
        _render_folder_picker(st, expanded=False)

        st.write("")  # spacing

        folder_slug: str = st.session_state["folder_slug"]
        # Detect folder switch (comparable to old persona-switch reset path)
        prev_slug = st.session_state.get("_active_folder_slug")
        if prev_slug is not None and prev_slug != folder_slug:
            reset_priors(folder_slug)
            _reset_session(st.session_state)
        st.session_state["_active_folder_slug"] = folder_slug

        # ---------- BON-04 'I said yes' / 'I said no' button pair ----------
        # Whisper-FREE structured-conflict UI fail-safe (per CONTEXT.md BON-04
        # D-decision: ship structured UI ONLY, no microphone / openai-whisper).
        # The user marks their spoken intent via the button pair; on the next
        # submit, pipeline.conflict_resolver.detect_conflict checks the spoken
        # intent against the active cue and (on disagreement) flags
        # conflict_detected=True, prepending a 'Did you mean…?' candidate.
        # FOLD pattern: writes _pending_user_spoken_intent + reruns; the FOLD
        # at the top of this file lands the value in user_spoken_intent before
        # any widget renders on the next pass. _on_submit clears the key after
        # respond() so it never leaks across turns.
        #
        # NOTE (webcam-blank-cues-stuck fix, 2026-05-04): MOVED here from
        # inside _render_webcam_tile so the buttons live in the main script
        # body, OUTSIDE the live-preview fragment. Their st.rerun() now
        # cleanly reruns the whole left column (which tears down + restarts
        # the fragment) instead of fighting the fragment's internal loop.
        _spoken_cols = st.columns(2, gap="small")
        with _spoken_cols[0]:
            if st.button("I said yes", key="spoken_yes_btn"):
                st.session_state["_pending_user_spoken_intent"] = "yes"
                st.toast("Marked: I said yes", icon="🗣")
                st.rerun()
        with _spoken_cols[1]:
            if st.button("I said no", key="spoken_no_btn"):
                st.session_state["_pending_user_spoken_intent"] = "no"
                st.toast("Marked: I said no", icon="🗣")
                st.rerun()
        # Visual indicator: show the currently armed spoken intent (auto-cleared
        # after each submit so this caption disappears on the next rerun).
        _armed = st.session_state.get("user_spoken_intent")
        if _armed in ("yes", "no"):
            st.caption(f"🗣 Armed for next submit: '{_armed}' (auto-clears after submit)")

        _render_live_preview_fragment()

        col_restart, _spacer = st.columns([1, 3])
        with col_restart:
            if st.button("↻ Restart stream", type="secondary", key="restart_stream_btn"):
                try:
                    cs = _cue_stream(
                        folder_slug,
                        st.session_state["cue_mode"],
                        int(st.session_state["camera_index"]),
                    )
                    if cs is not None:
                        cs.stop(timeout_s=2.0)
                except Exception:
                    pass
                _cue_stream.clear()
                st.toast("Restarting cue stream…", icon="🔄")
                st.rerun()

        st.write("")

        if st.session_state["cue_mode"] == "Live MediaPipe":
            camera_index = int(st.session_state["camera_index"])
            cams = _enumerate_cameras_cached()
            if cams:
                labels = [f"{c['name']} (index {c['index']})" for c in cams]
                indexes = [c["index"] for c in cams]
                try:
                    default_pos = indexes.index(camera_index)
                except ValueError:
                    default_pos = 0
                pick = st.selectbox(
                    "Camera",
                    options=list(range(len(cams))),
                    index=default_pos,
                    format_func=lambda i: labels[i],
                    key="_camera_select_widget",
                )
                chosen_idx = indexes[pick]
                if chosen_idx != camera_index:
                    st.session_state["_pending_camera_index"] = chosen_idx
                    _cue_stream.clear()
                    st.rerun()
            else:
                manual = st.number_input(
                    "Camera index (no cameras auto-detected)",
                    min_value=0, max_value=8, value=camera_index, step=1,
                    key="_camera_manual_widget",
                )
                if manual != camera_index:
                    st.session_state["_pending_camera_index"] = int(manual)
                    _cue_stream.clear()
                    st.rerun()

        st.write("")

        # Mode toggle (UI-03) — preserve verbatim from Plan 02-04 (whole-widget disable on _live_unavailable)
        mode_options = ["Live MediaPipe", "Simulated cue log"]
        live_disabled = "_live_unavailable" in st.session_state
        st.radio("Cue source",
            mode_options,
            horizontal=True,
            key="cue_mode",
            disabled=live_disabled,
            help=(
                "Live MediaPipe is currently unavailable on this machine "
                "(see warning above). Restart with cv2 + mediapipe + a "
                "working camera to re-enable."
            ) if live_disabled else None,
        )

        st.write("")

        # Reset session button (UI-07) — UNCHANGED from Plan 02-04 + 02-05 amendment
        if st.button("Reset session", type="secondary", key="reset_btn"):
            reset_priors(folder_slug)
            _reset_session(st.session_state)
            st.toast("Session reset.", icon="✅")
            st.rerun()

        # PLAN 03-03 BON-03 — Force-bucket dev panel. Demo-day fail-safe:
        # only visible when `?debug=1` is in the URL query string. Standard
        # demo flow (no query param) does NOT see this panel.
        _qp = st.query_params
        _debug = str(_qp.get("debug", "")).strip() == "1"
        if _debug:
            with st.sidebar.expander(
                "BON-03 dev: Force bucket (debug=1 only)", expanded=False
            ):
                st.caption(
                    "Demo-day fail-safe. Click a bucket to hard-set its prior "
                    "to 2.0 (same effect as a sustained gaze hit). Decays by "
                    "0.1 per submit until back to 1.0."
                )
                if folder_slug:
                    _force_cols = st.columns(len(pl_config.BUCKETS))
                    for _i, _b in enumerate(pl_config.BUCKETS):
                        with _force_cols[_i]:
                            if st.button(_b, key=f"force_bucket_{_b}"):
                                # Private-API import: _PRIORS is the
                                # process-wide BucketPriors singleton. The
                                # underscore prefix marks it as orchestrator-
                                # internal; this dev panel is the SOLE
                                # justified consumer per CONTEXT.md BON-03
                                # force-bucket fail-safe decision.
                                from pipeline.orchestrator import _PRIORS as _P
                                _P.gaze_bump(folder_slug, _b)
                                st.toast(
                                    f"Forced {_b} prior → 2.0", icon="🎯"
                                )
                                st.rerun()


def _render_webcam_tile(cs: Optional[CueStream], frame_slot, cue_slot) -> None:
    """One-shot render of webcam frame + cue badge.

    Plan A polling: the frame is read once per Streamlit rerun. A
    production live loop with a sub-second polling cadence would
    require st_autorefresh or threading inside the script body,
    which Streamlit explicitly discourages. The per-rerun read is
    sufficient for the demo (the user's interactions with widgets
    already trigger reruns at human cadence).

    Order matters (issue #2 fix):
        1. read latest_cue + has_fired,
        2. compute badge HTML,
        3. write last_cue_label / last_cue_age_s into session_state,
        4. emit the badge.
    """
    # Frame
    # LIVE-mode rendering uses an inline base64 JPEG data URI inside a
    # markdown <img> tag instead of st.image(ndarray). This bypasses
    # Streamlit's MemoryMediaFileStorage entirely — at 10 Hz, st.image
    # otherwise generates a fresh media file ID per tick which gets evicted
    # before the browser fetches it, surfacing as a broken-image "?" icon
    # in the UI (and MediaFileStorageError tracebacks in the terminal).
    # Caching the last good data URI in session_state lets us repaint the
    # previous frame whenever latest_frame_data_uri() momentarily returns
    # None, so the <img> never swaps to a placeholder div.
    if cs is not None and cs.mode == "LIVE":
        data_uri = cs.latest_frame_data_uri()
        if data_uri is not None:
            st.session_state["_last_webcam_data_uri"] = data_uri
        else:
            data_uri = st.session_state.get("_last_webcam_data_uri")
        if data_uri is None:
            # First-tick fallback: no frame produced yet. Render a fixed-size
            # placeholder div so the surrounding column doesn't reflow when
            # the first frame lands a moment later.
            frame_slot.markdown(
                f"<div class='webcam-frame' style='width:{p_config.WEBCAM_FRAME_W}px;"
                f"height:{p_config.WEBCAM_FRAME_H}px;display:flex;"
                f"align-items:center;justify-content:center;color:#6B7280;'>"
                "Starting webcam...</div>",
                unsafe_allow_html=True,
            )
        else:
            frame_slot.markdown(
                f"<img src='{data_uri}' "
                f"width='{p_config.WEBCAM_FRAME_W}' "
                f"height='{p_config.WEBCAM_FRAME_H}' "
                f"style='display:block;border-radius:8px;' "
                f"alt='Webcam (live)' />"
                f"<div style='font-size:13px;color:#6B7280;margin-top:4px;'>"
                f"Webcam (live)</div>",
                unsafe_allow_html=True,
            )
    else:
        frame_slot.markdown(
            f"<div class='webcam-frame' style='width:{p_config.WEBCAM_FRAME_W}px;"
            f"height:{p_config.WEBCAM_FRAME_H}px;display:flex;"
            f"align-items:center;justify-content:center;color:#6B7280;'>"
            "Simulated mode - no live preview</div>",
            unsafe_allow_html=True,
        )

    # Cue badge - IMPORTANT: compute the HTML BEFORE writing
    # last_cue_label / last_cue_age_s into session_state. The badge
    # uses cs.has_fired() (NOT a session_state lookup) to detect the
    # never-fired state, so the order is: (a) read latest_cue +
    # has_fired, (b) compute HTML, (c) write session_state, (d) emit.
    if cs is not None:
        label, age_s = cs.latest_cue()
        ever_fired = cs.has_fired()
    else:
        label, age_s, ever_fired = "neutral", 0.0, False

    badge_html = _cue_badge_html(cs, label, age_s, ever_fired)
    st.session_state["last_cue_label"] = label
    st.session_state["last_cue_age_s"] = age_s
    cue_slot.markdown(badge_html, unsafe_allow_html=True)

    # NOTE (webcam-blank-cues-stuck fix, 2026-05-04): the BON-04
    # "I said yes" / "I said no" button pair has been moved OUT of this
    # function and into _render_left, rendered BEFORE the live preview
    # fragment. Reason: their st.rerun() interacted badly with the
    # fragment's internal while-True loop (the rerun never reached
    # the fragment teardown path because the fragment thread was
    # blocked in time.sleep). Rendering the buttons in the main script
    # body keeps their behaviour identical (FOLD via
    # _pending_user_spoken_intent) but isolates them from the live loop.


def _cue_badge_html(
    cs: Optional[CueStream],
    label: str,
    age_s: float,
    ever_fired: bool,
) -> str:
    """Pick token + copy per UI-SPEC cue-freshness contract.

    Three states (UI-SPEC Color -> cue freshness):
        - missing : CueStream is None OR has_fired() is False.
                    Copy: "cue: - (waiting)" on a grey/neutral pill.
        - stale   : has_fired() is True AND latest_cue() returned the
                    forced "neutral" because age > 2 s.
                    Copy: "cue: neutral (stale)" on a darker grey pill.
        - live    : has_fired() is True AND age <= 2 s.
                    Copy: "cue: {label} @ {age:.1f}s ago" on a green pill.

    Issue #2 fix: the "waiting" branch uses cs.has_fired() (passed in
    as `ever_fired`), not a session_state["last_cue_label"] lookup.
    The session_state value gets clobbered earlier in
    _render_webcam_tile, which made the old check unreachable.
    """
    # Missing: no CueStream OR no event has ever fired.
    # Note: the em-dash + space + "(waiting)" wording is the UI-SPEC
    # copy contract (line 183 of 02-UI-SPEC.md).
    if cs is None or not ever_fired:
        return "<div class='cue-pill cue-missing'>cue: — (waiting)</div>"
    # Stale: aged-out (latest_cue() forced neutral due to freshness window).
    if label == "neutral" and age_s > (p_config.CUE_FRESHNESS_MS / 1000.0):
        return "<div class='cue-pill cue-stale'>cue: neutral (stale)</div>"
    # Live (in-window real label) - including freshly-emitted neutral.
    return (
        f"<div class='cue-pill cue-live'>cue: {label} @ {age_s:.1f}s ago</div>"
    )


# ---------- right column: submit handler, candidates, inspector ----------
def _on_submit(query: str) -> None:
    """Submit flow per UI-SPEC §Interaction Contracts → 'Submit flow'.

    1. Read latest cue from CueStream.latest_cue() at submit time.
    2. If age_s > CUE_FRESHNESS_MS / 1000, force the cue to 'neutral'
       (CUE-06 — only cues within a 2-s window of the query count).
    3. Build conversation_history (≤ pl_config.CONV_WINDOW retained).
    4. Wrap pipeline.respond() in st.spinner('Generating candidates…').
    5. On success, stash the result + the partner query (so the accept
       handler can attribute the next history append to the right
       utterance). On exception, render the destructive st.error
       banner (UI-SPEC line 206) — previous candidates remain visible
       because we do NOT clear last_response on the error path.
    """
    folder_slug = st.session_state["folder_slug"]
    camera_index = int(st.session_state["camera_index"])

    # 1. Read latest cue (CUE-06 — 2-s freshness override)
    cs = _cue_stream(folder_slug, st.session_state["cue_mode"], camera_index)
    if cs is None:
        cue_label, age_s = "neutral", 0.0
    else:
        cue_label, age_s = cs.latest_cue()
    if age_s > (p_config.CUE_FRESHNESS_MS / 1000.0):
        cue_label = "neutral"
    st.session_state["last_cue_label"] = cue_label
    st.session_state["last_cue_age_s"] = age_s

    # 2. Build conversation_history (UI-SPEC: ≤ CONV_WINDOW=4 retained)
    history = st.session_state["history"][-pl_config.CONV_WINDOW:]
    history_for_pipeline = []
    for turn in history:
        history_for_pipeline.append({"role": "partner", "text": turn["partner"]})
        history_for_pipeline.append({"role": "user", "text": turn["aac"]})

    # 3. Spinner-wrapped respond() call
    try:
        with st.spinner("Generating candidates…"):
            result = respond(
                folder_slug,
                query,
                cue_label,
                history_for_pipeline,
                session_preferred=st.session_state.get("session_preferred"),
                user_spoken_intent=st.session_state.get("user_spoken_intent"),  # BON-04
            )
        st.session_state["last_response"] = result
        st.session_state["_last_query"] = query  # remembered for accept handler
        # BON-04 — auto-clear the spoken intent after consumption so it does
        # NOT leak across turns. The next turn must re-arm via the button
        # pair if the user wants to flag spoken intent again. Idempotent on
        # the no-armed path (None → None).
        st.session_state["user_spoken_intent"] = None
    except Exception as exc:
        st.error(
            f"Could not generate a response: {type(exc).__name__}: {exc}. "
            "Try Reset session or re-submit. Logs in outputs/run.log."
        )
        _logger.exception("respond() raised")


def _render_candidates(last: dict) -> None:
    """Render the 3-candidate row (UI-05) + optional BON-04 conflict banner.

    Three columns of equal width (gap='medium' = 16 px = lg token).
    Each card uses st.container(border=True) and contains the candidate
    text + a primary 'Accept' button with a stable per-position key.

    BON-04: when last['conflict_detected'] is True, the candidate row is
    preceded by a yellow-bordered 'Did you mean…?' banner that quotes the
    most-cue-aligned existing candidate (which orchestrator.respond
    prepended at index 0). The remaining 3 candidates render in the same
    3-column grid as the no-conflict path. When False, the candidate row
    is byte-identical to the Phase 2 baseline (zero regression).
    """
    st.subheader("Candidates")
    candidates = last.get("candidates", []) or []
    evidence = last.get("evidence", []) or []
    top_bucket = evidence[0]["bucket"] if evidence else None
    conflict = bool(last.get("conflict_detected"))

    # BON-04 conflict banner (yellow, amber-bordered, above the 3-column grid).
    # Hex palette: #FEF3C7 (amber-100 background) / #F59E0B (amber-500 border)
    # / #78350F (amber-900 text). Pinned for the hex-pin-grep regression.
    if conflict and candidates:
        with st.container(border=True):
            st.markdown(
                "<div style='background:#FEF3C7;color:#78350F;padding:12px;"
                "border-left:4px solid #F59E0B;border-radius:4px;font-size:14px;'>"
                "<div style='font-weight:600;margin-bottom:4px;'>"
                "⚠ Possible conflict between cue and spoken intent</div>"
                f"<div>{candidates[0]}</div>"
                "</div>",
                unsafe_allow_html=True,
            )
            if st.button(
                "Accept clarification", type="secondary", key="accept_clarification"
            ):
                _on_accept(0, candidates[0], top_bucket)
        remaining = candidates[1:]
    else:
        remaining = candidates

    c1, c2, c3 = st.columns(3, gap="medium")
    for n, (col, text) in enumerate(zip([c1, c2, c3], remaining), start=1):
        with col:
            with st.container(border=True):
                st.markdown(
                    f"<div style='font-size:16px;line-height:1.5;'>{text}</div>",
                    unsafe_allow_html=True,
                )
                if st.button("Accept", type="primary", key=f"accept_{n}"):
                    _on_accept(n, text, top_bucket)


def _on_accept(n: int, response_text: str, top_bucket: Optional[str]) -> None:
    """Accept-button flow per UI-SPEC §Interaction Contracts → 'Accept-button flow'.

    1. If the response had any evidence, bump that bucket's prior via
       pipeline.orchestrator.accept_feedback. Open-domain queries
       (evidence == []) skip the prior bump (top_bucket is None).
    2. Append {'partner': last_query, 'aac': response_text} to
       session history; truncate to last pl_config.CONV_WINDOW turns.
    3. Clear last_response so the 3-candidate row + inspector disappear
       (the accepted turn moves into the conversation history above the
       partner-input form so the user sees their choice land); also
       clear partner_q so the input box resets for the next turn.
    4. Toast + rerun so the bar chart re-renders with the new prior.
    """
    folder_slug = st.session_state["folder_slug"]
    if top_bucket:
        accept_feedback(folder_slug, top_bucket)

    # Phase 3 BON-02 — embed (last_query, accepted_response) and append to
    # st.session_state['session_preferred'] (FIFO, max BON_FEEDBACK_MAX_PAIRS).
    # Best-effort: any embedder failure is logged and swallowed so the
    # accept flow itself never breaks. The list is bounded BEFORE write so
    # session_state never holds > N entries even mid-rerun.
    partner_q_for_embed = st.session_state.get("_last_query") or ""
    if partner_q_for_embed and response_text:
        try:
            from pipeline.reranker import _embed_text  # lazy
            q_emb = _embed_text(partner_q_for_embed)
            r_emb = _embed_text(response_text)
            sp = st.session_state.get("session_preferred") or []
            sp.append((q_emb, r_emb))
            if len(sp) > pl_config.BON_FEEDBACK_MAX_PAIRS:
                sp = sp[-pl_config.BON_FEEDBACK_MAX_PAIRS:]
            st.session_state["session_preferred"] = sp
        except Exception as exc:
            _logger.warning(
                "BON-02 embed-on-accept failed: %s: %s", type(exc).__name__, exc
            )
            # Best-effort — never break the accept flow.

    # History append (truncate to last CONV_WINDOW)
    partner_q = st.session_state.get("_last_query", "")
    st.session_state["history"].append(
        {"partner": partner_q, "aac": response_text}
    )
    st.session_state["history"] = st.session_state["history"][-pl_config.CONV_WINDOW:]
    # Visible reset: drop the candidate row + inspector so the accept feels
    # like the turn was *committed* (the chat trail above shows it landed).
    st.session_state["last_response"] = None
    st.session_state.pop("_last_query", None)
    st.session_state["_pending_partner_q"] = ""
    st.toast(f"Candidate {n} accepted.", icon="✅")
    st.rerun()


def _render_conversation() -> None:
    """Render the accumulated partner ↔ AAC chat history above the input form.

    Each turn is shown as a partner bubble (left, neutral grey) followed by
    the AAC user's accepted response (right, primary-tinted). Truncated to
    the last pl_config.CONV_WINDOW=4 turns the same way the pipeline reads
    them — so what the user sees is exactly what gets fed into respond()
    on the next submit.
    """
    history = st.session_state.get("history", []) or []
    if not history:
        return
    name = st.session_state.get("folder_display_name") or "AAC user"
    st.markdown(
        f"<div style='font-size:14px;font-weight:600;color:#1F2937;"
        f"margin-bottom:8px;'>Conversation (last {len(history)})</div>",
        unsafe_allow_html=True,
    )
    for turn in history:
        partner = (turn.get("partner") or "").strip()
        aac = (turn.get("aac") or "").strip()
        if partner:
            st.markdown(
                "<div style='display:flex;justify-content:flex-start;"
                "margin-bottom:6px;'>"
                "<div style='max-width:75%;padding:8px 12px;border-radius:12px 12px 12px 4px;"
                "background:#F3F4F6;color:#1F2937;font-size:14px;line-height:1.4;'>"
                f"<div style='font-size:11px;color:#6B7280;margin-bottom:2px;'>Partner</div>"
                f"{partner}</div></div>",
                unsafe_allow_html=True,
            )
        if aac:
            st.markdown(
                "<div style='display:flex;justify-content:flex-end;"
                "margin-bottom:14px;'>"
                "<div style='max-width:75%;padding:8px 12px;border-radius:12px 12px 4px 12px;"
                "background:#1E40AF;color:#FFFFFF;font-size:14px;line-height:1.4;'>"
                f"<div style='font-size:11px;color:#BFDBFE;margin-bottom:2px;'>{name}</div>"
                f"{aac}</div></div>",
                unsafe_allow_html=True,
            )
    st.markdown("<div style='margin-bottom:16px;'></div>", unsafe_allow_html=True)


# ---- inspector helpers (UI-06) ----

# Pinned hex codes (UI-SPEC §Color). Each token below is bound to its
# semantic role in a dictionary literal so a context-aware grep can verify
# the role↔hex mapping is intact (issue #7 fix).
_INTENT_HEX = {
    "personal":    "#1E40AF",
    "contextual":  "#0E7490",
    "open-domain": "#6B7280",
}
_INTENT_FALLBACK_BORDER = "#B45309"

_LATENCY_HEX = {
    "green":   ("#16A34A", "#FFFFFF"),
    "yellow":  ("#F59E0B", "#1F2937"),
    "red":     ("#DC2626", "#FFFFFF"),
    "pending": ("#E5E7EB", "#6B7280"),
}

_BUCKET_HEX = {
    "family":        ("#0072B2", "#FFFFFF"),
    "medical":       ("#D55E00", "#FFFFFF"),
    "daily_routine": ("#009E73", "#FFFFFF"),
    "preferences":   ("#CC79A7", "#FFFFFF"),
    "social":        ("#F0E442", "#1F2937"),
}

# Phase 3 BON-01 — yellow fallback chip rendered next to the latency
# chips when result["fallback"] is True. Hex pair MUST match
# _LATENCY_HEX["yellow"] for visual parity.
_FALLBACK_CHIP_HEX = ("#F59E0B", "#1F2937")  # BON-01 yellow fallback chip; matches _LATENCY_HEX["yellow"]


def _latency_token(total_ms: int) -> str:
    """Map a total latency in ms to one of {green, yellow, red}.

    Thresholds are pulled from p_config (LATENCY_GREEN_MS = 6000,
    LATENCY_YELLOW_MS = 8000) — never inlined.
    """
    if total_ms < p_config.LATENCY_GREEN_MS:
        return "green"
    if total_ms < p_config.LATENCY_YELLOW_MS:
        return "yellow"
    return "red"


def _intent_chip_html(class_: str, confidence: float, fallback: bool) -> str:
    """Render the intent chip pill.

    Per UI-SPEC: when intent_fallback_used is True, render the base
    intent color AND overlay an amber 2px left border — do NOT replace
    the base color, since fallback is orthogonal to which class was
    returned.
    """
    bg = _INTENT_HEX.get(class_, "#6B7280")
    suffix = " <i>(fallback)</i>" if fallback else ""
    border_css = (
        f"border-left: 2px solid {_INTENT_FALLBACK_BORDER};"
        if fallback
        else ""
    )
    return (
        f"<span style='display:inline-block;padding:4px 10px;border-radius:6px;"
        f"font-family:Roboto Mono, monospace;font-size:13px;color:#FFFFFF;"
        f"background:{bg};{border_css}'>"
        f"{class_} ({confidence:.2f}){suffix}</span>"
    )


def _latency_chip_html(stage: str, ms: int, token: str) -> str:
    """One latency chip pill ({stage} {ms}ms) coloured by `token`."""
    bg, fg = _LATENCY_HEX[token]
    return (
        f"<span style='display:inline-block;margin-right:8px;padding:4px 10px;"
        f"border-radius:6px;font-family:Roboto Mono, monospace;font-size:13px;"
        f"background:{bg};color:{fg};'>"
        f"{stage} {ms}ms</span>"
    )


def _fallback_chip_html(model) -> str:
    """Phase 3 BON-01 — yellow `fallback: <model>` chip.

    Rendered alongside the existing latency chips when result["fallback"]
    is True. Returns "" when `model` is None / empty so the inspector can
    safely concat the helper output unconditionally.

    Visual style matches _latency_chip_html exactly (same inline span,
    same border-radius / padding / font) so the chip lands inline with
    the latency row. Hex pair sourced from _FALLBACK_CHIP_HEX, which is
    pinned to _LATENCY_HEX["yellow"] = ("#F59E0B", "#1F2937") per
    CONTEXT.md BON-01 decision.
    """
    if not model:
        return ""
    bg, fg = _FALLBACK_CHIP_HEX
    return (
        f"<span style='display:inline-block;margin-right:8px;padding:4px 10px;"
        f"border-radius:6px;font-family:Roboto Mono, monospace;font-size:13px;"
        f"background:{bg};color:{fg};'>"
        f"fallback: {model}</span>"
    )


def _evidence_row_html(n: int, ev: dict) -> str:
    """One evidence row — left-edge bucket-coloured border + score + snippet."""
    bucket = ev.get("bucket", "")
    bg, fg = _BUCKET_HEX.get(bucket, ("#9CA3AF", "#FFFFFF"))
    text = (ev.get("text") or "")[:80]
    score = float(ev.get("score") or 0.0)
    return (
        f"<div style='border-left: 4px solid {bg};padding:8px 12px;"
        f"margin-bottom:12px;background:#F5F7FA;border-radius:4px;'>"
        f"<div style='font-family:Roboto Mono, monospace;font-size:13px;"
        f"color:#1F2937;'>"
        f"{n}. [<span style='color:{bg};font-weight:600;'>{bucket}</span>]"
        f" &nbsp;score {score:.3f}</div>"
        f"<div style='font-size:14px;color:#1F2937;margin-top:4px;'>"
        f"{text}…</div></div>"
    )


def _render_inspector(last: dict) -> None:
    """Inspector panel (UI-06).

    Order is fixed: Intent (chip + confidence + fallback flag) →
    Cue constraint → Top-3 evidence → 5 latency chips → Bucket priors
    bar chart. UI-SPEC explicitly forbids collapsing this panel into a
    Streamlit expander widget — it is the demo's main read surface.
    """
    st.subheader("Inspector")
    with st.container(border=True):
        # Intent chip (UI-SPEC §Copywriting "Inspector — intent line")
        cls = last["intent_class"]
        conf = float(last["intent_confidence"])
        fb = bool(last["intent_fallback_used"])
        st.markdown(
            f"<div style='font-size:14px;font-weight:600;color:#1F2937;'>"
            f"Intent:</div>"
            f"{_intent_chip_html(cls, conf, fb)}",
            unsafe_allow_html=True,
        )

        # Cue constraint
        cue_constraint = last.get("cue_constraint") or ""
        if cue_constraint:
            cc_text = f'Cue constraint: "{cue_constraint}"'
        else:
            cc_text = "Cue constraint: — (no constraint applied)"
        st.markdown(
            f"<div style='margin-top:12px;font-size:14px;color:#1F2937;'>"
            f"{cc_text}</div>",
            unsafe_allow_html=True,
        )

        # Top-3 evidence
        st.markdown(
            "<div style='margin-top:16px;font-size:14px;font-weight:600;'>"
            "Top-3 evidence</div>",
            unsafe_allow_html=True,
        )
        evidence = last.get("evidence") or []
        if cls == "open-domain":
            st.markdown(
                "<div style='color:#6B7280;font-size:14px;'>"
                "No personal evidence used (open-domain query — generation "
                "runs on profile + general knowledge only).</div>",
                unsafe_allow_html=True,
            )
        elif last.get("no_evidence"):
            st.markdown(
                "<div style='color:#B45309;font-size:14px;'>"
                f"No matching memory found above the evidence floor "
                f"(τ = {pl_config.EVIDENCE_FLOOR}). The model was prompted "
                "to acknowledge this rather than guess.</div>",
                unsafe_allow_html=True,
            )
        else:
            for n, ev in enumerate(evidence[:3], start=1):
                st.markdown(_evidence_row_html(n, ev), unsafe_allow_html=True)

        # Latency chips
        st.markdown(
            "<div style='margin-top:16px;font-size:14px;font-weight:600;'>"
            "Latency</div>",
            unsafe_allow_html=True,
        )
        lat = last["latency_ms"]
        total = int(lat["total"])
        token = _latency_token(total)
        chips = "".join(
            _latency_chip_html(stage, int(lat[stage]), token)
            for stage in ("router", "retrieve", "rerank", "generate", "total")
        )
        # Phase 3 BON-01 — append yellow fallback chip when generation fell back.
        # Uses last.get(...) so pre-BON-01 cached results don't KeyError.
        if last.get("fallback"):
            chips += _fallback_chip_html(last.get("fallback_model"))
        st.markdown(
            f"<div style='display:flex;flex-wrap:wrap;'>{chips}</div>",
            unsafe_allow_html=True,
        )

        # Bucket priors bar chart
        st.markdown(
            "<div style='margin-top:16px;font-size:14px;font-weight:600;'>"
            "Bucket priors</div>",
            unsafe_allow_html=True,
        )
        _render_bucket_prior_chart(st.session_state["folder_slug"])

        # PLAN 03-03 BON-03 — gaze region tiles below the bucket priors chart.
        _render_gaze_regions()


def _render_bucket_prior_chart(persona_id: str) -> None:
    """Bar chart with locked x-axis order (UI-SPEC §Bar chart styling).

    Post-pivot Plan 02-09: the parameter is named `persona_id` for
    backward compatibility with snapshot_priors() (which accepts any
    folder slug). Callers pass `st.session_state["folder_slug"]`.

    The order MUST iterate pl_config.BUCKETS exactly:
        family → medical → daily_routine → preferences → social
    Do NOT alphabetise. snapshot_priors() may return the dict in
    any order; we re-key it via pl_config.BUCKETS to enforce the
    order on the x-axis.
    """
    priors = snapshot_priors(persona_id)
    # UI-SPEC locks the order (no alpha-sort)
    ordered = {b: float(priors.get(b, 1.0)) for b in pl_config.BUCKETS}
    try:
        import pandas as pd
        df = pd.DataFrame(
            {"bucket": list(ordered.keys()), "prior": list(ordered.values())}
        )
        st.bar_chart(df, x="bucket", y="prior", height=220)
    except Exception:
        # Fallback: render as a horizontal text list (still color-coded)
        for b, p in ordered.items():
            bg, fg = _BUCKET_HEX[b]
            st.markdown(
                f"<div style='display:flex;align-items:center;'>"
                f"<span style='display:inline-block;width:120px;color:{bg};"
                f"font-weight:600;'>{b}</span>"
                f"<span style='font-family:Roboto Mono, monospace;'>"
                f"{p:.2f}</span></div>",
                unsafe_allow_html=True,
            )


def _render_gaze_regions() -> None:
    """PLAN 03-03 BON-03 — render 5 normalized gaze-region tiles.

    Each tile is a labelled colored div sized proportionally to its
    BON03_GAZE_REGIONS bbox (5 vertical strips at 20% width each, in
    pl_config.BUCKETS order: family → medical → daily_routine →
    preferences → social).

    The tiles are visual targets — the user gazes at them; the iris
    classifier in perception.gaze_classifier picks up the sustained
    gaze and emits gaze_hit:<bucket> through CueStream. Hold ≥
    GAZE_HOLD_MS = 1.5 s to fire.
    """
    st.markdown(
        "<div style='margin-top:16px;font-size:14px;font-weight:600;'>"
        "Gaze regions (hold ≥ 1.5 s)</div>",
        unsafe_allow_html=True,
    )
    tiles = []
    for bucket, (xmin, ymin, xmax, ymax) in BON03_GAZE_REGIONS.items():
        bg, fg = _BUCKET_HEX[bucket]
        width_pct = (xmax - xmin) * 100.0
        tiles.append(
            f"<div class='gaze-region' style='display:inline-block;"
            f"width:{width_pct:.1f}%;height:48px;background:{bg};color:{fg};"
            f"text-align:center;line-height:48px;font-size:13px;font-weight:600;'>"
            f"{bucket}</div>"
        )
    st.markdown(
        f"<div style='display:flex;width:100%;'>{''.join(tiles)}</div>",
        unsafe_allow_html=True,
    )


def _render_right(right) -> None:
    """Render app title, GROQ banner, partner-input form, candidates, inspector.

    Plan 02-05 replaces the previous placeholder body with the full
    submit-flow implementation. The form uses st.form so pressing Enter
    inside the text input triggers Submit. After submit, the candidates
    row + inspector render below; the empty-state copy only shows on
    the very first paint (before any submit).
    """
    with right:
        st.title("Multimodal AAC Demo")

        # Conversation history (only shows after at least one accepted turn)
        _render_conversation()

        # Partner input + Submit (UI-04) — st.form so Enter triggers submit
        with st.form("partner_form", clear_on_submit=False):
            query = st.text_input(
                "Partner says:",
                key="partner_q",
                placeholder='e.g. "Want to watch a movie tonight?"',
            )
            submitted = st.form_submit_button("Submit", type="primary")

        # Submit flow
        if submitted and query and query.strip():
            _on_submit(query.strip())

        last = st.session_state.get("last_response")
        if last is None:
            # Empty state — show the prompt unless the user has already
            # accepted at least one turn (in which case the conversation
            # trail above is the implicit "we're ready for the next turn").
            if not st.session_state.get("history"):
                st.info(
                    "Submit a partner utterance to see retrieval, intent class, "
                    "and latency for this turn."
                )
                st.markdown(
                    "<div style='color:#6B7280;font-size:16px;'>"
                    "Three candidate responses will appear here after you submit."
                    "</div>",
                    unsafe_allow_html=True,
                )
            else:
                st.caption("Type the next partner utterance above to continue the conversation.")
            return

        _render_candidates(last)
        _render_inspector(last)


# ---------- main layout ----------
def main() -> None:
    """First-run picker-only screen (D-06) when no folder is bound; else the
    two-column layout (40 / 60: left = controls, right = output)."""
    _render_groq_banner()
    if not st.session_state.get("folder_slug"):
        # D-06 first-run picker-only screen — render only the picker block,
        # centred with the headline. Submit form / webcam tile / inspector
        # are hidden until binding succeeds.
        center = st.container()
        with center:
            st.title("Multimodal AAC Demo")
            _render_folder_picker(st, expanded=True)
        return
    # Bound folder — render the full demo layout
    left, right = st.columns([2, 3], gap="medium")
    _render_left(left)
    _render_right(right)


main()
