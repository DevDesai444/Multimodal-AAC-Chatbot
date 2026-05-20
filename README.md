# Multimodal AAC Chatbot — Final Implementation (Phase 3)

> CSE 635 (Spring 2026) Project 4 — training-free, agentic Augmentative and
> Alternative Communication chatbot with live multimodal cue layer.
>
> Owner: Dev Desai (`devchira@buffalo.edu`). Course instructor: Rohini K. Srihari.

## What this is

A **training-free agentic AAC chatbot** that preserves an AAC user's
communicative identity through real-time retrieval from a personalised
memory store, and synchronises generated output with non-verbal cues
(facial gestures, head movements, hand signs, gaze) captured live via
webcam. The Streamlit web app boots, asks the user to point it at a
folder named after the AAC user, indexes everything in that folder
(profile JSON, memory documents, PDFs, plain text) into a per-folder
ChromaDB collection, and uses it as retrieval evidence alongside the
multimodal cue layer.

**The core value**: the user's body actively participates in shaping
their generated voice, with no model fine-tuning and no leakage of
public knowledge into personal claims. End-to-end response latency
under 6 seconds. Identity comes from runtime evidence injection, not
from training.

## Quickstart

Tested on macOS 15 (Sequoia) with Python 3.11. Linux should work; Windows
is unverified.

```bash
pip install -r requirements.txt
cp .env.example .env             # then edit .env and paste your Groq API key
streamlit run app.py
```

Open <http://localhost:8501>. The first screen is a **folder picker** —
point it at a directory containing `profile.json`, `memories.json`, and
(optionally) any `.pdf` / `.docx` / `.txt` / `.md` files about the AAC
user. The app indexes them into a per-folder ChromaDB collection and
you're live.

Get a Groq API key from <https://console.groq.com/keys>. The free tier
is fine for the demo workload.

## Sample folders for first-time exploration

Three reference folders are bundled in the repo as **eval fixtures** so
the ACL paper's delta-vs-baseline numbers stay reproducible. They are
NOT the product surface — anyone can drop their own folder in and the
app will index it the same way.

| Folder            | Display name  | Condition                      | Style                                  |
|-------------------|---------------|--------------------------------|----------------------------------------|
| `data/aac_user_01`| Alex Carter   | ALS (diagnosed 2021), 34       | Short, sarcastic, dark humour          |
| `data/aac_user_02`| Maria Santos  | Cerebral Palsy (since birth), 28 | Warm, expressive                     |
| `data/aac_user_03`| Jamie Park    | Autism Spectrum Disorder, 19   | Minimally verbal, precise, literal     |

Each fixture has a `profile.json` (with per-user `cue_calibration`), 25
memory documents pre-classified into 5 buckets (family, medical,
daily_routine, preferences, social), and 20 labelled evaluation queries.
Pointing the folder picker at `data/aac_user_01` is the fastest path to
a working demo session.

## Demo recipe

Run these in order before the May 5 dry-run or before recording the
demo video:

- `python scripts/preflight_demo.py` — 10-check demo readiness gate
  (env vars, ChromaDB warm, Streamlit boot, webcam not Continuity
  Camera, fixtures intact, pytest green, lazy-import discipline,
  demo-version anchor reachable from HEAD).
- `outputs/video_beat_sheet.md` — 8-segment ~4-minute recording script.
  Open on a second monitor before pressing Record.
- `outputs/video_preflight_checklist.md` — 10-item tickbox list to run
  through before pressing Record.
- `python -m eval` — full evaluation sweep (60 queries × 3 fixture
  folders, ~15-20 min on a Groq-healthy machine). Produces
  `outputs/phase3_results.json`, `outputs/ablations.json`, and the 4
  paper plots.
- `python scripts/render_slides.py` — generate `outputs/slides.pptx` (10
  slides for the May 6 in-class demo).
- `bash scripts/freeze_requirements.sh` — pin the demo-laptop environment
  into `requirements.lock.txt` (run this AFTER the May 5 dry-run on the
  demo laptop).
- `python scripts/build_submission_zip.py` — produce
  `outputs/ProjectPhase3_<UBid>.zip` (validates required artifacts before
  zipping; excludes `.env` / `__pycache__` / `.planning/`).

## Key file map

| Path                  | What's there                                                                |
|-----------------------|-----------------------------------------------------------------------------|
| `app.py`              | Streamlit web app entry point. Folder picker, hero header, partner input, 3-candidate row, inspector, bucket-prior bar, camera selectbox. |
| `pipeline/`           | Agentic core: intent router, retrieval, reranker, prompt composer, generation, NLI faithfulness, conflict resolver, ingest orchestrator. |
| `perception/`         | MediaPipe live cue stream + gesture/affect/debounce/simulated-cue/camera_enum. |
| `eval/`               | Evaluation harness: `run_eval.py`, `metrics.py`, `ablations.py`, `plots.py`, `__main__.py`. |
| `data/`               | Three sample folders (aac_user_01..03) carried from Milestone 2 baseline.   |
| `chroma_db/`          | Per-folder ChromaDB collections, persisted on disk.                          |
| `scripts/`            | `preflight_demo.py` (10-check gate). Future: submission-zip builder.        |
| `outputs/`            | Eval results, plots, demo video, slides, beat sheet, checklist.             |
| `paper/`              | ACL Anthology paper (≤ 5 pages). Compiled to `paper/main.pdf`.              |
| `tests/`              | Offline pytest suite (300 passed / 0 failed / 2 deselect for known network flakes). |
| `requirements.txt`    | Top-level pinned deps (chromadb, sentence-transformers, groq, streamlit, mediapipe, opencv-python, pypdf, python-docx). |
| `.env.example`        | Template for `.env`. Only one secret: `GROQ_API_KEY`.                       |

## Bonus features

The four selected BONUS features from the course brief are all shipped:

- **BON-01** — Latency-optimised tier-2 fallback. If Groq generation
  exceeds 5 s, the system routes to a faster model so end-to-end stays
  under the 6 s ceiling. Yellow "fallback" badge surfaces the path.
- **BON-02** — Candidate-selection feedback loop. When the user picks a
  candidate, bucket priors update toward the chosen bucket and the
  chosen response is pushed back into the session lookup.
- **BON-03** — Gaze-based retrieval activation. MediaPipe iris tracking
  detects sustained gaze (> 1.5 s) on a UI bucket region and treats it
  as a hard prior boost (π ← 2.0).
- **BON-04** — Conflict resolution between vocalisation and air-signing.
  When the cue stream and partner-utterance disagree (head-shake +
  "yes"), a "Did you mean…?" candidate is prepended.

## Troubleshooting

### Webcam picks the wrong camera on macOS

`cv2.VideoCapture(0)` silently picks the iPhone Continuity Camera over
the built-in FaceTime camera when an iPhone is paired and unlocked. Two
mitigations ship:

1. **Toggle Continuity Camera OFF** — System Settings → AirDrop & Handoff →
   Continuity Camera. This is the most reliable fix for the live demo.
2. **Camera selectbox in the app sidebar** (Plan 02-09 + `perception/camera_enum.py`).
   Cameras are sorted with the FaceTime / Built-in / Internal device first.
   `system_profiler SPCameraDataType` is parsed on macOS to recover the
   friendly name; on Linux, `/sys/class/video4linux/videoN/name` is read.

### `streamlit run app.py` boots but crashes on first cue event

Almost always a `protobuf` / `cv2` / `mediapipe` version mismatch.
SIMULATED-cue mode is the safe runtime fallback: the `_pending_cue_mode`
FOLD pattern in `app.py` automatically downgrades the cue mode toggle
and surfaces a warning banner explaining the failure. The protobuf fix
that worked on the demo laptop:

```bash
pip install 'protobuf>=4.25.3,<5'
```

Then restart the Streamlit process.

### `GROQ_API_KEY` missing / 401 from Groq

Create `.env` from the template, paste a real key from
<https://console.groq.com/keys>, and restart Streamlit so `python-dotenv`
re-reads the file. The pre-flight script's `env_var` and `dotenv_file`
checks both probe this.

### ChromaDB collection rebuild

The folder picker has a "Rebuild index" affordance for forcing a fresh
ingest. Nuclear option:

```bash
rm -rf ./chroma_db/<folder_slug>/
streamlit run app.py
# re-bind the folder; ingest reruns from scratch
```

### Streamlit port in use

The app defaults to 8501. Pass `--server.port 8502` (or any free port)
to `streamlit run app.py` if 8501 is already taken.

## Reproducibility

The numbers in the paper are reproduced by `python -m eval`. The eval
harness lives in `eval/`; results land in `outputs/phase3_results.json`
and `outputs/ablations.json`, and the 4 plots in
`outputs/baseline_vs_phase3.png`, `outputs/latency_cdf.png`,
`outputs/ablation_p3.png`, `outputs/intent_per_class.png`. The eval
loops over the three fixture folders by path, so swapping fixtures or
adding a fourth folder is a one-line change in `eval/__main__.py`.

JSONL crash-resume logs land in `outputs/eval_run_<timestamp>.jsonl` —
these are gitignored runtime artefacts.

## What's out of scope

- ❌ **`Multimodal AAC Implementation/` folder** (sibling to this repo) —
  flagged flawed by the owner; not imported, not referenced, not benchmarked.
- ❌ **Fine-tuning any model** — the whole pitch is training-free.
- ❌ **Real AAC user studies / IRB** — synthetic personas only.
- ❌ **Mobile / native client** — Streamlit web app only.
- ❌ **Auth, multi-tenant, rate-limiting** — single-user demo session.
- ❌ **Cloud deployment** — runs locally on the presenter's laptop.
- ❌ **Beating SOTA on any single metric** — the story is the agentic
  architecture and multimodal fusion, not raw numbers.

## Submission (May 6)

The submission bundle is produced by:

```bash
bash scripts/freeze_requirements.sh    # on the demo laptop, after May 5 dry-run
python scripts/build_submission_zip.py # produces outputs/ProjectPhase3_<UBid>.zip
```

UBid resolution order: `--ubid` CLI arg → `GSD_UBID` env var →
`git config user.email` first segment (filtered for GitHub noreply) →
fallback `unknown` (with warning).

The zip **contains**: `app.py`, `pipeline/`, `perception/`, `eval/`,
`data/`, `scripts/`, `requirements.txt`, `requirements.lock.txt`,
`README.md`, `paper/main.pdf`, `outputs/slides.pptx`, `outputs/demo_video.mp4`
(if present), the four paper plots, `outputs/phase3_results.json`,
`outputs/ablations.json`, and a pre-ingested `chroma_db/`.

**Excluded** (always): `.env` (NEVER — contains the GROQ_API_KEY secret),
`__pycache__/`, `.git/`, `.planning/`, `outputs/eval_run_*.jsonl`,
`outputs/streamlit_*.log`, `*.log`, `*.pyc`, `.DS_Store`, `.venv/`,
`.pytest_cache/`, `*.egg-info/`, paper LaTeX build artefacts
(`paper/main.aux` etc.).

The build script fails fast with a clear missing-list if any REQUIRED
artifact is absent; pass `--strict` to also gate every OPTIONAL artifact
(used for the May 5 dry-run sanity pass).

## License + acknowledgements

Course project for **CSE 635 — NLP and Text Mining (Spring 2026)** at
the University at Buffalo, taught by **Rohini K. Srihari**. This is
**Project 4** of the four candidate projects in the course brief.

The Phase 3 work in this repository extends the **Milestone 2 baseline**
(`Milestone2/milestone2_devchira_v1.pdf` and `Milestone2/AAC_Milestone2_Baseline.ipynb`)
along five upgrades (LLM intent router, dense ChromaDB retrieval,
cross-encoder reranker, live MediaPipe pipeline, NLI faithfulness) plus
the four bonus features above. The 75 memory documents, 60 evaluation
queries, and 3 profile JSONs are carried forward from Milestone 2 as
canonical eval fixtures.

No license claim is made; this is academic coursework.
