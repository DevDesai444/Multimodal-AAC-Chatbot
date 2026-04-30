# Codebase Structure
_Last updated: 2026-04-30_

## Directory Layout

```
Term Project/                              # Git repo root
├── Multimodal AAC Implementation/         # Main application (has its own .git)
│   ├── app.py                             # Gradio entry point — run this
│   ├── requirements.txt                   # Python dependencies
│   ├── pipeline/                          # All NLP/ML pipeline modules
│   │   ├── __init__.py
│   │   ├── generator.py                   # 8-step orchestration
│   │   ├── intent_router.py               # PERSONAL/CONTEXTUAL/OPEN_DOMAIN classifier
│   │   ├── retriever.py                   # Dense retrieval + cross-encoder reranking
│   │   ├── ingestion.py                   # Document ingest → persona JSON
│   │   ├── gesture_detector.py            # Webcam MediaPipe gesture recognition
│   │   ├── nli_scorer.py                  # Faithfulness / hallucination scoring
│   │   ├── summarizer.py                  # Anthropic evidence summarizer (display only)
│   │   └── session_state.py               # Per-tab session: priors + history
│   ├── personas/                          # AAC user profile JSONs (source of truth)
│   │   ├── alex_carter.json
│   │   ├── maria_santos.json
│   │   └── jamie_park.json
│   ├── chroma_db/                         # ChromaDB persisted vector store
│   │   ├── chroma.sqlite3                 # ChromaDB metadata catalog
│   │   └── {uuid}/                        # One directory per HNSW segment
│   ├── eval/                              # Evaluation suite
│   │   └── evaluate.py                    # 5-metric eval + ablation CLI
│   └── static/
│       └── style.css                      # UI stylesheet loaded into app.py
├── Milestone2/                            # Earlier milestone (baseline notebook)
│   ├── AAC_Milestone2_Baseline.ipynb      # Jupyter notebook — baseline implementation
│   ├── data/
│   │   ├── all_memories.json              # Pooled memory corpus for baseline
│   │   ├── eval_queries.json              # Evaluation queries for baseline
│   │   ├── profile_aac_user_01.json       # User profiles (baseline format)
│   │   ├── profile_aac_user_02.json
│   │   └── profile_aac_user_03.json
│   └── outputs/
│       └── baseline_results.json          # Stored baseline eval results
├── .planning/
│   └── codebase/                          # GSD codebase map documents
├── sample_profile.json                    # Prototype persona schema (early design)
├── sample_dialogues_and_cues.jsonl        # Sample dialogue dataset (proposal era)
├── sample_memories.jsonl                  # Sample memory entries (proposal era)
├── render_acl_docx.py                     # Utility: render proposal to DOCX
├── render_proposal_pdf.py                 # Utility: render proposal to PDF
├── architecture_diagram.png               # System diagram image
└── Multimodal_AAC_Project_Proposal.md     # Project proposal (ACL format)
```

## Directory Purposes

**`Multimodal AAC Implementation/pipeline/`:**
- Purpose: All pipeline logic; imported by `app.py` and `eval/evaluate.py`
- Contains: 8 Python modules (each runnable standalone for self-testing via `__main__`)
- Key files: `generator.py` (top-level orchestration), `retriever.py` (models + ChromaDB), `session_state.py` (mutable per-session state)

**`Multimodal AAC Implementation/personas/`:**
- Purpose: AAC user profiles in JSON format; primary data store for the app
- Contains: One JSON per user; created by `ingestion.py` or hand-authored
- Schema fields: `name`, `age`, `condition`, `communication_style`, `cue_calibration` (dict), `memory_corpus` (list of bucketed chunk dicts), `evaluation_queries` (list, required by `eval/evaluate.py`)
- Key files: `alex_carter.json` (most complete example with all fields), `maria_santos.json`, `jamie_park.json`

**`Multimodal AAC Implementation/chroma_db/`:**
- Purpose: Persisted ChromaDB vector store; managed entirely by `pipeline/retriever.py`
- Contains: `chroma.sqlite3` + UUID-named HNSW index directories
- Collection naming: `{persona_key}_{bucket}` e.g. `alex_carter_family`
- Generated: Yes (auto-created by retriever on first index)
- Committed: Yes (current state in repo)

**`Multimodal AAC Implementation/eval/`:**
- Purpose: Offline evaluation of the full pipeline against ground-truth labels
- Contains: `evaluate.py` (CLI), outputs written to `eval/results_phase3.json` on run
- Key file: `evaluate.py` — run with `python eval/evaluate.py --all` from project root

**`Multimodal AAC Implementation/static/`:**
- Purpose: CSS served by Gradio; loaded at app startup into `app.py`
- Contains: `style.css` — single stylesheet for the entire AAC UI

**`Milestone2/`:**
- Purpose: Earlier project milestone — TF-IDF keyword baseline in Jupyter notebook
- Contains: Jupyter notebook, data files (JSON format), baseline output
- Relationship to main app: predecessor implementation; `retriever.py` exposes `retrieve_tfidf()` for ablation comparison

**Root-level sample files:**
- `sample_profile.json`: Early prototype persona schema (predates current format; not used by app)
- `sample_dialogues_and_cues.jsonl`: Proposal-era sample data (not used by app directly)
- `sample_memories.jsonl`: Proposal-era memory format (not used by app)

## Key File Locations

**Entry Points:**
- `Multimodal AAC Implementation/app.py`: Main application — `python app.py` from its directory
- `Multimodal AAC Implementation/eval/evaluate.py`: Evaluation CLI — `python eval/evaluate.py --all`
- Each pipeline module has a `__main__` self-test block for standalone testing

**Configuration:**
- `Multimodal AAC Implementation/requirements.txt`: Python package dependencies
- Environment variables: `GROQ_API_KEY` (required), `ANTHROPIC_API_KEY` (optional)
- Persona order in UI: hardcoded in `app.py:load_personas()` as `["alex_carter.json", "maria_santos.json", "jamie_park.json"]`

**Core Logic:**
- `Multimodal AAC Implementation/pipeline/generator.py`: Read this first to understand the full request lifecycle
- `Multimodal AAC Implementation/pipeline/retriever.py`: All vector search logic + model loading
- `Multimodal AAC Implementation/pipeline/session_state.py`: Session state schema and prior update rules

**Data:**
- `Multimodal AAC Implementation/personas/*.json`: Live persona profiles (read on every request; written by ingestion)
- `Multimodal AAC Implementation/chroma_db/`: Vector embeddings (managed by retriever only)
- `Milestone2/data/`: Baseline evaluation data (not consumed by the main app)

**Testing/Evaluation:**
- `Multimodal AAC Implementation/eval/evaluate.py`: Full pipeline evaluation with 5 metrics
- Each `pipeline/*.py` module: standalone `__main__` self-test (run individually)

## Naming Conventions

**Files:**
- Pipeline modules: `snake_case.py` (e.g., `intent_router.py`, `gesture_detector.py`)
- Persona JSONs: `snake_case.json` matching the persona key derived from display name (e.g., `alex_carter.json`)
- ChromaDB collections: `{persona_key}_{bucket}` (e.g., `alex_carter_family`)

**Directories:**
- Pipeline package: `pipeline/` (lowercase)
- Personas: `personas/` (lowercase)
- The main app subdirectory uses spaces: `Multimodal AAC Implementation/` (treat as a separate subproject)

**Variables / Keys:**
- Persona key: snake_case string, derived via `re.sub(r"\s+", "_", name).lower()` (e.g. `"Alex Carter"` → `"alex_carter"`)
- Bucket names: five fixed lowercase strings — `family`, `medical`, `daily_routine`, `preferences`, `social`
- Gesture cue names: five lowercase strings — `thumbs_up`, `thumbs_down`, `head_nod_neg`, `smile`, `neutral`

## Where to Add New Code

**New pipeline stage (e.g. query rewriting):**
- Create `Multimodal AAC Implementation/pipeline/query_rewriter.py`
- Import and call it in `pipeline/generator.py:generate_response()` between intent classification (step 3) and retrieval (step 4)
- Add a new bridge handler in `app.py` only if the stage needs to be triggered from JS separately

**New persona:**
- Add `Multimodal AAC Implementation/personas/{key}.json` following the schema of `alex_carter.json`
- Must include `memory_corpus` (list of chunk dicts with `id`, `bucket`, `text`, `source_file`, `chunk_index`)
- Optionally add `evaluation_queries` if the persona should be evaluated by `eval/evaluate.py`
- Add filename to the `order` list in `app.py:load_personas()` to control tab position

**New semantic bucket:**
- Update `BUCKETS` tuple in `pipeline/ingestion.py`, `pipeline/retriever.py`, and `pipeline/session_state.py`
- Update `_BUCKET_KEYWORDS` dict in `pipeline/retriever.py`
- Update `BUCKET_NEIGHBOURS` in the JS section of `app.py` (client-side prior animation)
- Re-index all personas after changing buckets

**New evaluation metric:**
- Add a `run_*()` function in `Multimodal AAC Implementation/eval/evaluate.py`
- Call it inside `evaluate_persona()` and add result key to the returned dict
- Add a column to `print_main_table()`

**New gesture type:**
- Add detection logic in `pipeline/gesture_detector.py` (pure helper function, then integrate into `_loop`)
- Add to `_PRIORITY` tuple in `gesture_detector.py` (highest priority first)
- Add mapping entry in each persona's `cue_calibration` dict in their JSON file
- Update `GESTURES` array in the JS section of `app.py` for client-side display

**UI changes:**
- HTML structure: `_HTML_TEMPLATE` string in `app.py` (lines ~386–1372)
- CSS: `Multimodal AAC Implementation/static/style.css`
- New JS→Python bridge: add a hidden textbox pair in the Gradio block, a Python handler function, and `.change()` wiring in `app.py`

## Special Directories

**`chroma_db/`:**
- Purpose: Persisted HNSW vector index for all persona embeddings
- Generated: Yes — auto-created and managed by `retriever.py`
- Committed: Yes (current embeddings committed to repo)
- Do not modify manually — always use `index_persona()` or `clear_and_reindex_persona()` from `retriever.py`

**`__pycache__/`:**
- Generated: Yes (Python bytecode cache)
- Committed: No (present locally but gitignored in `Multimodal AAC Implementation/.gitignore`)

**`.planning/codebase/`:**
- Purpose: GSD codebase map documents for planning tools
- Generated: Yes (by GSD mapper)
- Committed: Intended to be committed as project documentation
