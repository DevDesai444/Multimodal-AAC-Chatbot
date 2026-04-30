# Codebase Structure
<!-- last_mapped_commit: 2026-04-30 -->

**Analysis Date:** 2026-04-30

## Directory Layout

```
Term Project/                              # Git repo root
├── Multimodal AAC Implementation/         # Main application
│   ├── app.py                             # Gradio entry point + bridge handlers
│   ├── requirements.txt                   # Python dependencies
│   ├── .env.example                       # Environment variable template
│   ├── .gitignore
│   ├── pipeline/                          # All NLP/ML pipeline logic
│   │   ├── __init__.py                    # Public API barrel (explicit __all__)
│   │   ├── generator.py                   # 8-step orchestration pipeline
│   │   ├── intent_router.py               # Query intent classification (Groq)
│   │   ├── retriever.py                   # Dense retrieval + reranking
│   │   ├── nli_scorer.py                  # Faithfulness scoring (DeBERTa NLI)
│   │   ├── ingestion.py                   # Document → persona JSON pipeline
│   │   ├── gesture_detector.py            # MediaPipe gesture recognition thread
│   │   ├── session_state.py               # Per-session state and priors
│   │   └── summarizer.py                  # Evidence card summarization (Anthropic)
│   ├── eval/
│   │   └── evaluate.py                    # Offline evaluation suite (CLI)
│   ├── personas/                          # AAC user profile JSONs
│   │   ├── alex_carter.json
│   │   ├── maria_santos.json
│   │   └── jamie_park.json
│   ├── chroma_db/                         # ChromaDB persistent vector store
│   │   └── <uuid>/                        # One directory per ChromaDB collection
│   └── static/
│       └── style.css                      # Custom CSS for the Gradio UI
├── Milestone2/                            # Milestone 2 baseline experiment
│   ├── AAC_Milestone2_Baseline.ipynb      # TF-IDF baseline notebook
│   ├── data/
│   │   ├── all_memories.json
│   │   ├── eval_queries.json
│   │   ├── profile_aac_user_01.json
│   │   ├── profile_aac_user_02.json
│   │   └── profile_aac_user_03.json
│   └── outputs/
│       └── baseline_results.json
├── .planning/                             # GSD planning documents
│   └── codebase/                          # Codebase maps (this directory)
├── Multimodal_AAC_Project_Proposal.md
├── Multimodal_AAC_Project_Proposal.pdf
├── Multimodal_AAC_Project_Proposal_ACL.docx
├── Multimodal_AAC_Project_Proposal_ACL.pages
├── architecture_diagram.png
├── render_acl_docx.py
├── render_proposal_pdf.py
├── sample_dialogues_and_cues.jsonl
├── sample_memories.jsonl
├── sample_profile.json
└── ProjectTopics_2026_CSE_635__NLP_and_Text_Mining_Final.pdf
```

## Directory Purposes

| Directory | Purpose |
|-----------|---------|
| `Multimodal AAC Implementation/` | Complete runnable application — Gradio web UI + full NLP pipeline |
| `pipeline/` | Importable Python package for all ML/NLP components |
| `personas/` | AAC user profile JSONs with memory corpora and evaluation queries |
| `chroma_db/` | ChromaDB persistent vector store; one collection per `{persona_key}_{bucket}` |
| `eval/` | Standalone offline evaluation scripts |
| `static/` | Static assets served with Gradio (CSS) |
| `Milestone2/` | Milestone 2 TF-IDF baseline experiments, separate from main app |
| `.planning/codebase/` | GSD codebase map documents |

## Key File Locations

### Entry Points
- `Multimodal AAC Implementation/app.py` — Primary app entry: `python app.py` (must run from inside `Multimodal AAC Implementation/`)
- `Multimodal AAC Implementation/eval/evaluate.py` — Evaluation CLI: `python eval/evaluate.py --persona alex_carter`

### Configuration
- `Multimodal AAC Implementation/.env.example` — Template for `GROQ_API_KEY`, `ANTHROPIC_API_KEY`
- `Multimodal AAC Implementation/requirements.txt` — All Python package dependencies

### Core Logic
- `pipeline/generator.py` — Top-level orchestrator; `generate_response()` is the main callable
- `pipeline/retriever.py` — RAG core: `retrieve()`, `index_persona()`, `clear_and_reindex_persona()`
- `pipeline/intent_router.py` — Query routing: `classify_intent()`
- `pipeline/ingestion.py` — Document ingestion: `ingest_documents()`
- `pipeline/session_state.py` — Conversation state: `SessionState` class

### Data
- `personas/*.json` — Persona memory corpora and evaluation queries
- `Milestone2/data/` — Raw data for Milestone 2 experiments

## Naming Conventions

| Element | Convention | Example |
|---------|-----------|---------|
| Pipeline modules | `snake_case.py` matching component name | `intent_router.py`, `session_state.py` |
| Persona JSON files | `firstname_lastname.json` | `alex_carter.json` |
| ChromaDB collections | `{persona_key}_{bucket}` | `alex_carter_family` |
| Persona keys (code) | `re.sub(r"\s+", "_", name).lower()` | `"alex_carter"` |
| Bucket names | lowercase constants | `family`, `daily_routine` |
| Bridge handlers | `{action}_handler(payload_json, session)` | `upload_handler`, `add_persona_handler` |

## Where to Add New Code

**New pipeline component:**
1. Create `pipeline/{component_name}.py`
2. Add to `pipeline/__init__.py` `__all__`
3. Import and call from `pipeline/generator.py` at appropriate step

**New bridge handler (new UI feature):**
1. Add handler function to `app.py` with signature `(payload_json: str, session: SessionState) -> tuple[str, SessionState]`
2. Add hidden `gr.Textbox` input/output pair in `gr.Blocks` layout and bind with `.change()`
3. Add `#new-input, #new-output { display: none !important; }` to `_GRADIO_CSS`

**New persona:**
- Option A (manual): Create `personas/{firstname_lastname}.json` following existing schema
- Option B (automated): Upload documents via UI → `ingestion.ingest_documents()` auto-generates JSON

**New evaluation metric:**
Add function to `eval/evaluate.py` and integrate into `main()` CLI dispatch.

## Special Directories

| Directory | Generated? | Committed? | Notes |
|-----------|-----------|-----------|-------|
| `chroma_db/` | Yes (by `retriever.index_persona()`) | Yes | Pre-populated so app works without re-indexing |
| `__pycache__/` | Yes | No | `.gitignore`d |
| `.claude/` | Yes (by Claude Code) | No | Present at repo root and in `Multimodal AAC Implementation/` |
| `.planning/` | Yes (by GSD) | Yes | Planning documents |

---
*Structure analysis: 2026-04-30*
