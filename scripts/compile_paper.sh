#!/usr/bin/env bash
# Compile paper/main.tex -> paper/main.pdf via the canonical 4-pass chain
# (pdflatex × bibtex × pdflatex × pdflatex).
#
# Run from repo root:
#     bash scripts/compile_paper.sh
#
# Engine: pdflatex (NOT XeLaTeX --- portability for the demo laptop).
# Style: ACL Anthology (acl.sty + acl_natbib.bst, vendored at paper/).
#
# The script uses `set -euo pipefail` so any LaTeX error short-circuits.
# bibtex is allowed to return non-zero on the first run (placeholder
# sections may have zero \cite{} commands until plan 05-03 lands prose).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PAPER_DIR="$REPO_ROOT/paper"

if ! command -v pdflatex >/dev/null 2>&1; then
  echo "[FAIL] pdflatex not found on PATH." >&2
  echo "       Install MacTeX (https://www.tug.org/mactex/) or TeX Live." >&2
  echo "       On macOS: brew install --cask mactex-no-gui   (~4 GB)" >&2
  exit 2
fi

cd "$PAPER_DIR"

echo "[1/4] pdflatex (pass 1) ..."
pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null

echo "[2/4] bibtex ..."
bibtex main >/dev/null || {
  echo "[WARN] bibtex returned non-zero (expected on first run with no \\cite --- continuing)"
}

echo "[3/4] pdflatex (pass 2) ..."
pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null

echo "[4/4] pdflatex (pass 3) ..."
pdflatex -interaction=nonstopmode -halt-on-error main.tex >/dev/null

if [ -f main.pdf ]; then
  pages=""
  if command -v pdfinfo >/dev/null 2>&1; then
    pages=$(pdfinfo main.pdf 2>/dev/null | grep -E "^Pages:" | awk '{print $2}')
  fi
  if [ -n "$pages" ]; then
    echo "[OK] paper/main.pdf produced ($pages pages)."
    if [ "$pages" -gt 5 ]; then
      echo "[WARN] paper exceeds 5-page ACL limit. Trim before submission."
    fi
  else
    echo "[OK] paper/main.pdf produced (page count unknown --- pdfinfo missing)."
  fi
else
  echo "[FAIL] paper/main.pdf not produced. Inspect paper/main.log for errors." >&2
  exit 1
fi
