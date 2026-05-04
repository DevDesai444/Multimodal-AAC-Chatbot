#!/usr/bin/env bash
# Build outputs/slides.pptx via scripts/render_slides.py.
#
# Run from repo root:
#     bash scripts/build_slides.sh
#     bash scripts/build_slides.sh --out /tmp/custom.pptx
#
# Plan 05-04 (DOC-04). Lazy-import discipline: render_slides.py imports
# python-pptx INSIDE main(); this wrapper just shells into it.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

exec python3 scripts/render_slides.py "$@"
