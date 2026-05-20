#!/usr/bin/env bash
# Freeze the current Python environment into requirements.lock.txt for
# reproducibility (Plan 05-05 Task 1; closes the lock half of DOC-05).
#
# Run this on the DEMO LAPTOP after the May 5 dry-run to capture exact
# pinned versions. The output `requirements.lock.txt` is then bundled
# into the submission zip by `scripts/build_submission_zip.py`.
#
# Usage:
#     bash scripts/freeze_requirements.sh
#
# This script does NOT install or upgrade anything; it only inspects the
# active Python environment (whatever `python` resolves to) and writes
# the freeze output. Re-running overwrites `requirements.lock.txt`.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

OUT_FILE="requirements.lock.txt"

echo "[1/3] Resolving python interpreter..."
python --version
which python || true

echo "[2/3] Freezing pip environment to $OUT_FILE..."
python -m pip freeze --exclude-editable > "$OUT_FILE"
N=$(wc -l < "$OUT_FILE" | tr -d ' ')
echo "[OK] Wrote $OUT_FILE with $N pinned packages."

echo "[3/3] Sanity check: ensure no editable installs leaked..."
if grep -qE "^-e " "$OUT_FILE"; then
  echo "WARN: editable install entries found in $OUT_FILE — review before submission." >&2
else
  echo "[OK] No editable install entries."
fi

echo "[done] $OUT_FILE ready for inclusion in the submission zip."
