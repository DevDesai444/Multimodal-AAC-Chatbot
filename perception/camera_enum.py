"""OS-specific friendly camera-name resolution (Plan 02-08 Warning-5 closure).

Plan 02-09's camera selectbox sorts detected cameras by `_PREFER_CAM_RE` to
surface the FaceTime / Built-in / Internal camera FIRST — but only if the
`name` string actually contains those tokens. cv2.VideoCapture does NOT expose
device names portably; on macOS in particular, every camera comes back as
`f"Camera {i}"` from cv2 alone, so the sort degenerates and the iPhone
Continuity Camera ends up first when paired (the Test 1 bug from
02-HUMAN-UAT.md).

This module patches that gap by reading device names from OS-specific sources:
  - macOS: `system_profiler SPCameraDataType` (subprocess; ~200-500 ms first call)
  - Linux: `/sys/class/video4linux/videoN/name` (sysfs; instant)
  - Windows + unknown: returns `f"Camera {i}"` (no clean name source without
    pywin32; the Streamlit selectbox still renders)

The mapping is built lazily on first call to `friendly_name_for_index(i)`
and cached at module level for the rest of the process lifetime. Subprocess
errors / timeouts degrade gracefully to the f"Camera {i}" fallback.

LAZY-IMPORT DISCIPLINE: this module imports ONLY `subprocess`, `os`, `re`,
`sys`, `pathlib`. It does NOT import cv2, mediapipe, streamlit, or any
heavy module — `import perception.camera_enum` MUST stay free of the cv stack.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import Optional

# Cached index → friendly name map. None means "not yet built". Empty dict
# means "built but no usable names found — degrade to f'Camera {i}'".
_CACHE: Optional[dict[int, str]] = None
_SYSTEM_PROFILER_TIMEOUT_S = 1.5
_LINUX_V4L_DIR = "/sys/class/video4linux"


def _build_cache_macos() -> dict[int, str]:
    """Parse `system_profiler SPCameraDataType` output to enumerate AVFoundation cameras."""
    out: dict[int, str] = {}
    try:
        proc = subprocess.run(
            ["system_profiler", "SPCameraDataType"],
            capture_output=True,
            text=True,
            timeout=_SYSTEM_PROFILER_TIMEOUT_S,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return out
    if proc.returncode != 0:
        return out

    # Output shape (sample):
    #
    #   Camera:
    #
    #       FaceTime HD Camera (Built-in):
    #
    #         Model ID: ...
    #         ...
    #
    #       iPhone (3) Camera:
    #
    #         Model ID: ...
    #
    # Header lines are 4-space-indented + end with ":". Extract them in order.
    name_re = re.compile(r"^    ([^\s].+?):\s*$")
    idx = 0
    for line in proc.stdout.splitlines():
        m = name_re.match(line)
        if m:
            name = m.group(1).strip()
            # Skip the top-level "Camera" header itself (no leading 4-space indent
            # would match — but defensive: strip the colon and check)
            if name.lower() == "camera":
                continue
            out[idx] = name
            idx += 1
    return out


def _build_cache_linux() -> dict[int, str]:
    """Read /sys/class/video4linux/videoN/name for each enumerated device."""
    out: dict[int, str] = {}
    base = Path(_LINUX_V4L_DIR)
    if not base.is_dir():
        return out
    entries = sorted(base.iterdir(), key=lambda p: p.name)
    n = re.compile(r"^video(\d+)$")
    for entry in entries:
        m = n.match(entry.name)
        if not m:
            continue
        idx = int(m.group(1))
        name_path = entry / "name"
        if name_path.exists():
            try:
                name = name_path.read_text(encoding="utf-8", errors="replace").strip()
                if name:
                    out[idx] = name
            except OSError:
                pass
    return out


def _build_cache() -> dict[int, str]:
    """Dispatch to the OS-specific cache builder. Empty dict on Windows / unknown."""
    plat = sys.platform
    if plat == "darwin":
        return _build_cache_macos()
    if plat.startswith("linux"):
        return _build_cache_linux()
    # Windows / unknown → no friendly names; caller falls back to f"Camera {i}"
    return {}


def friendly_name_for_index(index: int) -> str:
    """Return a friendly device name for the given cv2 camera index.

    Falls back to `f"Camera {index}"` when:
      - The OS-specific helper returns no entry for `index` (mismatch between
        cv2's enumeration order and the OS's, OR the OS returned nothing).
      - The OS isn't macOS / Linux.
      - The subprocess / sysfs read failed.

    First call builds + caches the index → name map. Subsequent calls are O(1).
    """
    global _CACHE
    if _CACHE is None:
        _CACHE = _build_cache()
    return _CACHE.get(index, f"Camera {index}")


def reset_cache() -> None:
    """Test hook: drop the cache so the next friendly_name_for_index call rebuilds."""
    global _CACHE
    _CACHE = None
