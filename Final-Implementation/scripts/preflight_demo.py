#!/usr/bin/env python3
"""Pre-flight demo readiness gate (Plan 05-01 Task 1; closes DOC-03).

Run this script BEFORE recording the demo video or before the May 6 in-class
live demo. It performs 10 fast checks and prints a clean PASS/WARN/FAIL line
per check, plus a summary line and a non-zero exit code on any FAIL.

Checks (CONTEXT.md <decisions> Pre-flight checklist source-of-truth):

  1. env_var                          GROQ_API_KEY present in os.environ.
  2. dotenv_file                      .env at repo root with non-empty key line.
  3. cv_stack_importable              cv2 + mediapipe importable (NON-FATAL warn).
  4. chromadb_for_sample_folder       chroma_db/aac_user_01/ exists with collections.
  5. streamlit_boot                   `streamlit run app.py` reaches /_stcore/health=ok in <12s.
  6. webcam_index_0_is_builtin        cv2 index 0 is NOT iPhone / Continuity Camera.
  7. fixture_folder_files             aac_user_0{1,2,3} have profile.json + memories.json + eval_queries.json.
  8. pytest_offline_green             pytest -q (with 2 known-flake deselects) exits 0.
  9. lazy_import_discipline           import perception leaves cv2 + mediapipe out of sys.modules.
  10. demo_version_anchor_in_git_history    c70d7c0 reachable from HEAD.

Lazy-import discipline: this script imports ONLY stdlib at top level. cv2,
mediapipe, streamlit, chromadb are all loaded inside check functions or in
subprocesses, so `python scripts/preflight_demo.py --help` is instant.

Usage:
    python scripts/preflight_demo.py
    python scripts/preflight_demo.py --skip pytest_offline_green,streamlit_boot
    python scripts/preflight_demo.py --help

Exit code:
    0  zero FAILs (warnings allowed).
    1  one or more FAILs.
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, List, Tuple

# Status string literals — kept as bare strings (not Enum) so the script
# can run on a stripped-down Python without `enum` imports if the demo
# laptop is in a weird state.
PASS = "PASS"
WARN = "WARN"
FAIL = "FAIL"

# Demo-version anchor commit hash from CLAUDE.md / Phase 2 carry-forward.
# Kept as a literal so the c70d7c0 grep regression in the plan finds it.
DEMO_VERSION_ANCHOR = "c70d7c0"

# Streamlit boot ceiling per Plan 05-01 acceptance criteria.
STREAMLIT_BOOT_CEILING_S = 12

# Repo root resolution: this file lives in scripts/, so repo root is one up.
REPO_ROOT = Path(__file__).resolve().parent.parent

# Tuple shape for every check return value.
CheckResult = Tuple[str, str, str]  # (check_name, status, detail)


# ---------------------------------------------------------------------------
# Check 1: env_var
# ---------------------------------------------------------------------------
def _check_env_var() -> CheckResult:
    """GROQ_API_KEY must be present and non-empty in os.environ."""
    name = "env_var"
    val = os.environ.get("GROQ_API_KEY", "")
    if not val:
        return (name, FAIL, "GROQ_API_KEY is unset or empty in os.environ; "
                            "the demo Groq generation calls will 401.")
    if val.strip() in ("", "your-key-here", "REPLACE_ME"):
        return (name, FAIL, f"GROQ_API_KEY looks like a placeholder ({val!r}); "
                            "paste a real key from https://console.groq.com/keys.")
    return (name, PASS, f"GROQ_API_KEY set ({len(val)} chars).")


# ---------------------------------------------------------------------------
# Check 2: dotenv_file
# ---------------------------------------------------------------------------
def _check_dotenv_file() -> CheckResult:
    """`.env` exists at repo root with a non-placeholder GROQ_API_KEY line."""
    name = "dotenv_file"
    dotenv = REPO_ROOT / ".env"
    if not dotenv.exists():
        return (name, FAIL, f".env not found at {dotenv}; "
                            "run `cp .env.example .env` and edit GROQ_API_KEY.")
    try:
        body = dotenv.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return (name, FAIL, f"cannot read .env: {exc!r}")
    found_line = None
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("#") or "=" not in s:
            continue
        k, _, v = s.partition("=")
        if k.strip() == "GROQ_API_KEY":
            found_line = v.strip().strip('"').strip("'")
            break
    if found_line is None:
        return (name, FAIL, ".env missing GROQ_API_KEY=... line.")
    if not found_line:
        return (name, FAIL, ".env GROQ_API_KEY is empty.")
    if found_line in ("your-key-here", "REPLACE_ME"):
        return (name, FAIL, f".env GROQ_API_KEY is a placeholder ({found_line!r}).")
    return (name, PASS, f".env present with non-empty GROQ_API_KEY ({len(found_line)} chars).")


# ---------------------------------------------------------------------------
# Check 3: cv_stack_importable (combines cv2 + mediapipe; NON-FATAL warn)
# ---------------------------------------------------------------------------
def _check_cv_stack_importable() -> CheckResult:
    """cv2 + mediapipe must import; failure is WARN (SIMULATED-cue is the safe demo path)."""
    name = "cv_stack_importable"
    missing: List[str] = []
    versions: List[str] = []

    # Run each import in a subprocess so the parent script keeps lazy-import
    # discipline. Each subprocess is bounded to <5s.
    for mod_name in ("cv2", "mediapipe"):
        py_code = (
            f"import {mod_name}; "
            f"v = getattr({mod_name}, '__version__', 'unknown'); "
            f"print(v)"
        )
        try:
            proc = subprocess.run(
                [sys.executable, "-c", py_code],
                capture_output=True,
                text=True,
                timeout=10,
            )
        except subprocess.TimeoutExpired:
            missing.append(f"{mod_name} (import timed out)")
            continue
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout).strip().splitlines()
            err_tail = err[-1] if err else "(no stderr)"
            missing.append(f"{mod_name} ({err_tail})")
        else:
            versions.append(f"{mod_name}={proc.stdout.strip() or 'imported'}")

    if missing:
        return (name, WARN,
                "cv stack partial import — SIMULATED-cue mode is the safe demo "
                "fallback (CONTEXT.md). Missing/failed: " + "; ".join(missing) +
                (f"; OK: {', '.join(versions)}" if versions else ""))
    return (name, PASS, "cv stack importable: " + ", ".join(versions))


# ---------------------------------------------------------------------------
# Check 4: chromadb_for_sample_folder
# ---------------------------------------------------------------------------
def _check_chromadb_for_sample_folder() -> CheckResult:
    """./chroma_db/aac_user_01/ must exist with at least one collection-shaped subdir."""
    name = "chromadb_for_sample_folder"
    target = REPO_ROOT / "chroma_db" / "aac_user_01"
    if not target.is_dir():
        return (name, FAIL,
                f"{target} does not exist; run `python -m pipeline.ingest --folder data/aac_user_01` "
                "to pre-warm the demo collection.")
    # Look for chroma.sqlite3 (Chroma 0.5+) OR a UUID-shaped subdirectory
    # (legacy collections layout).
    has_sqlite = (target / "chroma.sqlite3").exists()
    subdirs = [p for p in target.iterdir() if p.is_dir()]
    if not has_sqlite and not subdirs:
        return (name, FAIL,
                f"{target} exists but is empty (no chroma.sqlite3 + no collection subdirs).")
    detail_parts = []
    if has_sqlite:
        detail_parts.append("chroma.sqlite3 present")
    if subdirs:
        detail_parts.append(f"{len(subdirs)} collection subdir(s)")
    return (name, PASS, f"{target} OK: " + ", ".join(detail_parts))


# ---------------------------------------------------------------------------
# Check 5: streamlit_boot
# ---------------------------------------------------------------------------
def _check_streamlit_boot() -> CheckResult:
    """Spawn `streamlit run app.py` headless on port 8599; poll /_stcore/health for 'ok'."""
    name = "streamlit_boot"
    app_py = REPO_ROOT / "app.py"
    if not app_py.exists():
        return (name, FAIL, f"{app_py} not found.")

    # Pick a free port near 8599 to avoid stomping a dev's existing streamlit.
    port = _find_free_port(8599, 8650)
    if port is None:
        return (name, FAIL, "no free port in 8599..8650; close some processes and retry.")

    cmd = [
        sys.executable, "-m", "streamlit", "run", str(app_py),
        "--server.headless", "true",
        "--server.port", str(port),
        "--server.address", "127.0.0.1",
        "--browser.gatherUsageStats", "false",
    ]
    proc = None
    health_url = f"http://127.0.0.1:{port}/_stcore/health"
    try:
        # Don't pollute terminal; capture both streams.
        proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        deadline = time.monotonic() + STREAMLIT_BOOT_CEILING_S  # 12 s ceiling
        last_err = "no response yet"
        while time.monotonic() < deadline:
            # Bail early if the subprocess already died.
            if proc.poll() is not None:
                return (name, FAIL,
                        f"streamlit subprocess exited with code {proc.returncode} "
                        f"before /_stcore/health responded.")
            try:
                with urllib.request.urlopen(health_url, timeout=1.5) as resp:
                    body = resp.read().decode("utf-8", errors="replace").strip()
                    if "ok" in body.lower():
                        return (name, PASS,
                                f"streamlit /_stcore/health returned {body!r} on port {port}.")
                    last_err = f"unexpected body: {body!r}"
            except (urllib.error.URLError, ConnectionError, socket.timeout, OSError) as exc:
                last_err = repr(exc)
            time.sleep(0.4)
        return (name, FAIL,
                f"streamlit did not return ok within {STREAMLIT_BOOT_CEILING_S}s "
                f"on {health_url} (last error: {last_err}).")
    finally:
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    proc.kill()
            except OSError:
                pass


def _find_free_port(start: int, end_exclusive: int) -> int | None:
    """Probe ports [start, end_exclusive) and return the first one that bind succeeds."""
    for port in range(start, end_exclusive):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return None


# ---------------------------------------------------------------------------
# Check 6: webcam_index_0_is_builtin
# ---------------------------------------------------------------------------
def _check_webcam_index_0_is_builtin() -> CheckResult:
    """cv2 index 0 must NOT be an iPhone Continuity Camera (CLAUDE.md hard rule).

    Strategy:
      - First try perception.camera_enum.friendly_name_for_index(0); if the
        name looks like iPhone / Continuity, FAIL.
      - If perception.camera_enum is unavailable (Plan 02-08 not landed), fall
        back to a cv2.VideoCapture(0).read() probe; WARN if cv2 is missing.
    """
    name = "webcam_index_0_is_builtin"

    # Try the friendly-name path first (subprocess so we keep lazy imports).
    py_code = (
        "import sys; sys.path.insert(0, %r); "
        "from perception.camera_enum import friendly_name_for_index; "
        "print(friendly_name_for_index(0))"
    ) % str(REPO_ROOT)
    try:
        proc = subprocess.run(
            [sys.executable, "-c", py_code],
            capture_output=True,
            text=True,
            timeout=10,
            cwd=str(REPO_ROOT),
        )
    except subprocess.TimeoutExpired:
        proc = None

    if proc is not None and proc.returncode == 0:
        friendly = (proc.stdout or "").strip()
        lowered = friendly.lower()
        if "iphone" in lowered or "continuity" in lowered:
            return (name, FAIL,
                    f"cv2 index 0 looks like an iPhone Continuity Camera ({friendly!r}); "
                    "toggle Continuity Camera OFF in System Settings → AirDrop & Handoff "
                    "OR pick a different camera in the app sidebar (Plan 02-09).")
        if friendly and not friendly.startswith("Camera "):
            return (name, PASS, f"cv2 index 0 = {friendly!r} (looks built-in).")
        # Friendly-name resolution returned the f"Camera {i}" fallback —
        # do a cv2 probe to at least confirm SOMETHING opens.
        # Fall through to the cv2-probe path below.

    # Fallback: try a cv2 probe in a subprocess.
    probe_code = (
        "import cv2, sys; "
        "cap = cv2.VideoCapture(0); "
        "ok = cap.isOpened(); "
        "cap.release(); "
        "sys.exit(0 if ok else 2)"
    )
    try:
        probe = subprocess.run(
            [sys.executable, "-c", probe_code],
            capture_output=True,
            text=True,
            timeout=8,
        )
    except subprocess.TimeoutExpired:
        return (name, WARN, "cv2 probe of index 0 timed out (>8s); SIMULATED-cue is the safe demo path.")
    if probe.returncode == 0:
        return (name, PASS, "cv2 index 0 opened (no friendly name available).")
    err = (probe.stderr or probe.stdout).strip().splitlines()
    err_tail = err[-1] if err else "(no output)"
    if probe.returncode == 2:
        return (name, WARN,
                "cv2 index 0 did not open; SIMULATED-cue is the safe demo path. " +
                err_tail)
    return (name, WARN,
            f"cv2 probe failed (rc={probe.returncode}); SIMULATED-cue is the safe demo path. " +
            err_tail)


# ---------------------------------------------------------------------------
# Check 7: fixture_folder_files
# ---------------------------------------------------------------------------
def _check_fixture_folder_files() -> CheckResult:
    """data/aac_user_0{1,2,3}/{profile,memories,eval_queries}.json must all exist."""
    name = "fixture_folder_files"
    expected_files = ("profile.json", "memories.json", "eval_queries.json")
    missing: List[str] = []
    found: List[str] = []
    for slug in ("aac_user_01", "aac_user_02", "aac_user_03"):
        folder = REPO_ROOT / "data" / slug
        for fname in expected_files:
            target = folder / fname
            if target.exists():
                found.append(f"{slug}/{fname}")
            else:
                missing.append(f"{slug}/{fname}")
    if missing:
        return (name, FAIL,
                f"missing fixture file(s): {', '.join(missing)}")
    return (name, PASS, f"{len(found)}/9 fixture files present.")


# ---------------------------------------------------------------------------
# Check 8: pytest_offline_green
# ---------------------------------------------------------------------------
def _check_pytest_offline_green() -> CheckResult:
    """pytest -q with 2 known-flake deselects must exit 0."""
    name = "pytest_offline_green"
    cmd = [
        sys.executable, "-m", "pytest", "-q",
        "--deselect", "tests/test_pipeline_smoke.py::test_latency_under_budget",
        "--deselect", "tests/test_pipeline_smoke.py::test_personal_bucket_hit_rate_e2e",
    ]
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=300,  # 5 min ceiling — the offline sweep is ~45s typically.
        )
    except subprocess.TimeoutExpired:
        return (name, FAIL, "pytest exceeded 300s ceiling.")
    last_lines = (proc.stdout or "").strip().splitlines()
    summary = last_lines[-1] if last_lines else "(no stdout)"
    if proc.returncode == 0:
        return (name, PASS, f"pytest green: {summary}")
    # Capture FAIL with the summary line for the recorder to triage.
    err_tail = (proc.stderr or "").strip().splitlines()[-3:]
    return (name, FAIL, f"pytest exit={proc.returncode}: {summary} | stderr-tail: {' / '.join(err_tail)}")


# ---------------------------------------------------------------------------
# Check 9: lazy_import_discipline
# ---------------------------------------------------------------------------
def _check_lazy_import_discipline() -> CheckResult:
    """import perception + import pipeline.ingest must not pull cv2 / mediapipe / streamlit."""
    name = "lazy_import_discipline"
    py_code = (
        "import sys; "
        "import perception; "
        "assert 'cv2' not in sys.modules, 'cv2 leaked into sys.modules from import perception'; "
        "assert 'mediapipe' not in sys.modules, 'mediapipe leaked'; "
        "import pipeline.ingest; "
        "assert 'streamlit' not in sys.modules, 'streamlit leaked from pipeline.ingest'; "
        "assert 'cv2' not in sys.modules, 'cv2 leaked from pipeline.ingest'; "
        "print('LAZY_OK')"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", py_code],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.TimeoutExpired:
        return (name, FAIL, "lazy-import probe exceeded 30s.")
    if proc.returncode == 0 and "LAZY_OK" in (proc.stdout or ""):
        return (name, PASS, "import perception + pipeline.ingest stay free of cv2/mediapipe/streamlit.")
    err = (proc.stderr or proc.stdout).strip().splitlines()
    err_tail = err[-1] if err else "(no output)"
    return (name, FAIL, f"lazy-import discipline broken: {err_tail}")


# ---------------------------------------------------------------------------
# Check 10: demo_version_anchor_in_git_history
# ---------------------------------------------------------------------------
def _check_demo_version_anchor_in_git_history() -> CheckResult:
    """Demo-version anchor c70d7c0 must exist locally AND be reachable from HEAD."""
    name = "demo_version_anchor_in_git_history"
    # Step 1: confirm the commit object is present locally (could be missing on
    # a shallow clone).
    try:
        cat = subprocess.run(
            ["git", "cat-file", "-e", DEMO_VERSION_ANCHOR],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        return (name, FAIL, f"git cat-file failed: {exc!r}")
    if cat.returncode != 0:
        return (name, FAIL,
                f"commit {DEMO_VERSION_ANCHOR} not found locally; "
                "this is the demo-version anchor (CLAUDE.md). "
                "Run `git fetch --all` or unshallow the clone.")

    # Step 2: confirm the anchor is reachable from HEAD (i.e., HEAD descends
    # from c70d7c0). `git rev-list --ancestry-path c70d7c0..HEAD -n 1` exits
    # 0 with a hash on stdout if reachable.
    try:
        rev = subprocess.run(
            ["git", "rev-list", "--ancestry-path",
             f"{DEMO_VERSION_ANCHOR}..HEAD", "-n", "1"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        return (name, FAIL, f"git rev-list failed: {exc!r}")
    if rev.returncode != 0:
        return (name, FAIL, f"git rev-list exit={rev.returncode}: {rev.stderr.strip()!r}")
    if not rev.stdout.strip():
        return (name, FAIL,
                f"{DEMO_VERSION_ANCHOR} is NOT reachable from HEAD; "
                "the demo-version anchor was rewritten or HEAD diverged.")
    return (name, PASS,
            f"demo-version anchor {DEMO_VERSION_ANCHOR} reachable from HEAD "
            f"(descendant: {rev.stdout.strip()[:7]}).")


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------
ALL_CHECKS: List[Tuple[str, Callable[[], CheckResult]]] = [
    ("env_var", _check_env_var),
    ("dotenv_file", _check_dotenv_file),
    ("cv_stack_importable", _check_cv_stack_importable),
    ("chromadb_for_sample_folder", _check_chromadb_for_sample_folder),
    ("streamlit_boot", _check_streamlit_boot),
    ("webcam_index_0_is_builtin", _check_webcam_index_0_is_builtin),
    ("fixture_folder_files", _check_fixture_folder_files),
    ("pytest_offline_green", _check_pytest_offline_green),
    ("lazy_import_discipline", _check_lazy_import_discipline),
    ("demo_version_anchor_in_git_history", _check_demo_version_anchor_in_git_history),
]


def _format_line(name: str, status: str, detail: str) -> str:
    """[STATUS] <name>  —  <detail>, with status colored if stdout is a TTY."""
    pad = max(0, 36 - len(name))
    base = f"[{status:<4}] {name}{' ' * pad}—  {detail}"
    if not sys.stdout.isatty():
        return base
    color = {
        PASS: "\033[32m",   # green
        WARN: "\033[33m",   # yellow
        FAIL: "\033[31m",   # red
    }.get(status, "")
    reset = "\033[0m"
    return f"{color}{base}{reset}"


def _parse_args(argv: List[str]) -> argparse.Namespace:
    """Build the argparse CLI for `python scripts/preflight_demo.py`."""
    parser = argparse.ArgumentParser(
        description="Demo readiness pre-flight gate. Run BEFORE recording outputs/demo_video.mp4.",
        epilog="Anchor: %s. See CLAUDE.md for hard rules and the macOS Continuity Camera caveat." % DEMO_VERSION_ANCHOR,
    )
    parser.add_argument(
        "--skip",
        type=str,
        default="",
        help="Comma-separated list of check names to skip "
             "(e.g. --skip pytest_offline_green,streamlit_boot for fast re-runs).",
    )
    return parser.parse_args(argv)


def main(argv: List[str] | None = None) -> int:
    """Run all (un-skipped) checks. Print one line per check + summary. Return exit code."""
    args = _parse_args(argv if argv is not None else sys.argv[1:])
    skip_set = {s.strip() for s in args.skip.split(",") if s.strip()}

    # Validate the --skip names against the known check set so a typo doesn't
    # silently produce a "fully passed" report.
    known_names = {n for n, _ in ALL_CHECKS}
    unknown = skip_set - known_names
    if unknown:
        print(f"ERROR: --skip contains unknown check name(s): {', '.join(sorted(unknown))}",
              file=sys.stderr)
        print(f"Valid check names: {', '.join(sorted(known_names))}", file=sys.stderr)
        return 2

    print(f"Pre-flight demo readiness gate (anchor {DEMO_VERSION_ANCHOR}, repo root {REPO_ROOT})")
    if skip_set:
        print(f"Skipping: {', '.join(sorted(skip_set))}")
    print("-" * 72)

    n_pass = 0
    n_warn = 0
    n_fail = 0
    n_skip = 0
    for name, fn in ALL_CHECKS:
        if name in skip_set:
            print(_format_line(name, "SKIP", "explicitly skipped via --skip"))
            n_skip += 1
            continue
        try:
            check_name, status, detail = fn()
        except Exception as exc:  # noqa: BLE001 — we want to keep going on any check
            check_name, status, detail = name, FAIL, f"unexpected exception: {exc!r}"
        print(_format_line(check_name, status, detail))
        if status == PASS:
            n_pass += 1
        elif status == WARN:
            n_warn += 1
        else:
            n_fail += 1

    print("-" * 72)
    total = len(ALL_CHECKS) - n_skip
    print(f"{n_pass}/{total} passed, {n_warn} warnings, {n_fail} failed, {n_skip} skipped")
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
