"""Unit tests for scripts/build_submission_zip.py — DOC-05 Plan 05-05 Task 2.

Coverage (7 tests):
  1. test_zip_builder_imports_lazily        — script is pure-stdlib; no
                                                third-party modules pulled
                                                at import time (subprocess).
  2. test_zip_builder_produces_valid_zip    — runs the script against a
                                                synthetic --repo-root that
                                                has every REQUIRED artifact;
                                                opens the zip and checks the
                                                namelist.
  3. test_zip_builder_excludes_dotenv       — `.env` (the secret) MUST NOT
                                                appear in the zip. .env.example
                                                IS allowed (template).
  4. test_zip_builder_excludes_pycache      — `__pycache__` substring MUST
                                                NOT appear anywhere in
                                                namelist().
  5. test_zip_builder_excludes_planning     — `.planning/` MUST NOT appear
                                                anywhere in namelist().
  6. test_zip_builder_excludes_eval_run_jsonl — `outputs/eval_run_*.jsonl`
                                                files MUST NOT be in zip.
  7. test_zip_builder_fails_when_required_missing — synthetic repo-root
                                                without `paper/main.pdf`;
                                                expect exit 1 + missing list.

All tests use `tmp_path` to build a fake repo root, so the suite does NOT
depend on `paper/main.pdf` existing in the real repo. Total runtime < 5 s.

The "imports lazily" gate catches accidental `import streamlit` / `import
chromadb` / `import pptx` regressions in the build script.
"""
from __future__ import annotations

import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = REPO_ROOT / "scripts" / "build_submission_zip.py"


# ---------------------------------------------------------------------------
# Fixture: build a synthetic repo-root containing every REQUIRED artifact
# (and a couple of OPTIONAL ones), so the build script can run end-to-end
# without touching the real paper/main.pdf etc.
# ---------------------------------------------------------------------------
def _make_fake_repo(root: Path, *, with_paper_pdf: bool = True) -> Path:
    """Create a synthetic repo-root tree under `root`. Returns root."""
    # Files
    (root / "app.py").write_text("# fake app\nprint('hello')\n")
    (root / "requirements.txt").write_text("chromadb>=0.5\npython-dotenv\n")
    (root / "README.md").write_text("# Fake README\nQuickstart placeholder.\n" * 60)
    (root / ".env.example").write_text("GROQ_API_KEY=your-key-here\n")

    # Top-level dirs with at least one file each
    for name in ("pipeline", "perception", "eval", "data", "scripts"):
        d = root / name
        d.mkdir()
        (d / "__init__.py").write_text("")
        (d / f"{name}_smoke.py").write_text(f"# {name} smoke\n" * 20)

    # paper/ with main.pdf
    paper = root / "paper"
    paper.mkdir()
    (paper / "main.tex").write_text("\\documentclass{article}\n\\begin{document}\nFake.\n\\end{document}\n")
    if with_paper_pdf:
        # Write a fake "PDF" file >1KB so we hit a non-trivial total zip size
        (paper / "main.pdf").write_bytes(b"%PDF-1.4\nfake pdf content " * 200)

    # Items that MUST be excluded — we drop them in the fake repo to verify
    # the matcher actually scrubs them.
    (root / ".env").write_text("GROQ_API_KEY=secret-do-not-ship\n")  # SECRET
    pycache = root / "pipeline" / "__pycache__"
    pycache.mkdir()
    (pycache / "intent.cpython-311.pyc").write_bytes(b"\x00" * 50)
    planning = root / ".planning"
    planning.mkdir()
    (planning / "STATE.md").write_text("# state\n")
    outputs = root / "outputs"
    outputs.mkdir()
    (outputs / "eval_run_2026-05-04T12-43-40.jsonl").write_text('{"row": 1}\n')
    (outputs / "streamlit_bon02.log").write_text("streamlit boot logs\n")

    # Pad app.py so total uncompressed bytes well-exceed 1MB; this lets us
    # exercise the "zip > 1MB" assertion in post_zip_assertions.
    (root / "app.py").write_text("# pad\n" + ("x = 1\n" * 100_000))
    return root


def _run_builder(repo_root: Path, *extra_args: str) -> subprocess.CompletedProcess:
    """Invoke the build script with --repo-root <repo_root>. Returns CompletedProcess."""
    out_path = repo_root / "outputs" / "ProjectPhase3_test.zip"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        sys.executable,
        str(SCRIPT_PATH),
        "--repo-root", str(repo_root),
        "--ubid", "test",
        "--out", str(out_path),
        *extra_args,
    ]
    # Strip GSD_UBID from env so the test is hermetic.
    env = {k: v for k, v in os.environ.items() if k != "GSD_UBID"}
    return subprocess.run(
        cmd, capture_output=True, text=True, env=env, timeout=60,
    )


# ---------------------------------------------------------------------------
# 1. Lazy-import discipline
# ---------------------------------------------------------------------------
def test_zip_builder_imports_lazily():
    """`import build_submission_zip` must NOT pull any third-party module.
    Pure stdlib only: zipfile, fnmatch, pathlib, subprocess, argparse, sys, os, re.
    """
    code = (
        "import sys\n"
        "sys.path.insert(0, %r)\n"
        "import build_submission_zip\n"
        "for mod in ('chromadb', 'streamlit', 'pptx', 'sentence_transformers',\n"
        "  'mediapipe', 'cv2', 'groq', 'numpy', 'pandas', 'sklearn', 'matplotlib'):\n"
        "    assert mod not in sys.modules, f'eager third-party import: {mod}'\n"
        "print('OK')\n"
    ) % str(SCRIPT_PATH.parent)
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, (
        f"lazy-import gate failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    assert "OK" in result.stdout


# ---------------------------------------------------------------------------
# 2. Produces a valid zip
# ---------------------------------------------------------------------------
def test_zip_builder_produces_valid_zip(tmp_path):
    """End-to-end run against a synthetic repo: zip opens, namelist is
    >= 8 entries (5 dirs + 4 files), required entries all present."""
    repo = _make_fake_repo(tmp_path)
    result = _run_builder(repo)
    assert result.returncode == 0, (
        f"build failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    zip_path = repo / "outputs" / "ProjectPhase3_test.zip"
    assert zip_path.exists(), f"zip not produced at {zip_path}"
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    # At minimum we need every REQUIRED file: app.py, requirements.txt,
    # README.md, .env.example, paper/main.pdf, plus at least one entry in
    # each of pipeline/ perception/ eval/ data/ scripts/.
    assert len(names) >= 8, f"too few entries: {len(names)}, names={names}"
    have = set(names)
    must_have = {"app.py", "requirements.txt", "README.md",
                 ".env.example", "paper/main.pdf"}
    missing = must_have - have
    assert not missing, f"required entries missing from zip: {missing}"
    for top in ("pipeline", "perception", "eval", "data", "scripts"):
        assert any(n.startswith(top + "/") for n in names), \
            f"no entries under {top}/ in zip"


# ---------------------------------------------------------------------------
# 3. Excludes .env (security gate)
# ---------------------------------------------------------------------------
def test_zip_builder_excludes_dotenv(tmp_path):
    """The `.env` secret file MUST NEVER appear in the zip. `.env.example`
    (the non-secret template) IS allowed."""
    repo = _make_fake_repo(tmp_path)
    # Sanity-check that the fixture does drop a .env in the fake repo
    # so the test is meaningful (matcher must scrub it).
    assert (repo / ".env").exists(), "fixture missing .env"
    result = _run_builder(repo)
    assert result.returncode == 0, (
        f"build failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    zip_path = repo / "outputs" / "ProjectPhase3_test.zip"
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    # Match exactly `.env` filename basename (allowing `.env.example`).
    leaked = [n for n in names if n.rsplit("/", 1)[-1] == ".env"]
    assert not leaked, f"SECURITY: .env leaked into zip: {leaked}"
    # Sanity: .env.example is included
    assert ".env.example" in names, "non-secret .env.example template was scrubbed"


# ---------------------------------------------------------------------------
# 4. Excludes __pycache__
# ---------------------------------------------------------------------------
def test_zip_builder_excludes_pycache(tmp_path):
    """`__pycache__` substring MUST NOT appear anywhere in zip namelist."""
    repo = _make_fake_repo(tmp_path)
    # Sanity-check fixture has __pycache__
    assert (repo / "pipeline" / "__pycache__").exists()
    result = _run_builder(repo)
    assert result.returncode == 0, (
        f"build failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    zip_path = repo / "outputs" / "ProjectPhase3_test.zip"
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    leaked = [n for n in names if "__pycache__" in n.split("/")]
    assert not leaked, f"BUILD: __pycache__ leaked into zip: {leaked}"


# ---------------------------------------------------------------------------
# 5. Excludes .planning/
# ---------------------------------------------------------------------------
def test_zip_builder_excludes_planning(tmp_path):
    """`.planning/` (developer-only artefact) MUST NOT appear in zip."""
    repo = _make_fake_repo(tmp_path)
    assert (repo / ".planning" / "STATE.md").exists()
    result = _run_builder(repo)
    assert result.returncode == 0, (
        f"build failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    zip_path = repo / "outputs" / "ProjectPhase3_test.zip"
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    leaked = [n for n in names if ".planning" in n.split("/")]
    assert not leaked, f"BUILD: .planning leaked into zip: {leaked}"


# ---------------------------------------------------------------------------
# 6. Excludes outputs/eval_run_*.jsonl
# ---------------------------------------------------------------------------
def test_zip_builder_excludes_eval_run_jsonl(tmp_path):
    """`outputs/eval_run_*.jsonl` (raw crash-resume logs) MUST NOT be in zip."""
    repo = _make_fake_repo(tmp_path)
    assert any((repo / "outputs").glob("eval_run_*.jsonl"))
    result = _run_builder(repo)
    assert result.returncode == 0, (
        f"build failed:\nstdout={result.stdout}\nstderr={result.stderr}"
    )
    zip_path = repo / "outputs" / "ProjectPhase3_test.zip"
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
    import fnmatch as _fn
    leaked = [n for n in names if _fn.fnmatch(n, "outputs/eval_run_*.jsonl")]
    assert not leaked, f"BUILD: eval_run_*.jsonl leaked into zip: {leaked}"
    # Also: streamlit_*.log under outputs/ excluded
    leaked_log = [n for n in names if _fn.fnmatch(n, "outputs/streamlit_*.log")]
    assert not leaked_log, f"BUILD: streamlit_*.log leaked into zip: {leaked_log}"


# ---------------------------------------------------------------------------
# 7. Fails when REQUIRED artifact missing
# ---------------------------------------------------------------------------
def test_zip_builder_fails_when_required_missing(tmp_path):
    """Build a fake repo without paper/main.pdf; expect exit 1 with the
    missing list named in stdout/stderr."""
    repo = _make_fake_repo(tmp_path, with_paper_pdf=False)
    assert not (repo / "paper" / "main.pdf").exists(), "fixture should NOT have main.pdf"
    result = _run_builder(repo)
    assert result.returncode == 1, (
        f"build should have failed but returned {result.returncode}; "
        f"stdout={result.stdout}\nstderr={result.stderr}"
    )
    combined = result.stdout + result.stderr
    assert "paper/main.pdf" in combined, (
        f"missing-list should name paper/main.pdf:\n{combined}"
    )
    assert "required artifact missing" in combined.lower(), (
        f"missing-list FAIL preamble not found:\n{combined}"
    )
    # No zip should have been produced (build aborts before write)
    zip_path = repo / "outputs" / "ProjectPhase3_test.zip"
    # NB: We removed any pre-existing zip in the script (idempotent overwrite),
    # but for a fresh fake repo there was nothing to remove, so the file simply
    # never gets written.
    assert not zip_path.exists(), f"zip should NOT exist on REQUIRED-missing failure: {zip_path}"
