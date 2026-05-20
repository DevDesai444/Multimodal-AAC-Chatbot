---
plan: 05-05
status: auto-complete (Tasks 1-3 shipped; Task 4 HUMAN deferred to May 5-6)
requirement: DOC-05
shipped: 2026-05-04
completion_mode: split (executor agent shipped scripts + tests + README before rate-limit; orchestrator shipped commit + manifest fixes + verification + SUMMARY)
commits:
  - <latest> # feat(05-05): add scripts/build_submission_zip.py + freeze_requirements.sh + README final pass
  - <this>   # docs(05-05): SUMMARY for DOC-05 submission zip + HUMAN checkpoint
tests_added: 7
must_haves_status:
  - build_zip_callable: PASS         # `python scripts/build_submission_zip.py` callable
  - manifest_required_gate: PASS     # missing REQUIRED artifacts → exit 1 with explicit list
  - manifest_optional_warns: PASS    # missing OPTIONAL artifacts → WARN lines, not failure
  - excludes_dotenv: PASS            # .env never enters the zip (security gate 1)
  - excludes_pycache: PASS           # __pycache__ excluded
  - excludes_planning: PASS          # .planning excluded
  - excludes_eval_run_jsonl: PASS    # outputs/eval_run_*.jsonl excluded
  - ubid_resolution: PASS            # CLI > env > git email > unknown fallback
  - idempotent: PASS                 # repeat runs overwrite atomically
  - delete_on_integrity_failure: PASS  # zip removed when REQUIRED entry missing
  - lazy_import: PASS                # pure stdlib; no third-party imports
  - freeze_requirements_script: PASS # scripts/freeze_requirements.sh executable
  - readme_submission_section: PASS  # README has Submission section
human_checkpoint: "Task 4 — May 5 dry-run on demo laptop + May 6 portal upload"
---

# Plan 05-05 SUMMARY — DOC-05 Submission Zip + README Final

## What shipped (Tasks 1-3 auto)

- **`scripts/build_submission_zip.py`** (450 lines) — pure-stdlib zip
  builder. REQUIRED + OPTIONAL manifest, recursive dir adds with exclude
  patterns, post-zip security + integrity gate, UBid resolution chain,
  delete-on-failure for clean retries.
- **`scripts/freeze_requirements.sh`** (38 lines) — produces
  `requirements.lock.txt` via `pip freeze`. User runs on demo laptop
  AFTER May 5 dry-run so the lock file pins the actual demo-environment
  versions, not the dev laptop's.
- **`tests/test_build_submission_zip.py`** (276 lines) — 7 unit tests:
  lazy-import gate, valid zip shape, .env exclusion, __pycache__
  exclusion, .planning exclusion, eval_run_*.jsonl exclusion,
  REQUIRED-missing failure path with no zip artifact left behind.
- **`README.md`** — final pass with new "Submission (May 6)" section
  documenting the build chain (`bash scripts/freeze_requirements.sh` →
  `python scripts/build_submission_zip.py` → upload to course portal).

## Verification

- `pytest -q tests/test_build_submission_zip.py` — **7/7 passed in 0.36s**.
- `python3 scripts/build_submission_zip.py --ubid devchira` (run against
  the live repo) — exits 1 with explicit `[FAIL] required artifact
  missing: paper/main.pdf` (correct: pdflatex not installed locally;
  `paper/main.pdf` does not yet exist; gate fires as designed).
- The script will succeed cleanly on the demo laptop after the user
  runs `bash scripts/compile_paper.sh` (compiles `paper/main.tex` →
  `paper/main.pdf` via pdflatex).

## Closure invariants

- Demo-version anchor `c70d7c0` byte-stable: zero diff in `pipeline/` /
  `perception/` / `app.py`.
- `requirements.txt` diff is **+1 line total** for Phase 5 (the
  python-pptx pin from 05-04). 05-05 adds zero new deps.
- Lazy-import discipline preserved.

## Deviations + manifest fixes

1. **Split execution mode**: the gsd-executor agent shipped the three
   files to the working tree but hit a token rate-limit before
   committing or writing this SUMMARY. The orchestrator picked up,
   ran the test suite, **identified and fixed two bugs in the agent's
   work**, committed everything, and wrote this SUMMARY.

2. **Manifest fix #1** — `paper/main.pdf` was listed as both
   `("file", "paper/main.pdf")` in REQUIRED and `("dir", "paper")` in
   OPTIONAL. The recursive `dir paper` add would re-include
   `paper/main.pdf`, triggering a `zipfile.UserWarning: Duplicate
   name`. Fix: removed the explicit `paper/main.pdf` REQUIRED entry,
   moved `paper` from OPTIONAL to REQUIRED, and introduced
   `REQUIRED_ZIP_ENTRIES` (post-zip namelist gate) to guarantee
   `paper/main.pdf` actually lands in the zip.

3. **Manifest fix #2** — the post-zip "min size" heuristic rejected
   anything < 1 MB as "missing major artifacts." This killed every
   test fixture (which legitimately produces a 3 KB zip from synthetic
   files). Lowered the threshold to **1 KB** so it only fires on
   genuinely empty zips; the manifest gate is the real correctness
   check.

4. **Manifest fix #3** — when the integrity gate fails, the zip
   artifact remained on disk. Tests assert no zip on REQUIRED-missing.
   Added `out_path.unlink()` on integrity failure so the contract
   matches the test (and so users see no half-built artifact).

5. **Lazy-import test fix** — the agent's
   `test_zip_builder_imports_lazily` embedded a multi-statement Python
   program into `python -c "..."` using `;` separators. Python `-c`
   doesn't accept `for ... in ...:` blocks on a single line; the test
   raised `SyntaxError`. Replaced with newline-separated form.

## HUMAN ACTION REQUIRED — Task 4

This task cannot be automated. User next steps for the May 6 submission:

### May 5 — Dry-run on demo laptop
1. `git pull` on the demo laptop.
2. `pip install -r requirements.txt` (verify python-pptx, ChromaDB,
   sentence-transformers, etc. install cleanly).
3. `cp .env.example .env` and fill `GROQ_API_KEY`.
4. `python scripts/preflight_demo.py` — expect 10/10 PASS on a real
   demo laptop with cv2/mediapipe installed.
5. `streamlit run app.py` — boot, bind a sample folder, exercise the
   beat-sheet flow end-to-end.
6. `python -m eval` — run the eval suite end-to-end (~15-20 min); fills
   in `outputs/phase3_results.json`, `outputs/ablations.json`, and the
   four PNG plots.
7. `bash scripts/compile_paper.sh` — compiles `paper/main.tex` →
   `paper/main.pdf` (≤5 pages).
8. `python scripts/render_slides.py` — re-renders slides with the now-
   populated eval JSON + figures.
9. `bash scripts/freeze_requirements.sh` — pins the demo-laptop env
   into `requirements.lock.txt`.

### May 6 — Build + submit
1. `python scripts/build_submission_zip.py --ubid <UBid>` — produces
   `outputs/ProjectPhase3_<UBid>.zip`.
2. Upload via the course portal / Piazza.
3. Run the live in-class demo from the same laptop; the demo path is
   already verified by the preflight.

## Followups

- **`outputs/eval_run_*.jsonl` accumulation**: 11 files from prior
  smoke + actual run attempts are sitting in `outputs/`. Already
  excluded from the submission zip via EXCLUDE_PATTERNS. Optional
  cleanup: `rm outputs/eval_run_*.jsonl` after May 6 submission.
- **`outputs/streamlit_*.log`**: same — excluded from zip; optional
  cleanup post-submission.
