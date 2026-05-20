# Phase 2: Multimodal Perception + Streamlit Demo — Context

**Gathered:** 2026-05-02 (replan after pivot)
**Status:** Ready for planning
**Source:** `/gsd-discuss-phase 2` — folder-driven AAC pivot decided 2026-05-02 during `/gsd-verify-work 2` (Test 3 owner-rejection of the 3-hardcoded-persona scaffold). Supersedes the 2026-05-01 pre-pivot CONTEXT.

> **Pivot summary.** The product surface is no longer 3 hardcoded personas
> (Alex / Maria / Jamie). The shipped UX is a generic, production-feeling
> AAC chatbot where the end-user picks a *local folder named after them*,
> the app ingests every supported file in it (PDF, JSON, plain text,
> markdown, DOCX) at runtime, indexes it into a per-folder ChromaDB
> collection, and answers partner queries against that personal corpus
> alongside the live MediaPipe cue layer. Camera selection and
> stream-restart are first-class concerns. The Milestone 2 set survives
> only as eval fixtures (`data/aac_user_0{1,2,3}/`) for Phase 4. The
> pipeline shape from Milestone 2 (3-class intent → 5-bucket retrieval →
> rerank → composer → Groq llama-3.1) is preserved verbatim — only the
> data-layer and persona-binding pivot.

<domain>
## Phase Boundary

**Goal (post-pivot):** A working `streamlit run app.py` demo where:

1. On first launch (no folders in history), the page shows ONLY a folder-picker block with a friendly headline ("Pick a folder named after the person you're assisting"). Submit form, webcam tile, inspector are hidden until a folder is bound.
2. The user binds a folder via a **path text input + Recent folders dropdown + 'Open folder' button**. There is **no persona dropdown anywhere**. The bound folder's display name appears as a hero header (e.g. "AAC user: **Dev Desai**") — selecting another folder swaps the displayed name, the per-folder ChromaDB collection, the cue calibration, the bucket priors, and clears history, all in one rerun. The switch is meant to *feel* like changing person in real time.
3. On first bind of a new folder, the app **ingests every supported file** (PDF / TXT / MD / JSON / DOCX) into a per-folder ChromaDB collection at `./chroma_db/<folder_slug>/`. Each chunk is **LLM-classified into one of the locked 5 buckets** (`family / medical / daily_routine / preferences / social`) via a one-shot Groq call so the existing pipeline shape is preserved with zero changes. JSON files matching the Milestone 2 schema bypass classification. Ingest progress is shown via phased `st.progress`. Classifications + per-file content hash are cached in `<user_folder>/.aac_index.json` so re-opens are free.
4. A live webcam tile shows the current frame plus a coloured cue badge. The user can pick the **webcam from an enumerated camera selectbox** (probes `cv2.VideoCapture(i)` for `i in [0..3]`, prefers built-in cameras by name) and click an always-visible **'↻ Restart stream'** button next to the cue badge to recover from a hung producer. Camera index persists at the root of `.streamlit/folder_history.json` (per-machine).
5. The Live MediaPipe ↔ Simulated cue log toggle works without restart (FOLD pattern from Plan 02-04 preserved).
6. The user types a partner utterance, hits submit, and within ≤ 6 s sees three candidate responses side-by-side, plus the inspector panel (top-3 evidence with bucket labels, intent class with confidence, applied cue constraint, per-stage latency badges, bucket-prior bar chart in locked order family → medical → daily_routine → preferences → social).
7. Clicking a candidate "accepts" it — bucket prior for that response's top-evidence bucket bumps `+0.1`.
8. A "Reset session" button clears conversation history, resets bucket priors to 1.0, clears cue trajectory state — but keeps the folder bound.

**Phase 2 still consumes Phase 1 verbatim.** `from pipeline import respond` is the only call into the agentic core. Phase 2 layers (a) the MediaPipe perception module under `perception/` (already shipped, folder-agnostic — kept), (b) a new ingest pipeline under `pipeline/` (PDF/TXT/MD/JSON/DOCX → chunk → LLM-classify-bucket → embed → ChromaDB), and (c) an updated Streamlit single-file `app.py` with the folder picker + camera controls.

**End state**: An unscripted demo on the presenter's laptop where the presenter picks a folder named after themselves (or one of the eval fixtures), the app indexes it in ~5 s, the live webcam tile shows their face with a thumbs-up flipping the cue badge, and a partner-query → 3-candidate → accept flow runs end-to-end in < 6 s. LIVE mode is the May 6 demo path (protobuf fix is a blocking pre-task); SIMULATED mode remains as an automatic runtime safety net.

**Phase requirements (14, all carried over):**
`CUE-01, CUE-02, CUE-03, CUE-04, CUE-05, CUE-06,
UI-01, UI-02, UI-03, UI-04, UI-05, UI-06, UI-07, UI-08`

CUE-* are already closed in code (Plans 02-02 and 02-03) and remain valid post-pivot — the perception layer is folder-agnostic. UI-01..08 must be re-verified against the new product surface; the prior closures (Plans 02-04 and 02-05) hold for the parts that survive but the persona-dropdown/persona-id paths get replaced. See `<code_context>` for the exact survives-vs-replaces map.

</domain>

<decisions>
## Implementation Decisions

### Folder picker UX + persistence

- **D-01: No persona dropdown anywhere.** The current `st.selectbox("Persona", PERSONA_IDS, ...)` in `app.py` is removed entirely. The folder picker IS the person-selector.
- **D-02: Folder picker = path text input + Recent folders dropdown + 'Open folder' button.** Lives at the top of the left column where the persona dropdown used to be. Reasons: works in pure Streamlit; no third-party Streamlit components (Plan 02-05 explicitly maintained zero); deterministic for the live demo. Skip Tkinter folder dialog (server-side popup risks), drag-drop (component ban), and community packages (component ban).
- **D-03: Bound folder's display name shown as a hero header** (e.g. "AAC user: **Dev Desai**"). Display name = `profile.display_name` from `<folder>/profile.json` if present, else titlecased folder basename (e.g. `dev-desai` → "Dev Desai", `aac_user_01` → "Aac User 01"; the 3 fixture folders carry an explicit `profile.display_name` so they keep showing "Alex Carter" / "Maria Santos" / "Jamie Park" for the eval harness). The switch must feel like changing person in real time.
- **D-04: Folder slug = sanitized basename**, regex roughly `[a-z0-9_-]+`, lowercased. On collision with an existing slug whose abs_path differs, append `-2`/`-3`/… and record the mapping in `.streamlit/folder_history.json`. Display name is always the unmodified basename — slug suffix is internal.
- **D-05: Persistence in `.streamlit/folder_history.json`.** Cap 10 entries. Schema:
  ```json
  {
    "camera_index": 0,
    "last_opened_slug": "dev-desai",
    "folders": [
      {"slug": "dev-desai", "display_name": "Dev Desai", "abs_path": "/Users/dev/Documents/MyAAC", "last_opened_iso": "2026-05-02T18:00:00Z", "file_count": 12}
    ]
  }
  ```
  Auto-restore last-opened folder on next launch. `camera_index` persisted at the root (per-machine, not per-folder) — Test 1 closure.
- **D-06: First-run = picker-only screen.** If `folder_history.json` is empty AND no folder is currently bound, render only the picker block, centered, with the headline "Pick a folder named after the person you're assisting" + a one-line explainer "We'll index every PDF, JSON, text, or markdown file in it." Submit form, webcam tile, inspector are hidden until binding succeeds. After bind, the full demo layout appears. A 'Switch folder' button next to the hero header re-expands the picker without hiding the rest.
- **D-07: Validation = strict + auto-suffix.** Path must exist and be a directory (else `st.error("Path is not a folder.")`); folder must contain at least one supported file (PDF/TXT/MD/JSON/DOCX) (else `st.warning("No supported documents found in this folder. Add some and click Refresh.")`, binding deferred); slug collisions auto-suffix.

### Mixed-format ingest + bucketing

- **D-08: LLM-classify each chunk into one of the locked 5 buckets at ingest time.** A one-shot Groq call (using the same `pipeline/llm_client.py` from Phase 1) tags each chunk with one of `family / medical / daily_routine / preferences / social`. This preserves the entire pipeline shape with zero changes — `pipeline/retrieval.py`, `pipeline/bucket_priors.py`, `pipeline/orchestrator.py`, the bucket-prior bar chart, MEM-04 keyword pre-filter, and the eval delta vs Milestone 2 all continue working unchanged.
- **D-09: Ingest cost ≈ 4 s for ~75 chunks** (~50 ms per Groq call). Acceptable on a one-time first-bind; cached per-chunk in `<folder>/.aac_index.json` so re-opens are free. Re-classify only chunks whose source file's content hash changed.
- **D-10: Supported v1 file types: PDF, TXT, MD, JSON, DOCX.** OCR is out (no pytesseract). RTF skipped. Per-type chunkers:
  - **PDF**: `pypdf` (or `pdfplumber` if pypdf misbehaves); per-page extract; chunk at ~400 tokens with 50-token overlap.
  - **TXT/MD**: direct read; chunk at ~400 tokens with header-aware splitting for markdown.
  - **JSON**: two modes — (a) if shape matches Milestone 2 (`{persona_id: [{bucket, text, id}]}` or `{bucket: [{text, id}]}` or list of `{bucket, text, id}`), use buckets directly and skip LLM classification; (b) otherwise flatten top-level values to text and treat each as a chunk subject to LLM classification.
  - **DOCX**: `python-docx`; concatenate paragraphs + chunk at ~400 tokens.
- **D-11: ChromaDB layout per-folder root** at `./chroma_db/<folder_slug>/` with one `PersistentClient` and 5 collections (one per bucket), exactly mirroring Phase 1 layout. Eval fixtures keep `./chroma_db/aac_user_0{1,2,3}/` untouched. `pipeline.retrieval._persona_dir(persona_id, embedder_name)` already takes a slug; rebinding `persona_id` → `folder_slug` throughout the pipeline is the only API change.
- **D-12: Ingest UI = phased `st.progress`.** Phases displayed in order: "Reading {N} files…" → "Chunking…" → "Classifying buckets via Groq…" → "Embedding {M} chunks…" → "Persisting to ChromaDB…". Submit form is gated behind ingest-complete state. Empty folder → friendly empty-state copy with a 'Drop a sample PDF and click Refresh to get started' hint.
- **D-13: `<folder>/.aac_index.json` schema** (cached classifications + per-file content hash):
  ```json
  {
    "schema_version": 1,
    "ingested_at_iso": "2026-05-02T18:00:00Z",
    "files": {
      "Recipes.pdf": {"sha256": "abc123…", "chunk_ids": ["c001", "c002", "c003"]}
    },
    "chunks": {
      "c001": {"file": "Recipes.pdf", "page": 1, "bucket": "preferences", "text": "I love…"}
    }
  }
  ```
  On re-open, only re-process files whose `sha256` changed. New files since last ingest are appended.
- **D-14: Folder-substructure subfolders are NOT used as buckets.** Ingest walks the folder tree (one level deep is fine for v1); subfolders are just more sources. This was rejected as inconsistent with the production-polish bar — the user shouldn't be required to organize their folder into 5 named subfolders.

### Cue calibration source for arbitrary folders

- **D-15: Default `DEFAULT_CUE_CALIBRATION` constant in `pipeline/cue_resolver.py`.** Single source of truth in code. Defaults:
  - `thumbs_up → "affirmative — confirm and continue"`
  - `head_shake → "negative — disagree gently"`
  - `head_nod_neg → "negative — acknowledge and pivot"`
  - `smile → "positive — warm tone"`
  - `neutral → "no constraint"`
- **D-16: Strict per-cue merge against folder-supplied profile.** If `<folder>/profile.json` exists with a `cue_calibration` key, each of the 5 cues independently picks (folder profile value if present) else (default) else (`"no constraint"`). Never crash on a partial profile — missing keys silently fall back.
- **D-17: `profile.json` schema is fully optional and forgiving.** Recognized keys: `display_name?: str`, `cue_calibration?: dict[str, str]`, `condition?: str`, `style?: str`. All optional. Any unknown keys are ignored. The 3 eval fixture profiles already contain `display_name`, `cue_calibration`, `condition`, `style` — they keep working without edits.
- **D-18: One-line resolver edit.** `pipeline/cue_resolver.py.resolve_cue(profile, cue_event)` reads `profile.get("cue_calibration", {}).get(cue, DEFAULT_CUE_CALIBRATION.get(cue, "no constraint"))`. Eval fixtures keep their existing per-persona calibration; new arbitrary folders without a profile.json fall through to defaults.

### Camera selection + stream restart

- **D-19: Enumerated camera selectbox + numeric fallback.** On page load (in LIVE mode), probe `cv2.VideoCapture(i)` for `i in [0, 1, 2, 3]`. For each that opens AND yields a frame, capture a friendly name where possible (AVFoundation device name on macOS, V4L2 on Linux). Render `st.selectbox("Camera", detected_cameras, format_func=...)` listing display names with the index in parentheses. Selecting a camera writes `st.session_state["camera_index"]` and triggers a CueStream cache invalidation. If enumeration finds zero working cameras, render `st.number_input("Camera index", 0, 8, 0)` as a manual fallback. Prefer (sort first) cameras whose name matches `/FaceTime|Built[-_ ]?in|Internal/i` so the iPhone Continuity Camera surprise from Test 1 is closed.
- **D-20: Always-visible '↻ Restart stream' button next to the cue badge in LIVE mode.** Click → invalidate the `@st.cache_resource(_cue_stream)` factory, signal the existing CueStream to stop (set stop flag, join thread with 2 s timeout), and instantiate a fresh one. Closes Test 1's "no refresh option" gap explicitly.
- **D-21: `CueStream.is_healthy()` flag.** New method returning `False` if no frame has arrived in >2 s after `start()`. Drives an automatic yellow banner: "Live stream stalled — click ↻ Restart stream." App polls `is_healthy()` at the same cadence as `latest_cue()`.
- **D-22: Camera index persists at the ROOT of `.streamlit/folder_history.json`** (per-machine, not per-folder). The semantic is: hardware is the same regardless of which folder is bound. Survives folder switches AND `streamlit run` restarts.
- **D-23: Demo path = LIVE primary for May 6.** The user explicitly accepted the protobuf-fix risk. The replan must include a blocking pre-task to resolve the local cv2/protobuf mismatch on this laptop. SIMULATED mode remains as the automatic runtime safety net via the existing FOLD pattern + yellow banner if LIVE fails on the day. Plan 02-04's `_pending_cue_mode` FOLD pattern is preserved verbatim.

### Latency budget (carried from pre-pivot CONTEXT)

- Phase 1 measured warm-state P95 = 236 ms (offline, generation stubbed) and ~2–3 s when the LLM is alive (Milestone 2 baseline).
- Ingest cost: ~4 s for ~75 chunks (one-time per folder, cached). Not on the per-query latency path.
- **Demo target unchanged**: end-to-end ≤ 6 s on warm cache. BON-01 latency fallback (Phase 3) remains the safety net.

### Hard rules carried over (unchanged)

- **Do not import or reference `../Multimodal AAC Implementation/`** (out of scope per CLAUDE.md).
- **No fine-tuning.**
- **Pipeline shape from Milestone 2 is preserved.** 3-class intent → 5-bucket retrieval → rerank → composer → Groq llama-3.1.
- **Hard-coded API keys forbidden;** `GROQ_API_KEY` from `.env` (UI-08 unchanged).
- **No Phase 3/4/5 features in Phase 2.** Specifically: no BON-01 latency fallback, no BON-02 candidate-selection embedding feedback, no BON-03 iris/gaze, no BON-04 audio capture, no NLI faithfulness, no ablation toggles, no eval-from-UI button.

### Claude's Discretion

- Exact width / typographic treatment of the hero "AAC user: …" header — mid-sized; bigger than the inspector subheadings, smaller than the page title.
- Slug regex precise form (`[a-z0-9_-]+`, `[a-z0-9-]+`, etc.) — pick whatever Python `re` makes ergonomic; lowercase, ASCII-only, no spaces.
- Chunker tunables (400 tokens / 50 overlap) — adjust if MiniLM embed quality degrades; the values are recommendations, not a contract.
- File-walking depth: one level deep is fine for v1; descend recursively if the user pushes back during May 5 dry-run.
- Camera enumeration upper bound (probe `[0..3]`) — extend to `[0..7]` if a real machine has more devices; cost is ~50 ms × extra slots.
- Whether to lazy-load the LLM-classifier (Groq client is already lazy via `llm_client.py` — likely no extra work needed).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project planning artifacts (post-pivot)
- `.planning/PROJECT.md` §"Product surface — folder-driven AAC" — locks the new product surface; the rest of PROJECT.md describes Phase 3 capstone scope.
- `.planning/REQUIREMENTS.md` — REQ-IDs CUE-01..06 (closed in code) + UI-01..08 (closed pre-pivot, must re-verify against new product). The acceptance text for UI-01 ("User selects active persona from a dropdown") is OBSOLETE; planner should treat UI-01 as "User selects active AAC user folder; bound folder's name shown as hero header."
- `.planning/ROADMAP.md` §"Phase 2 — Multimodal Perception + Streamlit Demo" — superseded section explicitly notes pivot; success criterion 3 (Jamie persona switch) is replaced by "switching the bound folder rebuilds the per-folder retrieval state cleanly."
- `.planning/STATE.md` §"Phase 2 progress" + §"Next Action" — survives-vs-replaces inventory; deferred Plan 02-05 Task 3 (May 5 dry-run); cv2/protobuf demo-day caveat (now upgraded to a blocking pre-task per D-23).
- `CLAUDE.md` (project root) — hard rules: folder-driven product surface; camera selection in UI; in-app retry control; old impl folder OOS; training-free; demo calendar.

### Phase 1 surfaces (sealed — consume verbatim)
- `pipeline/__init__.py` — `respond(persona_id, query, cue_event, conversation_history=None) -> RespondResult` is the public entry. `persona_id` will be rebound to `folder_slug` post-pivot but the signature is unchanged.
- `pipeline/types.py` — `RespondResult`, `EvidenceItem`, `LatencyBreakdown`, `TokenCounts`, `IntentClass`. Unchanged.
- `pipeline/config.py` — `BUCKETS`, `CUE_LABELS`, `CONV_WINDOW`, `EVIDENCE_FLOOR`, `LATENCY_GREEN_MS`, `LATENCY_YELLOW_MS`. **`PERSONA_IDS` is now obsolete as a hardcoded constant** — the planner removes / deprecates it. Anywhere it's iterated (`pipeline/retrieval.py:260`, `:281`) must be rebound to "registered folder slugs from history" or kept Phase-4-only behind an eval-flag.
- `pipeline/data_loader.py` — `load_profile`, `load_memories`, `load_eval_queries`. The `persona_id ∈ {"aac_user_01","aac_user_02","aac_user_03"}` validation lines (`:12`, `:26`, `:38`) must be replaced with folder-existence checks; eval-fixture paths still resolve so Phase 4 keeps working.
- `pipeline/cue_resolver.py` — already maps cue → constraint per profile. New: `DEFAULT_CUE_CALIBRATION` constant + per-cue merge fallback (D-15..D-18).
- `pipeline/bucket_priors.py` — module-global priors keyed by persona/folder slug. No API change; key namespace just expands.
- `pipeline/retrieval.py` — `_persona_dir(persona_id, embedder_name)` already takes a slug; rebinding `persona_id` → `folder_slug` throughout is mechanical. The `search_all_personas` helper at `:254` and `:281` becomes Phase-4-eval-only.
- `.planning/phases/01-pipeline-core/01-SUMMARY.md` — phase-level rollup; smoke results, Rule-1 deviations, the 27/30 = 90% bucket hit rate baseline.

### Phase 2 surfaces (already shipped pre-pivot — survive as scaffolding)
- `perception/*` — gesture / affect / debounce / CueStream. **Folder-agnostic, kept verbatim.** New work: `CueStream.is_healthy()` method (D-21) + `WEBCAM_INDEX` becomes a runtime parameter not a `perception/config.py` constant (D-19).
- `app.py` (lines 1–736) — Streamlit shell. **Survives**: page config, `.streamlit/config.toml` theme tokens, `_pending_cue_mode` FOLD pattern, banners, `_reset_session` helper, submit form (UI-04), 3-candidate row (UI-05), inspector (UI-06), bucket-prior bar chart with locked x-axis order (UI-06), `_render_inspector`, `_render_candidates`, `_render_bucket_prior_chart`. **Replaces**: persona dropdown (D-01), `PERSONA_IDS` import, `_persona_label` map, `_active_persona_id` shadow key (rebind to `_active_folder_slug`), `_cue_stream` factory keyed by `(persona_id, mode)` → `(folder_slug, mode, camera_index)`. **Adds**: folder picker block, hero header, camera selectbox, '↻ Restart stream' button, ingest progress UI, first-run picker-only screen.
- `.planning/phases/02-multimodal-streamlit-demo/02-UI-SPEC.md` — UI-SPEC visual contract from Plan 02-04. Must be amended for the folder picker, hero header, camera selectbox, '↻ Restart stream' button, ingest progress UI, first-run screen. Hex codes / latency-chip tokens / bucket-prior x-axis order survive untouched.
- `.planning/phases/02-multimodal-streamlit-demo/02-PATTERNS.md` — pattern map from Plan 02-01. Reuse + extend.
- `.planning/phases/02-multimodal-streamlit-demo/02-HUMAN-UAT.md` — Test 1 sub-issues (camera + restart) and Test 3 scope-change must close in the new plans.
- `.planning/phases/02-multimodal-streamlit-demo/02-0{1..5}-SUMMARY.md` — per-plan rollups; reference for what's already on `main`.

### External docs (consult during planning)
- Streamlit: https://docs.streamlit.io/develop/api-reference (especially `session_state`, `selectbox`, `text_input`, `progress`, `cache_resource`, `empty`, `error`, `warning`, `toast`).
- ChromaDB persistent client: https://docs.trychroma.com/docs/run-chroma/persistent-client (`PersistentClient`, `get_or_create_collection`, `add`, `query`).
- pypdf: https://pypdf.readthedocs.io/en/stable/ (page-level text extract).
- python-docx: https://python-docx.readthedocs.io/ (paragraph iteration).
- MediaPipe Solutions API (Python): https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker, https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker.
- OpenCV `VideoCapture`: https://docs.opencv.org/4.x/d8/dfe/classcv_1_1VideoCapture.html (incl. backend selection on macOS — AVFoundation vs default).
- Groq SDK: https://console.groq.com/docs (used for the chunk-classification call; same client as `pipeline/llm_client.py`).

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets (survive the pivot — touch only minimally)

- **`perception/` package (entire)**: gesture_classifier, affect_classifier, debounce, simulated_cue, mediapipe_pipeline, types, config. Folder-agnostic. Only changes: (a) `CueStream.is_healthy()` method addition, (b) `WEBCAM_INDEX` becomes a constructor parameter (or kwargs override) instead of a fixed module constant.
- **`pipeline/orchestrator.py.respond(...)`** — public entry, signature unchanged. The first arg renames from `persona_id` to `folder_slug` semantically but the type stays `str` and the validation logic flows through `data_loader`.
- **`pipeline/cue_resolver.py.resolve_cue(profile, cue_event)`** — gains `DEFAULT_CUE_CALIBRATION` constant + per-cue merge fallback. Single small edit.
- **`pipeline/bucket_priors.py`** — no changes; the priors dict is keyed by string, doesn't care if the string is `aac_user_01` or `dev-desai`.
- **`pipeline/retrieval.py._persona_dir(persona_id, embedder_name)`** — already produces `./chroma_db/<slug>/<embedder_subdir>/`. Just rebind the `persona_id` argument.
- **`pipeline/reranker.py`, `pipeline/intent_router.py`, `pipeline/prompt_composer.py`, `pipeline/generation.py`, `pipeline/llm_client.py`** — no changes. The LLM-classifier for ingest reuses `llm_client.py` verbatim.
- **`app.py` Streamlit shell**: `.streamlit/config.toml` theme tokens, `_pending_cue_mode` FOLD pattern, banners, `_reset_session` helper, submit form, 3-candidate row + accept handler, inspector panel, bucket-prior bar chart with locked x-axis order, hex tokens. Survive verbatim.
- **Tests**: `tests/test_gesture_classifier.py`, `tests/test_affect_classifier.py`, `tests/test_debounce.py`, `tests/test_simulated_cue.py`, `tests/test_cuestream_lifecycle.py`. Folder-agnostic. Keep.

### Established Patterns (must preserve)

- **Lazy-import discipline**: `import perception` and `from perception.mediapipe_pipeline import CueStream` MUST NOT pull `cv2` or `mediapipe` into `sys.modules`. The `_check_no_cv_stack_loaded()` helper in `tests/test_cuestream_lifecycle.py` is the regression check; new ingest code must respect this (the ingest pipeline is allowed to import pypdf / python-docx eagerly because those have no GUI/protobuf dependency).
- **`@st.cache_resource` factory keyed by tuple**: pattern from Plan 02-04 `_cue_stream(persona_id, mode)`. The new key becomes `(folder_slug, mode, camera_index)`. Same pattern, expanded key.
- **FOLD pattern for forbidden mid-rerun state mutation**: Plan 02-04's `_pending_cue_mode`. New folds may be needed for `_pending_camera_index` and `_pending_folder_slug` — same shape: write to a `_pending_*` shadow key during a rerun, read+commit at the next safe boundary.
- **Hex pin-by-role + context-aware grep checks**: 13 pre-gate grep checks from Plan 02-05 must continue passing (`_INTENT_HEX`, `_LATENCY_HEX`, `_BUCKET_HEX`, `_INTENT_FALLBACK_BORDER` dicts; bucket-prior x-axis iterates `pl_config.BUCKETS`; latency thresholds from `p_config.LATENCY_*_MS`). Adding the folder picker / camera selectbox must NOT inline new ms or hex literals — extend the existing dicts.
- **Single canonical pipeline import**: `from pipeline.orchestrator import accept_feedback, reset_priors, snapshot_priors`. New: `from pipeline.ingest import ingest_folder, IngestProgress` (planner picks the exact module name).
- **Zero third-party Streamlit components.** Maintained.

### Integration Points

- `app.py` ↔ `pipeline.ingest` (NEW module) — folder picker calls `ingest_folder(abs_path) -> IngestResult` which writes ChromaDB + `.aac_index.json` and yields progress events for the Streamlit UI.
- `app.py` ↔ `pipeline.respond(folder_slug, query, cue, history)` — existing entrypoint, only the first-arg rename.
- `app.py` ↔ `perception.CueStream(mode, folder_slug, camera_index)` — extended constructor; mode and camera_index passed through to MediaPipe pipeline.
- `pipeline.cue_resolver.resolve_cue(profile, cue_event)` ↔ `<folder>/profile.json` (optional) — per-cue merge against `DEFAULT_CUE_CALIBRATION`.
- `app.py` ↔ `.streamlit/folder_history.json` (NEW file) — read on page load; written on every successful bind.

### Files that will be deleted or replaced

- `pipeline.config.PERSONA_IDS` — deprecate. Replaced by runtime folder-history reads. Anywhere it's iterated (`retrieval.py:260,281` `search_all_personas`) becomes Phase-4-eval-only.
- `app.py:32 from pipeline.config import PERSONA_IDS` — remove.
- `app.py:103-105 _PERSONA_LABELS = {...}` — remove.
- `app.py:204-215 st.selectbox("Persona", PERSONA_IDS, ...)` block — replaced by folder picker.
- `app.py:91 "persona_id": PERSONA_IDS[0]` session-state default — replaced by `"folder_slug": _last_opened_or_None`.
- Anywhere `_active_persona_id` is referenced — rename to `_active_folder_slug`.

</code_context>

<specifics>
## Specific Ideas

### Target file breakdown (planner may split tasks differently but should preserve this surface)

```
Final-Implementation/
├── app.py                            # UPDATED: folder picker, hero header, camera selectbox,
│                                     #          ↻ Restart stream, ingest progress, first-run screen.
├── pipeline/
│   ├── ingest.py                     # NEW: ingest_folder(abs_path) — multi-format chunk → LLM-classify
│   │                                 #      → embed → ChromaDB. Yields IngestProgress events.
│   ├── chunkers/                     # NEW (sub-package or single module — planner's call):
│   │   ├── pdf_chunker.py            # pypdf-based; per-page → 400-token chunks w/ 50-tok overlap.
│   │   ├── text_chunker.py           # txt/md; markdown-header-aware splits.
│   │   ├── json_chunker.py           # M2-schema fast-path + generic flatten.
│   │   └── docx_chunker.py           # python-docx paragraph concat.
│   ├── bucket_classifier.py          # NEW: one-shot Groq classifier; chunk → {family,medical,
│   │                                 #      daily_routine,preferences,social}.
│   ├── cue_resolver.py               # UPDATED: DEFAULT_CUE_CALIBRATION constant + per-cue merge.
│   ├── data_loader.py                # UPDATED: replace 3-persona allowlist with folder-existence checks.
│   ├── retrieval.py                  # UPDATED: rename arg semantically (persona_id → folder_slug).
│   ├── config.py                     # UPDATED: deprecate PERSONA_IDS (keep as eval-only constant).
│   └── (rest unchanged)
├── perception/
│   ├── mediapipe_pipeline.py         # UPDATED: CueStream gains is_healthy() + camera_index kwarg.
│   ├── config.py                     # UPDATED: WEBCAM_INDEX kept as default fallback only.
│   └── (rest unchanged)
├── data/
│   ├── aac_user_01/                  # NEW LAYOUT: per-folder fixture dir
│   │   ├── profile.json              # display_name, cue_calibration, condition, style
│   │   ├── memories.json             # M2-schema 25 docs (skips LLM classification)
│   │   └── eval_queries.json         # 20 labelled queries (Phase 4 only)
│   ├── aac_user_02/                  # same shape
│   ├── aac_user_03/                  # same shape
│   └── (legacy data/all_memories.json + data/profile_aac_user_0X.json migrated into per-folder layout)
├── chroma_db/
│   ├── aac_user_01/                  # eval fixture collections (untouched)
│   ├── aac_user_02/
│   ├── aac_user_03/
│   └── <user_chosen_slug>/           # created at runtime per bound folder
├── .streamlit/
│   ├── config.toml                   # UI-SPEC theme tokens (existing, kept).
│   └── folder_history.json           # NEW: persistence (gitignored).
└── tests/
    ├── test_ingest_pdf.py            # NEW: pypdf chunker on a tiny synthetic PDF
    ├── test_ingest_docx.py           # NEW
    ├── test_ingest_json_m2_schema.py # NEW: M2-schema fast-path bypass-classification proof
    ├── test_ingest_json_generic.py   # NEW
    ├── test_bucket_classifier.py     # NEW: mock Groq client, assert label is in BUCKETS
    ├── test_folder_history.py        # NEW: schema, slug-collision, capacity, atomic writes
    ├── test_cue_resolver_default.py  # NEW: per-cue merge w/ partial profile
    └── (existing perception + cuestream tests — kept)
```

### Concrete values the planner should embed in tasks

| Concept                            | Concrete value                                                       |
|------------------------------------|----------------------------------------------------------------------|
| Supported file types (v1)          | `.pdf .txt .md .json .docx`                                          |
| Skipped file types                 | `.rtf` (no parser); OCR'd PDFs (no pytesseract)                       |
| Chunk size                         | ~400 tokens                                                          |
| Chunk overlap                      | 50 tokens                                                            |
| LLM-classification call            | `pipeline/llm_client.py` Groq, primary model (`llama-3.1-8b-instant`); ~50 ms/chunk |
| Classification cache file          | `<folder>/.aac_index.json` (schema_version=1; sha256 per file; chunk_id → bucket) |
| Folder-history file                | `.streamlit/folder_history.json` (gitignored; root keys: `camera_index`, `last_opened_slug`, `folders[≤10]`) |
| Folder slug regex                  | `[a-z0-9_-]+` (lowercase ASCII; collisions auto-suffix `-2`, `-3`, …) |
| Camera enumeration probe range     | indices `[0..3]` (extend to 7 if needed)                             |
| Camera name preference             | `/FaceTime\|Built[-_ ]?in\|Internal/i` sorted first                  |
| Stream-health window               | 2 s (no frames within 2 s of `start()` ⇒ `is_healthy()` returns False) |
| Restart-stream thread-join timeout | 2 s                                                                  |
| Ingest progress phases             | "Reading {N} files…" → "Chunking…" → "Classifying buckets via Groq…" → "Embedding {M} chunks…" → "Persisting to ChromaDB…" |
| Existing locked values (unchanged) | FRAME_HZ=10, DEBOUNCE_MS=600, CUE_FRESHNESS_MS=2000, smile/nod/shake thresholds, BUCKETS order family→medical→daily_routine→preferences→social, latency thresholds 6000/8000 ms, CUE_LABELS={thumbs_up, head_nod_neg, smile, head_shake, neutral} |

### Build order (recommendation, not mandate)

The planner is free to wave-parallelise differently. This ordering reflects the dependency graph:

1. **Pre-task — protobuf fix** (BLOCKING per D-23). Resolve the local `import cv2` AttributeError by aligning `protobuf` / `mediapipe` / `opencv-python` versions in `requirements.txt`. Validate with `python -c "import cv2; print(cv2.__version__)"` and the existing `_check_no_cv_stack_loaded()` smoke. If unfixable, the demo automatically falls back to SIMULATED via the FOLD pattern — but the build target is LIVE-working.
2. **Migrate data fixtures to per-folder layout.** `data/aac_user_0{1,2,3}/profile.json + memories.json + eval_queries.json` (split from the current `all_memories.json` etc.). Eval harness (Phase 4) must still load by path.
3. **`pipeline/cue_resolver.py`** — add `DEFAULT_CUE_CALIBRATION` constant + per-cue merge. Tiny edit. Closes D-15..D-18.
4. **`pipeline/bucket_classifier.py`** — Groq one-shot chunk → bucket. 1 file + 1 test (mock Groq).
5. **`pipeline/chunkers/`** — pypdf, text/markdown, JSON (M2-fast-path + generic), python-docx. 4 files + 4 tests on synthetic inputs.
6. **`pipeline/ingest.py`** — orchestrate file walk → chunkers → classifier (or M2 fast-path) → embed → ChromaDB write + `.aac_index.json` cache. Yields `IngestProgress` events. Closes D-08..D-14.
7. **`pipeline/data_loader.py` + `pipeline/retrieval.py`** — replace 3-persona allowlist with folder-existence checks; rebind arg semantics. Closes D-09 internal-API change.
8. **`perception/mediapipe_pipeline.py`** — `CueStream` gains `is_healthy()` + `camera_index` kwarg. Closes D-20, D-21 (perception side).
9. **`app.py`** — folder picker block (D-02..D-07), hero header (D-03), first-run picker-only screen (D-06), camera selectbox + '↻ Restart stream' (D-19, D-20, D-22), ingest progress UI (D-12), `.streamlit/folder_history.json` reader/writer (D-05). Replace persona dropdown (D-01).
10. **Tests** — folder_history schema, ingest per file type, cue-resolver default merge, slug collision, classification cache hit on second open. Plus headless boot smoke (existing) + manual demo dry-run on May 5 (existing deferred Plan 02-05 Task 3, now extended with the new picker / camera flows).

Steps 4 / 5 are independent and can wave-parallelise. Steps 8 and 9 also independent.

### Test strategy

- Per-file-type ingest unit tests on synthetic inputs (no real PDF / DOCX in the repo).
- Bucket-classifier test mocks `pipeline.llm_client.complete(...)` and asserts the returned bucket is in `pipeline.config.BUCKETS`.
- `.aac_index.json` round-trip: write → re-open → only changed-hash files re-process.
- Folder-history schema + slug-collision tests are pure-Python.
- The Streamlit folder picker, camera selectbox, '↻ Restart stream' button, and hero header are exercised by manual demo dry-run on May 5 (extension of the deferred Plan 02-05 Task 3 walkthrough).
- Lazy-import discipline regression check stays green: `import perception` does NOT pull cv2/mediapipe.

### Streamlit threading caveats (carried + extended)

- `@st.cache_resource(_cue_stream)` keyed tuple grows: `(folder_slug, mode, camera_index)`. Switching any of the three invalidates the cache and starts a new thread; the old thread checks the stop flag and exits within 2 s.
- New: `_pending_camera_index` and `_pending_folder_slug` shadow keys for FOLD-style mid-rerun mutations (same pattern as `_pending_cue_mode`).

</specifics>

<deferred>
## Deferred Ideas (not in Phase 2)

- **OCR for image-only PDFs.** Would require pytesseract; out for v1, possibly Phase 3 polish or Phase 5 if a demo folder needs it.
- **Whisper-tiny audio capture (BON-04).** Phase 3.
- **BON-01 latency fallback / BON-02 candidate-selection embedding feedback / BON-03 iris/gaze.** Phase 3.
- **NLI faithfulness scorer in inspector / ablation toggles in UI.** Phase 4.
- **Settings panel to edit cue calibration in the UI.** Considered and rejected for v1 — folder-supplied `profile.json` + defaults is enough; in-UI editing is polish for after May 6.
- **LLM-infer cue calibration from folder corpus at ingest.** Considered and rejected — feels magical but introduces drift between folders, brittle for the demo.
- **Streamlit folder picker community component / Tkinter native dialog.** Considered and rejected — third-party-component ban; popup-on-server-host risk.
- **Persistence in OS user-config dir (`~/Library/Application Support/...`).** Considered and rejected for v1; project-local `.streamlit/folder_history.json` is enough. Could revisit if multi-machine demo becomes a thing.
- **Auto-restart on stall (no user action).** Considered and rejected — invisible to user, can mask deeper bugs. Manual '↻ Restart stream' is the v1 behaviour; auto-restart is a nice-to-have for after May 6.
- **Recursive folder walk depth-control UI.** Recursive is fine for v1; expose only if a real user pushes back.

</deferred>

---

*Phase: 02-multimodal-streamlit-demo*
*Context gathered: 2026-05-02 via /gsd-discuss-phase 2 (post-pivot replan; supersedes the 2026-05-01 pre-pivot context). 4 gray areas selected and discussed: Mixed-format ingest + bucketing, Folder picker UX + persistence, Cue calibration source for arbitrary folders, Camera selection + stream restart. Demo path: LIVE primary for May 6 (protobuf fix is a blocking pre-task per D-23). SIMULATED remains as runtime safety net.*
