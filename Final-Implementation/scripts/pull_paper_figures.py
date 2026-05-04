#!/usr/bin/env python3
"""Idempotent figure copier: outputs/*.png + ../architecture_diagram.png -> paper/figures/.

Why this exists
---------------
Phase 4 (`python -m eval`) regenerates four PNG plots into ``outputs/``.
Phase 5's ACL paper (`paper/main.tex`) renders them via
``\\includegraphics{...}`` inside `paper/figures/`. Rather than have
LaTeX walk a relative path back into ``outputs/``, this script copies
the latest plots into ``paper/figures/`` so the paper directory is
self-contained (and the submission zip ships them in the right place).

It is intentionally tolerant of missing source files --- WARN, not FAIL ---
because Plan 05-02 ships scaffolding before the user has run
`python -m eval` end-to-end. Running this script when ``outputs/*.png``
is empty still exits 0 with informative warnings.

CLI
---
    python scripts/pull_paper_figures.py            # copy in place
    python scripts/pull_paper_figures.py --clean    # wipe paper/figures/*.png first

Idempotency
-----------
Re-running with no `--clean` flag is safe --- ``shutil.copy2`` overwrites
existing destinations and preserves mtime / permissions. Re-running with
``--clean`` removes stale renames before copying.

Stdlib only --- no third-party deps.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

# (source_path_relative_to_repo_root, dest_filename_in_paper_figures)
FIGURE_MAP: list[tuple[str, str]] = [
    ("outputs/baseline_vs_phase3.png", "baseline_vs_phase3.png"),
    ("outputs/latency_cdf.png", "latency_cdf.png"),
    ("outputs/ablation_p3.png", "ablation_p3.png"),
    ("outputs/intent_per_class.png", "intent_per_class.png"),
    # Architecture diagram lives one level above the repo root, per the
    # parent UB folder layout (CLAUDE.md / 05-CONTEXT.md).
    ("../architecture_diagram.png", "architecture_diagram.png"),
]


def _repo_root() -> Path:
    # scripts/pull_paper_figures.py -> scripts/.. -> repo root.
    return Path(__file__).resolve().parent.parent


def _wipe_pngs(figures_dir: Path) -> int:
    """Remove all *.png in figures_dir. Returns count removed."""
    if not figures_dir.is_dir():
        return 0
    n = 0
    for p in figures_dir.glob("*.png"):
        try:
            p.unlink()
            n += 1
        except OSError as exc:  # pragma: no cover --- defensive
            print(f"[WARN] could not remove {p}: {exc}")
    return n


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Copy outputs/*.png + ../architecture_diagram.png into paper/figures/.",
    )
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Wipe paper/figures/*.png before copying (removes stale renames).",
    )
    args = parser.parse_args(argv)

    repo_root = _repo_root()
    figures_dir = repo_root / "paper" / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    if args.clean:
        n_wiped = _wipe_pngs(figures_dir)
        print(f"[CLEAN] removed {n_wiped} stale .png file(s) from paper/figures/")

    n_copied = 0
    n_warn = 0
    n_total = len(FIGURE_MAP)

    for src_rel, dst_name in FIGURE_MAP:
        # `src_rel` may be either inside the repo (e.g. "outputs/...") or
        # one level up ("../architecture_diagram.png"). Resolve relative
        # to repo_root either way.
        src_abs = (repo_root / src_rel).resolve()
        dst_abs = (figures_dir / dst_name).resolve()

        if not src_abs.exists():
            print(f"[WARN] missing source: {src_rel}")
            n_warn += 1
            continue

        try:
            shutil.copy2(src_abs, dst_abs)
        except OSError as exc:
            print(f"[WARN] copy failed for {src_rel}: {exc}")
            n_warn += 1
            continue

        size = dst_abs.stat().st_size
        print(f"[COPIED] {src_rel} -> paper/figures/{dst_name} ({size} bytes)")
        n_copied += 1

    print(f"{n_copied}/{n_total} figures copied ({n_warn} warning(s)).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
