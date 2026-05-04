# Phase 5: Paper + Demo Video + Slides + Submission - Context

**Gathered:** 2026-05-03
**Status:** Ready for planning
**Mode:** Compressed smart-discuss (autonomous; YOLO; ROADMAP highly prescriptive)

<domain>
## Phase Boundary

Ship every artifact the course requires for ACL-Project-4 submission and
the May 6 in-class demo:

1. **`outputs/demo_video.mp4`** — 3–5 min screencast. Due **2026-05-03 23:59 ET**.
2. **`paper/` ACL paper** — ≤ 5 pages, ACL Anthology template. Due **2026-05-06**.
3. **`outputs/slides.pptx`** — ~10 slides for the in-class demo. Due **2026-05-06**.
4. **`outputs/ProjectPhase3_<UBid>.zip`** — submission bundle. Due **2026-05-06**.
5. **Live in-class demo on the presenter's laptop** on **2026-05-06**.

**Hard split between human-only and Claude-only work** (this is the most
important Phase 5 decision):

| Work | Owner |
|---|---|
| Recording the demo video screencast (webcam, mic, screen capture) | **HUMAN** (Dev) |
| Re-recording / retakes for video | **HUMAN** |
| Submitting via course portal / Piazza | **HUMAN** |
| Running the live in-class demo on May 6 | **HUMAN** |
| Paper outline + LaTeX scaffolding | Claude |
| Paper section drafts (intro, related work, system arch, experiments, ablations, error analysis, limitations, conclusion) | Claude |
| Bibliography + citation cleanup | Claude |
| Paper figure pull-through (architecture diagram, 4 plots from Phase 4) | Claude |
| Slide deck markdown / PPTX scaffolding | Claude |
| README quickstart + troubleshooting | Claude |
| Submission zip build script | Claude |
| Video recording script / beat sheet | Claude (then human executes) |
| Pre-flight checklist for video recording | Claude (then human executes) |

The autonomous pipeline cannot record the video. It CAN prepare a beat
sheet, smoke-test the demo path, freeze requirements, and remind the user
to record before midnight.

</domain>

<decisions>
## Implementation Decisions

### Order of Operations (deadline-protective)
1. **TONIGHT FIRST**: Pre-flight smoke + record-ready demo path + video
   beat sheet + dry-run protocol → user records video → user submits
   video file before 23:59 ET.
2. **May 4 morning**: Paper outline + LaTeX scaffolding + figure
   pull-through.
3. **May 4 afternoon → May 5**: Paper section drafts. Bibliography.
4. **May 5 evening**: Slide deck. Submission zip build.
5. **May 6 morning**: Final paper polish + dry-run on demo laptop.
6. **May 6 in-class**: Live demo (HUMAN owns).

### Paper (ROADMAP §Phase 5 build order #1, #3, #4)
- **Template**: ACL Anthology (acl_natbib.bst + acl.sty).
- **Path**: `paper/main.tex`, `paper/refs.bib`, compiled to `paper/main.pdf`.
- **Sections** (ACL canonical order, ≤ 5 pages):
  1. Introduction (1 col)
  2. Related Work (½ col)
  3. Data + System Architecture (1 col, includes diagram)
  4. Experiments + Results (1 col, includes baseline_vs_phase3.png + ablation_p3.png)
  5. Error Analysis (½ col, includes intent_per_class.png + latency_cdf.png)
  6. Limitations (¼ col)
  7. Conclusion (¼ col)
  8. References (back of paper, no page count)
- **Figures**: pull from `outputs/*.png` produced by Phase 4. Architecture
  diagram pulled from `architecture_diagram.png` (carried from proposal)
  with Phase 3 BONUS additions overlaid.
- **Tables**: baseline-vs-phase3 (5 metrics), ablations (4 rows).
- **Tone**: technical, precise, no marketing prose. Reuse Milestone 2 prose
  for unchanged sections (data, baseline metrics).

### Demo Video (ROADMAP §Phase 5 build order #2)
- **Length**: 3–5 minutes (course spec). Aim for ~4 min.
- **Path**: `outputs/demo_video.mp4`.
- **Capture**: macOS QuickTime Screen Recording or OBS — user's choice.
  Must include webcam tile via picture-in-picture for the BON-03 gaze and
  cue feedback demonstrations.
- **Beat sheet** (drafted by Claude, executed by human):
  - 0:00–0:15 — Title card, problem statement (AAC chatbot, training-free).
  - 0:15–0:45 — Folder picker → bind a sample folder → ingest progress.
  - 0:45–1:15 — Live cue detection: thumbs-up + head-shake + "thumbs_down"
    badges flipping in real time.
  - 1:15–2:00 — Partner query → 3 candidates → click candidate → priors
    bar updates → inspector shows top-3 evidence with bucket labels.
  - 2:00–2:30 — BON-01 fallback trigger (artificial 7s delay → yellow
    "fallback" badge → tier-2 model path).
  - 2:30–3:00 — BON-03 gaze hit on Family region → next query retrieves
    family-bucket evidence even with no keyword hint.
  - 3:00–3:30 — BON-04 conflict resolution: head-shake + "I said yes" →
    "Did you mean…?" candidate prepended with opposite-leaning intent.
  - 3:30–4:00 — Quick metrics overview (intent acc / P@3 / faithfulness /
    P95 latency from `outputs/phase3_results.json`); end card.
- **Pre-flight checklist** (drafted by Claude):
  - `.env` populated with GROQ_API_KEY.
  - ChromaDB pre-warmed for sample folder.
  - Webcam permission granted to terminal.
  - macOS Continuity Camera toggled OFF (CLAUDE.md hard rule, see Plan
    02-08 / camera_enum.py).
  - `streamlit run app.py` boots in <10s.
  - Smoke: `pytest -q` green on a fresh shell.
  - Audio mic ON for narration; system audio MUTED to avoid feedback.

### Slides (ROADMAP §Phase 5 build order #4)
- **Path**: `outputs/slides.pptx`.
- **Library**: `python-pptx` (already pinned in requirements.txt or to be
  added with strict pin; preferred over LibreOffice automation).
- **Slide count**: ~10 slides covering problem, architecture, key results,
  demo, lessons.
  1. Title (Project 4 / Multimodal AAC Chatbot / Dev Desai / CSE 635)
  2. Problem (AAC, training-free, 6s budget)
  3. System architecture (diagram from paper)
  4. 3-class intent → 5-bucket retrieval pipeline
  5. Multimodal cue layer (BON-03 gaze + BON-04 conflict)
  6. BONUS features summary (BON-01..04 one-liners + value)
  7. Baseline vs Phase 3 results (table + plot)
  8. Ablations (table + plot)
  9. Limitations + Future Work
  10. Live demo placeholder slide
- **Tone**: 1 headline + 3 bullets max per slide; no walls of text.

### Submission Zip (ROADMAP §Phase 5 build order #5)
- **Path**: `outputs/ProjectPhase3_<UBid>.zip` — UBid resolved from
  `git config user.email` first segment fallback to env var or prompt.
- **Contents**:
  - `app.py`
  - `pipeline/` (full directory)
  - `perception/` (full directory)
  - `eval/` (full directory)
  - `data/` (3 persona fixture folders)
  - `requirements.txt`
  - `requirements.lock.txt` (NEW — `pip freeze > requirements.lock.txt`
    on the demo laptop on 2026-05-05)
  - `README.md`
  - `paper.pdf` (compiled from paper/main.tex)
  - `slides.pptx`
  - `chroma_db/` (pre-ingested for sample folder + 3 fixtures)
- **Build script**: `scripts/build_submission_zip.py` — deterministic,
  idempotent, validates each artifact present before zipping.
- **Excludes**: `__pycache__/`, `.git/`, `.planning/`, `outputs/eval_run_*.jsonl`,
  `*.pyc`, `.DS_Store`.

### Cross-Cutting
- **Demo-version anchor c70d7c0 stays stable** — additive code only. All
  Phase 5 work is in `paper/`, `outputs/`, `scripts/`, `README.md`,
  `.env.example`. Pipeline / perception / app.py UNTOUCHED.
- **Lazy-import discipline preserved** — no Phase 5 module pulls heavy
  deps at import time.
- **Zero new pip dependencies** without explicit justification. python-pptx
  is the only candidate; if its install footprint is heavy, fall back to
  manual `.pptx` template + Python-string-substitution script.
- **No fine-tuning** (CLAUDE.md hard rule preserved).
- **Reproducibility**: `requirements.lock.txt` pins exact versions; README
  quickstart works on a fresh shell.

### Claude's Discretion
Exact paper section paragraph counts, prose style, slide animation
choices, color palettes for figures (within ACL/matplotlib defaults),
LaTeX vs PDFLaTeX vs XeLaTeX engine choice (default to PDFLaTeX),
README troubleshooting depth — Claude's call.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `outputs/*.png` — 4 plots produced by Phase 4 (baseline_vs_phase3,
  latency_cdf, ablation_p3, intent_per_class). Pulled into paper + slides.
- `outputs/phase3_results.json` — every metric the paper cites.
- `outputs/ablations.json` — 4 ablation rows for paper Table 2.
- `architecture_diagram.png` — root-level diagram from proposal; needs
  Phase 3 BONUS overlay (BON-01 fallback path, BON-03 gaze emitter,
  BON-04 conflict resolver).
- `Multimodal_AAC_Project_Proposal.md` (root) — proposal prose can seed
  paper introduction; revise for completed-work tense.
- `Milestone2/milestone2_devchira_v1.pdf` — baseline paper; reuse data
  description and Milestone 2 metrics in paper §Data.
- `README.md` (root) — quickstart already exists from Phase 1; needs
  refresh for folder-picker product surface and BONUS features.

### Established Patterns
- **Lazy-import discipline** — paper / scripts modules don't pull heavy
  deps unnecessarily.
- **Hex-pin discipline** — any new constants registered with grep
  regression test.

### Integration Points
- `paper/main.tex` — top-level paper file. Compiled via pdflatex.
- `paper/refs.bib` — BibTeX references.
- `scripts/build_submission_zip.py` — submission bundle assembler.
- `scripts/render_slides.py` — pptx generator (or manual template path).
- `outputs/demo_video.mp4` — produced by HUMAN; pipeline ensures the
  demo path is record-ready.
- `README.md` — refreshed quickstart.

</code_context>

<specifics>
## Specific Ideas

- **Video recording is the deadline-critical artifact for tonight.** The
  rest of Phase 5 spans May 4-6. Plan task ordering must front-load:
  pre-flight smoke + beat sheet + dry-run BEFORE paper/slide work.
- The user records the video themselves; Claude provides scaffolding
  (beat sheet, pre-flight checklist, smoke test).
- ACL paper template files (`acl.sty`, `acl_natbib.bst`) need to be in
  `paper/` directory before LaTeX compilation. Pull from ACL Anthology
  GitHub if not already present.
- Architecture diagram needs Phase 3 BONUS additions; either edit the
  existing PNG (limited) or regenerate via diagrams-as-code (mermaid /
  graphviz). Prefer mermaid for reproducibility — render to PNG via the
  mermaid CLI.
- The README quickstart MUST work on a fresh shell on the demo laptop
  for the May 5 dry-run. Validates: `pip install -r requirements.txt`,
  `cp .env.example .env`, edit GROQ_API_KEY, `streamlit run app.py`.
- Submission zip excludes `.planning/`, but the paper / slides / video
  must be self-contained for the grader.
- The May 6 in-class demo is owned by HUMAN; Phase 5 plans only need to
  ensure the demo can boot from the submission zip's contents on a fresh
  laptop.

</specifics>

<deferred>
## Deferred Ideas

- **Diagram-as-code mermaid render** — deferred unless the existing
  architecture_diagram.png is unusable. Default to overlaying / annotating
  the existing PNG.
- **Slide animations and transitions** — deferred. Static slides only.
- **Live demo backup recording** — deferred. The video itself serves as
  the backup.
- **Statistical significance tests in paper** — deferred (also deferred
  in Phase 4 CONTEXT.md). Paper claims deltas, not p-values.
- **Camera-ready paper revisions for ACL submission** — out of scope;
  this is a course project, not an ACL submission.
- **Translations / multi-language UI** — out of scope.

</deferred>
