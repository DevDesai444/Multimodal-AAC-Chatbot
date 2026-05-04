#!/usr/bin/env python3
"""Submission-zip builder (Plan 05-05 Task 1; closes the zip half of DOC-05).

Produces `outputs/ProjectPhase3_<UBid>.zip` deterministically. The zip is
the single source of truth for "what goes to the grader" — it is gated by
a manifest that distinguishes REQUIRED artifacts (paper/main.pdf, app.py,
README.md, ...) from OPTIONAL artifacts (slides.pptx, demo_video.mp4,
plots from `python -m eval`). REQUIRED-missing fails the build fast with
a clear list; OPTIONAL-missing only warns.

Hard rules baked in (CONTEXT.md <decisions> Submission Zip block):

  - `.env` is NEVER shipped (it has the GROQ_API_KEY secret). The
    EXCLUDE_PATTERNS list and a final post-zip namelist scan both gate
    this. `.env.example` (the non-secret template) IS included.
  - `__pycache__/`, `.git/`, `.planning/`, `.venv/`, `*.pyc`, `.DS_Store`,
    `*.log`, `outputs/eval_run_*.jsonl`, `.pytest_cache`, `*.egg-info`
    are excluded.
  - `outputs/streamlit_*.log` is excluded (preflight smoke-boot logs).
  - Demo-version anchor c70d7c0 is byte-stable: this script lives under
    `scripts/` and never edits `pipeline/` / `perception/` / `app.py`.
  - Pure stdlib — no third-party imports. Lazy-import discipline trivially
    preserved (zipfile / fnmatch / pathlib / subprocess / argparse / sys
    are all stdlib).

UBid resolution order:

  1. `--ubid <id>` CLI override.
  2. Env var `GSD_UBID` (if set and non-empty).
  3. `git config user.email` first segment before `@`. Filtered for
     "noreply" / numeric-prefixed GitHub generated emails (which are not
     real UBids); falls through to step 4 in those cases.
  4. Fallback: `unknown` with WARN line.

CLI:

    python scripts/build_submission_zip.py
    python scripts/build_submission_zip.py --ubid devchira
    python scripts/build_submission_zip.py --strict      # promote optional-missing → FAIL
    python scripts/build_submission_zip.py --out outputs/ProjectPhase3_dev.zip

Exit codes:

    0  Zip produced; final assertions all green.
    1  REQUIRED artifact missing OR (with --strict) OPTIONAL missing OR
       post-zip security gate failed (.env leaked or __pycache__ present).
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from typing import List, Tuple

# ---------------------------------------------------------------------------
# Repo root resolution: this file lives in scripts/, so repo root is one up.
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------------------
# Manifest definitions (CONTEXT.md verbatim).
#
# kind, path. kind is "file" or "dir":
#   - "file" entries are single-file inclusions.
#   - "dir" entries are recursively included (subject to EXCLUDE_PATTERNS).
# ---------------------------------------------------------------------------
MANIFEST_REQUIRED: List[Tuple[str, str]] = [
    ("file", "app.py"),
    ("dir", "pipeline"),
    ("dir", "perception"),
    ("dir", "eval"),
    ("dir", "data"),
    ("dir", "scripts"),
    ("file", "requirements.txt"),
    ("file", "README.md"),
    ("dir", "paper"),                           # includes main.tex + main.pdf + figures/
    ("file", ".env.example"),
]

# Paths that must exist INSIDE the zip namelist after build (post-zip
# verification gate). These cover artifacts produced by recursive dir adds
# rather than explicit file manifest entries.
REQUIRED_ZIP_ENTRIES: List[str] = [
    "paper/main.pdf",                           # compiled by scripts/compile_paper.sh on demo laptop
]

MANIFEST_OPTIONAL: List[Tuple[str, str]] = [
    ("dir", "chroma_db"),                       # pre-ingested for sample folders
    ("file", "outputs/slides.pptx"),            # produced by Plan 05-04
    ("file", "outputs/demo_video.mp4"),         # produced by Plan 05-01 Task 4 HUMAN
    ("file", "requirements.lock.txt"),          # produced by freeze_requirements.sh
    ("file", "outputs/phase3_results.json"),    # produced by `python -m eval`
    ("file", "outputs/ablations.json"),         # produced by `python -m eval`
    ("file", "outputs/baseline_vs_phase3.png"), # produced by `python -m eval`
    ("file", "outputs/latency_cdf.png"),        # produced by `python -m eval`
    ("file", "outputs/ablation_p3.png"),        # produced by `python -m eval`
    ("file", "outputs/intent_per_class.png"),   # produced by `python -m eval`
]

# ---------------------------------------------------------------------------
# Exclude patterns (CONTEXT.md <decisions> Submission Zip block, verbatim).
#
# Glob-shaped: `fnmatch.fnmatch(path_or_part, pattern)` matches each path
# component against each pattern. Non-glob entries match by substring or
# exact-component equality.
# ---------------------------------------------------------------------------
EXCLUDE_PATTERNS: List[str] = [
    "__pycache__",
    ".git",
    ".planning",          # planning is a developer artifact, not a deliverable
    ".venv",
    ".pytest_cache",
    "*.pyc",
    ".DS_Store",
    "*.log",
    ".env",               # NEVER ship the secret — also enforced by post-zip scan
    ".env.local",
    "*.egg-info",
    # outputs/eval_run_*.jsonl: raw JSONL crash-resume files; the aggregated
    # phase3_results.json is the artifact we ship.
    "outputs/eval_run_*.jsonl",
    "outputs/streamlit_*.log",
    # Paper LaTeX build artifacts (already gitignored) — keep zip lean.
    "paper/main.aux",
    "paper/main.log",
    "paper/main.out",
    "paper/main.bbl",
    "paper/main.blg",
    "paper/main.toc",
    # Bundled chromadb_bge alt; only if user has it for ablations.
    "chroma_db_bge",
]


# ---------------------------------------------------------------------------
# UBid resolution
# ---------------------------------------------------------------------------
def _resolve_ubid_from_git() -> str:
    """Pull `git config user.email`, take prefix before '@'.

    Filters out GitHub-generated noreply emails (e.g.
    `109354742+DevDesai444@users.noreply.github.com`) which are not real
    UBids — returns empty string in those cases so the caller falls
    through to the `unknown` fallback.
    """
    try:
        result = subprocess.run(
            ["git", "config", "user.email"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    if result.returncode != 0:
        return ""
    email = result.stdout.strip()
    if "@" not in email:
        return ""
    local = email.split("@", 1)[0]
    domain = email.split("@", 1)[1].lower()
    # Reject GitHub noreply pattern: `<id>+<user>@users.noreply.github.com`.
    if "noreply" in domain:
        return ""
    # Reject if local-part starts with a digit-prefixed numeric ID (looks
    # like the GH legacy format even on a custom domain).
    if re.match(r"^\d+\+", local):
        return ""
    return local


def resolve_ubid(cli_arg: str | None) -> Tuple[str, str]:
    """Return (ubid, source) where source is one of: 'cli', 'env', 'git', 'fallback'."""
    if cli_arg and cli_arg.strip():
        return (cli_arg.strip(), "cli")
    env_val = os.environ.get("GSD_UBID", "").strip()
    if env_val:
        return (env_val, "env")
    git_val = _resolve_ubid_from_git()
    if git_val:
        return (git_val, "git")
    return ("unknown", "fallback")


# ---------------------------------------------------------------------------
# Exclude matcher
# ---------------------------------------------------------------------------
def _is_excluded(rel_path_str: str, patterns: List[str]) -> bool:
    """Return True if rel_path_str matches any exclude pattern.

    Strategy:
      - For glob-shaped patterns ('*' or '?'): try fnmatch on the full
        relative path AND on each path component (so `*.pyc` catches
        `pipeline/foo.pyc` and `__pycache__/bar.pyc` both).
      - For literal patterns: match if the pattern is exactly equal to
        any path component, or if the full rel_path matches exactly.
    """
    parts = rel_path_str.split("/")
    for p in patterns:
        if "*" in p or "?" in p:
            # Full-path glob match (catches outputs/eval_run_*.jsonl).
            if fnmatch.fnmatch(rel_path_str, p):
                return True
            # Per-component glob match (catches *.pyc anywhere).
            for part in parts:
                if fnmatch.fnmatch(part, p):
                    return True
        else:
            # Component equality (catches __pycache__, .git, .planning).
            if p in parts:
                return True
            # Exact full-path match (catches .env at repo root).
            if rel_path_str == p:
                return True
    return False


# ---------------------------------------------------------------------------
# Zip writer
# ---------------------------------------------------------------------------
def _add_file(
    zf: zipfile.ZipFile,
    abs_path: Path,
    rel_path: str,
    exclude_patterns: List[str],
    excluded_paths: List[str],
) -> int:
    """Add a single file to zf if not excluded. Return 1 if added, else 0."""
    if _is_excluded(rel_path, exclude_patterns):
        excluded_paths.append(rel_path)
        return 0
    zf.write(abs_path, rel_path)
    return 1


def _add_path(
    zf: zipfile.ZipFile,
    rel_path: str,
    repo_root: Path,
    exclude_patterns: List[str],
    excluded_paths: List[str],
    added_paths: List[str],
) -> int:
    """Add a path (file or dir) to the zip. Returns count of files added."""
    abs_path = repo_root / rel_path
    if not abs_path.exists():
        return 0
    n_added = 0
    if abs_path.is_file():
        added = _add_file(zf, abs_path, rel_path, exclude_patterns, excluded_paths)
        if added:
            added_paths.append(rel_path)
        n_added += added
    elif abs_path.is_dir():
        for f in sorted(abs_path.rglob("*")):
            if not f.is_file():
                continue
            rel = str(f.relative_to(repo_root))
            # Normalise path separators on Windows-ish hosts.
            rel = rel.replace(os.sep, "/")
            added = _add_file(zf, f, rel, exclude_patterns, excluded_paths)
            if added:
                added_paths.append(rel)
            n_added += added
    return n_added


# ---------------------------------------------------------------------------
# Pre-build validation
# ---------------------------------------------------------------------------
def validate_manifest(repo_root: Path, strict: bool) -> Tuple[List[str], List[str]]:
    """Return (required_missing, optional_missing) lists."""
    required_missing: List[str] = []
    for kind, rel in MANIFEST_REQUIRED:
        path = repo_root / rel
        if not path.exists():
            required_missing.append(f"{rel} ({kind})")
            continue
        if kind == "dir" and not path.is_dir():
            required_missing.append(f"{rel} (expected dir, got file)")
        elif kind == "file" and not path.is_file():
            required_missing.append(f"{rel} (expected file, got non-file)")
    optional_missing: List[str] = []
    for kind, rel in MANIFEST_OPTIONAL:
        path = repo_root / rel
        if not path.exists():
            optional_missing.append(f"{rel} ({kind})")
            continue
        if kind == "dir" and not path.is_dir():
            optional_missing.append(f"{rel} (expected dir)")
        elif kind == "file" and not path.is_file():
            optional_missing.append(f"{rel} (expected file)")
    return required_missing, optional_missing


# ---------------------------------------------------------------------------
# Post-zip security + integrity gate
# ---------------------------------------------------------------------------
def post_zip_assertions(zip_path: Path) -> List[str]:
    """Re-open the zip and verify security/integrity invariants.

    Returns a list of error strings; empty list means PASS.
    """
    errors: List[str] = []
    if not zip_path.exists():
        return [f"zip not found at {zip_path}"]
    size_bytes = zip_path.stat().st_size
    if size_bytes < 1024:
        # < 1 KB means the zip is empty or near-empty; fail loudly.
        errors.append(f"zip too small ({size_bytes} bytes < 1 KB) — check manifest")
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
    if not names:
        errors.append("zip contains no entries")
        return errors
    # REQUIRED zip-entry gate: artifacts produced by recursive dir-adds must
    # actually be in the namelist (e.g., paper/main.pdf inside dir paper).
    name_set = set(names)
    for required in REQUIRED_ZIP_ENTRIES:
        if required not in name_set:
            errors.append(f"required artifact missing: {required} (expected file)")
    # Security gate 1: .env MUST NOT be in zip. We allow .env.example.
    for n in names:
        basename = n.rsplit("/", 1)[-1]
        if basename == ".env":
            errors.append(f"SECURITY: .env file leaked into zip at {n}")
    # Security gate 2: __pycache__ must not appear anywhere.
    for n in names:
        if "__pycache__" in n.split("/"):
            errors.append(f"BUILD: __pycache__ entry in zip at {n}")
            break
    # Security gate 3: .planning must not appear anywhere.
    for n in names:
        if ".planning" in n.split("/"):
            errors.append(f"BUILD: .planning entry in zip at {n}")
            break
    # Integrity: required must all be present.
    have = set(names)
    must = {"app.py", "README.md", "requirements.txt", "paper/main.pdf"}
    missing = must - have
    if missing:
        errors.append(f"INTEGRITY: required entries missing from zip: {sorted(missing)}")
    # At least one file under each top-level required dir.
    for top in ("pipeline", "perception", "eval", "data", "scripts"):
        if not any(n.startswith(top + "/") for n in names):
            errors.append(f"INTEGRITY: zero files under {top}/")
    return errors


# ---------------------------------------------------------------------------
# Main entry
# ---------------------------------------------------------------------------
def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the Phase 3 submission zip (Plan 05-05 Task 1)."
    )
    parser.add_argument(
        "--ubid", type=str, default=None,
        help="Explicit UBid (overrides GSD_UBID env + git config user.email)."
    )
    parser.add_argument(
        "--out", type=str, default=None,
        help="Explicit output zip path. Default: outputs/ProjectPhase3_<ubid>.zip"
    )
    parser.add_argument(
        "--strict", action="store_true",
        help="Promote optional-missing warnings to FAILs (May 5 dry-run gate)."
    )
    parser.add_argument(
        "--repo-root", type=str, default=None,
        help="Override repo root (testing only; default = parent of scripts/)."
    )
    args = parser.parse_args(argv)

    repo_root = Path(args.repo_root).resolve() if args.repo_root else REPO_ROOT
    if not repo_root.exists():
        print(f"[FAIL] repo_root does not exist: {repo_root}", file=sys.stderr)
        return 1

    ubid, ubid_source = resolve_ubid(args.ubid)
    if ubid_source == "fallback":
        print(f"[WARN] UBid fell back to '{ubid}' — set --ubid or GSD_UBID for the real submission.")
    else:
        print(f"[OK] UBid = '{ubid}' (source: {ubid_source})")

    out_path = Path(args.out).resolve() if args.out else (
        repo_root / "outputs" / f"ProjectPhase3_{ubid}.zip"
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Pre-build validation.
    required_missing, optional_missing = validate_manifest(repo_root, args.strict)
    if required_missing:
        for m in required_missing:
            print(f"[FAIL] required artifact missing: {m}", file=sys.stderr)
        print(
            f"[FAIL] {len(required_missing)} required artifact(s) missing — "
            f"build aborted.",
            file=sys.stderr,
        )
        return 1
    for m in optional_missing:
        if args.strict:
            print(f"[FAIL] (strict) optional artifact missing: {m}", file=sys.stderr)
        else:
            print(f"[WARN] optional artifact missing: {m}")
    if args.strict and optional_missing:
        print(
            f"[FAIL] (strict) {len(optional_missing)} optional artifact(s) missing — "
            f"build aborted.",
            file=sys.stderr,
        )
        return 1

    # Idempotent overwrite.
    if out_path.exists():
        print(f"[OK] removing existing zip at {out_path}")
        out_path.unlink()

    # Walk the manifest.
    excluded_paths: List[str] = []
    added_paths: List[str] = []
    n_files = 0
    seen: set = set()
    print(f"[OK] writing zip to {out_path}")
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for kind, rel in MANIFEST_REQUIRED + MANIFEST_OPTIONAL:
            if rel in seen:
                continue
            seen.add(rel)
            n_added = _add_path(
                zf, rel, repo_root, EXCLUDE_PATTERNS, excluded_paths, added_paths,
            )
            n_files += n_added
            if n_added > 0:
                print(f"[OK] added {n_added:>5} entries from {rel}")

    # Post-zip assertions.
    errors = post_zip_assertions(out_path)
    if errors:
        for e in errors:
            print(f"[FAIL] {e}", file=sys.stderr)
        # Delete the zip on integrity failure so callers see no half-built
        # artifact and can rebuild cleanly. Tests assert the zip is absent
        # on REQUIRED-missing failure.
        try:
            out_path.unlink()
        except OSError:
            pass
        return 1

    size_mb = out_path.stat().st_size / (1024 * 1024)
    n_optional_present = len(MANIFEST_OPTIONAL) - len(optional_missing)
    print("")
    print(f"[OK] {out_path} — {size_mb:.2f} MB, {n_files} files")
    print(f"[OK] Required artifacts: {len(MANIFEST_REQUIRED)}/{len(MANIFEST_REQUIRED)}")
    print(f"[OK] Optional artifacts: {n_optional_present}/{len(MANIFEST_OPTIONAL)}")
    print(f"[OK] Excluded: {len(excluded_paths)} entries scrubbed (.env, __pycache__, etc.)")
    print(f"[OK] Submission zip ready: {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
