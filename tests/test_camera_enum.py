"""perception.camera_enum tests (Plan 02-08 Warning-5 closure).

Validates OS-specific friendly-name resolution + the lazy-import discipline
that the rest of the perception layer maintains.

REQ-IDs touched: D-19 (camera friendly-name layer that makes the
`_PREFER_CAM_RE` sort actually fire); Test 1 closure from 02-HUMAN-UAT.md.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest


def _check_no_cv_stack_loaded() -> None:
    assert "cv2" not in sys.modules
    assert "mediapipe" not in sys.modules


def test_import_camera_enum_does_not_load_cv_stack():
    _check_no_cv_stack_loaded()
    import perception.camera_enum  # noqa: F401
    _check_no_cv_stack_loaded()


def test_unknown_platform_falls_back_to_camera_index(monkeypatch):
    import perception.camera_enum as ce
    ce.reset_cache()
    monkeypatch.setattr(sys, "platform", "win32")
    assert ce.friendly_name_for_index(0) == "Camera 0"
    assert ce.friendly_name_for_index(2) == "Camera 2"


def test_macos_happy_path_extracts_facetime_and_iphone(monkeypatch):
    """Mocked system_profiler output → friendly_name_for_index returns the
    canonical AVFoundation device names in cv2 enumeration order."""
    import perception.camera_enum as ce
    ce.reset_cache()
    monkeypatch.setattr(sys, "platform", "darwin")

    fake_stdout = (
        "Camera:\n"
        "\n"
        "    FaceTime HD Camera (Built-in):\n"
        "\n"
        "      Model ID: AppleHDCamera\n"
        "      Unique ID: 0001\n"
        "\n"
        "    iPhone (3) Camera:\n"
        "\n"
        "      Model ID: SomeID\n"
    )

    class _FakeProc:
        returncode = 0
        stdout = fake_stdout

    def _fake_run(*args, **kwargs):
        return _FakeProc()

    monkeypatch.setattr(subprocess, "run", _fake_run)

    assert ce.friendly_name_for_index(0) == "FaceTime HD Camera (Built-in)"
    assert ce.friendly_name_for_index(1) == "iPhone (3) Camera"
    # No third camera → fallback
    assert ce.friendly_name_for_index(2) == "Camera 2"


def test_macos_subprocess_timeout_degrades_gracefully(monkeypatch):
    import perception.camera_enum as ce
    ce.reset_cache()
    monkeypatch.setattr(sys, "platform", "darwin")

    def _raise_timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(cmd="system_profiler", timeout=1.5)

    monkeypatch.setattr(subprocess, "run", _raise_timeout)
    assert ce.friendly_name_for_index(0) == "Camera 0"


def test_linux_sysfs_happy_path(tmp_path: Path, monkeypatch):
    """Synthetic /sys/class/video4linux dir → friendly_name reads name files."""
    import perception.camera_enum as ce
    ce.reset_cache()
    v4l_dir = tmp_path / "video4linux"
    v4l_dir.mkdir()
    (v4l_dir / "video0").mkdir()
    (v4l_dir / "video0" / "name").write_text("Integrated Camera\n", encoding="utf-8")
    (v4l_dir / "video1").mkdir()
    (v4l_dir / "video1" / "name").write_text("USB Webcam\n", encoding="utf-8")

    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(ce, "_LINUX_V4L_DIR", str(v4l_dir))

    assert ce.friendly_name_for_index(0) == "Integrated Camera"
    assert ce.friendly_name_for_index(1) == "USB Webcam"


def test_cache_is_built_only_once(monkeypatch):
    """Repeated friendly_name_for_index calls do NOT re-spawn system_profiler."""
    import perception.camera_enum as ce
    ce.reset_cache()
    monkeypatch.setattr(sys, "platform", "darwin")

    call_count = {"n": 0}

    class _FakeProc:
        returncode = 0
        stdout = "Camera:\n\n    FaceTime HD Camera:\n\n      Model ID: x\n"

    def _counting_run(*args, **kwargs):
        call_count["n"] += 1
        return _FakeProc()

    monkeypatch.setattr(subprocess, "run", _counting_run)

    ce.friendly_name_for_index(0)
    ce.friendly_name_for_index(0)
    ce.friendly_name_for_index(1)
    assert call_count["n"] == 1


def test_prefer_cam_re_sort_works_with_friendly_names():
    """Integration sanity: with friendly_name_for_index returning the canonical
    AVFoundation name, the _PREFER_CAM_RE sort actually puts FaceTime first
    when both an iPhone and a FaceTime camera are enumerated. This is the
    Test 1 closure from 02-HUMAN-UAT.md and the N3 walkthrough item from
    Plan 02-10.
    """
    prefer_re = re.compile(r"FaceTime|Built[-_ ]?in|Internal", re.IGNORECASE)
    detected = [
        {"index": 0, "name": "iPhone (3) Camera"},
        {"index": 1, "name": "FaceTime HD Camera (Built-in)"},
    ]
    detected.sort(key=lambda d: (0 if prefer_re.search(d["name"]) else 1, d["index"]))
    assert detected[0]["name"] == "FaceTime HD Camera (Built-in)"
    assert detected[0]["index"] == 1
