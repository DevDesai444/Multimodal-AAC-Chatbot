# Phase 2: Multimodal Perception + Streamlit Demo — Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in `02-CONTEXT.md` — this log preserves the alternatives considered.

**Date:** 2026-05-02
**Phase:** 02-multimodal-streamlit-demo
**Areas discussed:** Mixed-format ingest + bucketing, Folder picker UX + persistence, Cue calibration source for arbitrary folders, Camera selection + stream restart
**Trigger:** Post-pivot replan after `/gsd-verify-work 2` Test 3 owner-rejection of the 3-hardcoded-persona scaffold (2026-05-02). Pre-pivot 02-CONTEXT.md (2026-05-01) superseded.

---

## Pre-discussion: how to handle existing pre-pivot CONTEXT.md

| Option | Description | Selected |
|--------|-------------|----------|
| Update it (Recommended) | Rewrite 02-CONTEXT.md around the folder-driven product. Keep CUE-* decisions. Replace persona-binding/data-layer/UI decisions. Add new gray areas. | ✓ |
| View it | Read the current pre-pivot 02-CONTEXT.md back first, then come back and decide. | |
| Skip | Don't touch 02-CONTEXT.md — exit this command. | |

**User's choice:** Update it.
**Notes:** STATE.md "Recommended sequence" step 2 had already telegraphed this; confirmed in-band.

---

## Gray-area selection (multiSelect)

| Option | Description | Selected |
|--------|-------------|----------|
| Folder picker UX + persistence | How does the user point the app at their folder; first-run; last-used folder persistence; switching state. | ✓ |
| Mixed-format ingest + bucketing | How does an unstructured folder map onto the locked 5-bucket retrieval shape; file types; chunking; idempotency. | ✓ |
| Cue-calibration source for arbitrary folders | profile.json optional? defaults? LLM-infer? settings UI? | ✓ |
| Camera selection + stream restart | Test 1 closure: iPhone Continuity Camera bug + producer hang with no recovery. | ✓ |

**User's choice:** All four.
**Notes:** Order of discussion: ingest first (load-bearing), then picker (UX layer), then calibration (smaller decision), then perception (camera).

---

## Area 1 — Mixed-format ingest + bucketing

### Q1.1: Bucketing strategy for an unstructured folder

| Option | Description | Selected |
|--------|-------------|----------|
| LLM-classify each chunk at ingest (Recommended) | One-shot Groq call per chunk → one of {family, medical, daily_routine, preferences, social}. Preserves the locked 5-bucket pipeline shape with 0 changes; cache classifications in `.aac_index.json`. ~4 s ingest cost (one-time). | ✓ |
| Schema-compliant memories.json + supplemental | M2-schema bypass for known fixtures; LLM-classify the rest. | |
| Flatten to one 'memory' bucket | Drops the 5-bucket distinction at the data layer. Breaks bucket-prior chart, MEM-04 keyword-hint pre-filter, eval delta vs M2. | |
| Folder-substructure bucketing | Subfolders become buckets (`family/`, `medical/`, etc.). Imposes structure on the user; rejected as inconsistent with the production-polish bar. | |

**User's choice:** LLM-classify each chunk at ingest.
**Notes:** Decision D-08. M2-schema fast-path adopted as a sub-rule (D-10 JSON branch a) because it's free and keeps eval fixtures zero-cost.

### Q1.2: Supported file types in v1 (multiSelect)

| Option | Description | Selected |
|--------|-------------|----------|
| PDF (.pdf) (Recommended) | pypdf or pdfplumber; per-page extract; ~400-token chunks w/ 50 overlap; no OCR for v1. | ✓ |
| Plain text + markdown (.txt, .md) (Recommended) | Direct read; markdown-header-aware splits. | ✓ |
| JSON (.json) (Recommended) | M2-fast-path + generic flatten. | ✓ |
| DOCX / RTF (.docx, .rtf) | python-docx for .docx; skip RTF. | ✓ |

**User's choice:** All four (RTF still skipped per the option description).
**Notes:** Decision D-10. OCR remains deferred.

### Q1.3: Ingest progress + caching strategy

| Option | Description | Selected |
|--------|-------------|----------|
| Progress bar + cached index (Recommended) | `st.progress(...)` with phases; `.aac_index.json` per-file content-hash cache so re-opens are free. | ✓ |
| Spinner only, no caching | Single `st.spinner(...)` blocks the page; re-ingest every open. | |
| Background thread + non-blocking UI | `@st.cache_resource` thread; risks Streamlit no-widget-state-mutation-from-thread bugs. | |

**User's choice:** Progress bar + cached index.
**Notes:** Decisions D-12, D-13. Phased progress reads "Reading {N} files… → Chunking… → Classifying… → Embedding… → Persisting…".

### Q1.4: ChromaDB collection layout

| Option | Description | Selected |
|--------|-------------|----------|
| Per-folder collection root (Recommended) | `./chroma_db/<folder_slug>/` with one PersistentClient + 5 collections (mirrors Phase 1 layout). | ✓ |
| Index in user's folder | `<user_folder>/.aac_chroma/` — embeddings travel with the folder. | |
| Single shared collection w/ metadata filter | One ChromaDB; queries filter by `folder_slug` metadata. | |

**User's choice:** Per-folder collection root.
**Notes:** Decision D-11. Eval fixtures keep `./chroma_db/aac_user_0{1,2,3}/` untouched.

---

## Area 2 — Folder picker UX + persistence

### Q2.1: How does the user point the app at their folder?

| Option | Description | Selected |
|--------|-------------|----------|
| Path text input + Recent folders dropdown (Recommended) | `st.text_input` + `st.selectbox` of last N folders + 'Open folder' button. Pure Streamlit; no third-party deps. | ✓ |
| Tkinter native folder dialog | Server-side `askdirectory()`; works on the demo laptop but breaks if served remotely. | |
| Drag-drop a `.folder-link` shortcut | Custom Streamlit component; banned by Plan 02-05's zero-component rule. | |
| Streamlit-folder-picker community component | Reintroduces the third-party-component ban. | |

**User's choice:** Path text input + Recent folders dropdown.
**Notes:** Decision D-02. Maintains zero third-party Streamlit components.

### Q2.2: Layout — where does the picker live, and how does it replace the persona dropdown?

| Option | Description | Selected |
|--------|-------------|----------|
| Replace persona dropdown in-place (Recommended) | Picker replaces the `st.selectbox("Persona", ...)` block at the top of the left column. | (superseded by user free-text) |
| Two-step onboarding screen | First run shows ONLY the picker centered; demo layout appears post-bind. | |
| Sidebar picker | Move into `st.sidebar`. | |
| **Free-text (Other):** "I dont what persona dropdown, The folders name will be the name of person. Then if we want to change the person, we will select another folder, that that persons name should appear. It should look like it is in changeing persona in real time." | User explicitly rejected the dropdown concept; folder name == person name; switching folders = real-time persona change. | ✓ |

**User's choice:** No persona dropdown at all. Folder name = person name; bound folder's display name shown as a hero header; selecting a different folder swaps everything (display name, ChromaDB collection, cue calibration, priors, history) in one rerun.
**Notes:** Decisions D-01, D-03. Combined with D-06 (first-run picker-only screen), the result is: first-run shows picker-only; once bound, hero header + full demo layout; 'Switch folder' button next to the hero header re-expands the picker. This is the most opinionated decision in the discussion — it's the post-pivot product surface in one sentence.

### Q2.3: Persistence — where does Recent folders live?

| Option | Description | Selected |
|--------|-------------|----------|
| `.streamlit/folder_history.json` (Recommended) | Project-local; cap 10 entries; auto-restore last-opened. | ✓ |
| OS user-config dir | `~/Library/Application Support/aac-chatbot/folder_history.json` via platformdirs. | |
| No persistence — fresh every launch | Violates the production-polish bar in PROJECT.md. | |

**User's choice:** `.streamlit/folder_history.json`.
**Notes:** Decision D-05. Camera index also lives at the root of this file (per-machine, see D-22).

### Q2.4: First-run / empty-state behaviour

| Option | Description | Selected |
|--------|-------------|----------|
| Picker-only screen until bound (Recommended) | Centered picker w/ headline "Pick a folder named after the person you're assisting" + explainer line. Submit form / webcam tile / inspector hidden until bound. | ✓ |
| Greyed-out demo with banner | Full layout renders but disabled w/ a banner "Pick a folder to start." | |
| Pre-bind the eval fixture aac_user_01 | Auto-bind so demo never shows empty state — but contradicts the "Pick a folder" product story. | |

**User's choice:** Picker-only screen until bound.
**Notes:** Decision D-06.

### Q2.5: Validation + slug-collision policy

| Option | Description | Selected |
|--------|-------------|----------|
| Strict + auto-suffix (Recommended) | Path must exist + be a directory; folder must have ≥1 supported file; slug collisions auto-`-2`/`-3`. | ✓ |
| Lenient — bind even an empty folder | Show empty-state on every query; brittle. | |
| Prompt on slug collision | Extra ceremony 95% of users will never need. | |

**User's choice:** Strict + auto-suffix.
**Notes:** Decisions D-04, D-07.

---

## Area 3 — Cue calibration source for arbitrary folders

### Q3.1: Where does cue calibration come from?

| Option | Description | Selected |
|--------|-------------|----------|
| Default + optional profile.json override (Recommended) | Sensible default in code; folder profile.json overrides per-cue. Eval fixtures already carry calibration. | ✓ |
| Require profile.json in every folder | Forces awareness; contradicts the "just point at any folder" product story. | |
| LLM-infer from documents at ingest | Magical but introduces drift across folders; brittle. | |
| Settings panel to edit per folder | Nobody fills it in; falls back to defaults in practice. | |

**User's choice:** Default + optional profile.json override.
**Notes:** Decisions D-15, D-16.

### Q3.2: Where exactly does the default live, and how strict is the merge?

| Option | Description | Selected |
|--------|-------------|----------|
| Defaults in `pipeline/cue_resolver.py` module constant (Recommended for location) | `DEFAULT_CUE_CALIBRATION` constant; one-line resolver edit. | (inferred locked — see notes) |
| `data/default_profile.json` at the data layer | Tunable without code edit; one more file to ship. | |
| Strict per-cue merge (Recommended for merge logic) | Each cue independently picks (folder value if present) else (default). | ✓ |

**User's choice:** Strict per-cue merge.
**Notes:** Decision D-16 (merge). Location inferred to be the `pipeline/cue_resolver.py` module constant per the recommendation that wasn't explicitly contested — locked as D-15 in CONTEXT. If the planner pushes back, the alternative (data layer file) is a one-edit move.

### Q3.3: Folder display name + profile.json schema

| Option | Description | Selected |
|--------|-------------|----------|
| Folder basename as display name; profile.json optional (Recommended) | `profile.display_name` if present (fixtures keep "Alex Carter" etc.); else titlecased basename. Schema: all optional. | ✓ |
| Always show folder basename literally | Looks unfinished; eval fixtures lose their nice names. | |
| Force-name via Settings UI on first bind | Conflicts with the "folder name = person name" principle. | |

**User's choice:** Folder basename as display name; profile.json optional.
**Notes:** Decision D-17. Schema keys: `display_name?`, `cue_calibration?`, `condition?`, `style?` — all optional.

---

## Area 4 — Camera selection + stream restart

### Q4.1: Camera selection control

| Option | Description | Selected |
|--------|-------------|----------|
| Enumerated selectbox + index fallback (Recommended) | Probe `cv2.VideoCapture(i)` for `i in [0..3]`; render selectbox of detected cameras with friendly names; numeric fallback if zero work; sort built-in / FaceTime first. | ✓ |
| Numeric index input only | Dead simple but doesn't solve the iPhone Continuity surprise. | |
| Auto-prefer built-in only, no UI | No escape hatch; opaque to the user. | |

**User's choice:** Enumerated selectbox + index fallback.
**Notes:** Decision D-19. Closes Test 1 sub-issue 2 (iPhone Continuity Camera silently picked).

### Q4.2: Stream restart / recovery control

| Option | Description | Selected |
|--------|-------------|----------|
| Always-visible '↻ Restart stream' + producer health flag (Recommended) | Button next to cue badge; `CueStream.is_healthy()` drives auto yellow banner if no frame in >2 s. | ✓ |
| Restart on camera change only | Doesn't handle a hung producer with the camera fine. | |
| Auto-restart on stall, no UI | Invisible; can mask deeper bugs. | |

**User's choice:** Always-visible '↻ Restart stream' + producer health flag.
**Notes:** Decisions D-20, D-21. Closes Test 1 sub-issue 3 (no in-app retry / refresh / restart).

### Q4.3: Demo path policy for May 6

| Option | Description | Selected |
|--------|-------------|----------|
| SIMULATED is primary; LIVE is best-effort (Recommended) | Skip the protobuf rabbit hole; SIMULATED demonstrates cue→response wiring deterministically. | |
| Fix protobuf first, LIVE is primary | Block on resolving the cv2/protobuf mismatch; LIVE on May 6. Higher demo-day risk. | ✓ |
| Show both modes back-to-back in the demo video | Record both for May 3; in-class sticks to whichever works. | |

**User's choice:** Fix protobuf first, LIVE is primary.
**Notes:** Decision D-23. Replan adds a blocking pre-task. SIMULATED stays as the automatic runtime safety net via the existing FOLD pattern + yellow banner.

### Q4.4: Camera-index persistence

| Option | Description | Selected |
|--------|-------------|----------|
| Persist in `.streamlit/folder_history.json` globally (Recommended) | Per-machine, not per-folder. Survives folder switches AND restarts. | ✓ |
| Per-folder camera index | Forces re-pick on every folder switch; nobody changes camera per persona. | |
| Session-only — reset every launch | Violates Test 1's spirit. | |

**User's choice:** Persist in `.streamlit/folder_history.json` globally.
**Notes:** Decision D-22. Stored at the root of the file alongside `last_opened_slug`.

---

## Final check — anything else?

| Option | Description | Selected |
|--------|-------------|----------|
| I'm ready for context | Write 02-CONTEXT.md + DISCUSSION-LOG.md, commit. | ✓ |
| Explore more gray areas | Surface 2–4 additional gray areas (existing-test rebinding, folder-history schema migration, demo-day deferred Task-3 closure, eval-fixture pre-binding, profile.json schema versioning). | |
| Revisit a closed area | Go back into one of the four. | |

**User's choice:** I'm ready for context.
**Notes:** Discussion closed cleanly. Five candidate gray areas were surfaced as further-discussion options but the user judged the four covered enough for the planner to proceed.

---

## Claude's Discretion

- Hero "AAC user: …" header typography (mid-sized, bigger than inspector subheadings, smaller than page title).
- Slug regex precise form — lowercase ASCII, no spaces, `-`/`_` allowed.
- Chunker tunables (400 tokens / 50 overlap) — adjust if MiniLM embed quality degrades.
- File-walking depth (recursive vs single-level) — recursive is fine for v1.
- Camera enumeration upper bound (probe `[0..3]`, extend to `[0..7]` if a real machine has more devices).
- Lazy-load policy for the bucket-classifier Groq client (already lazy via `pipeline/llm_client.py`).
- Default `DEFAULT_CUE_CALIBRATION` location (module constant in `cue_resolver.py` was inferred from the location-recommendation; planner may move to a data-layer file if cleaner).
- Whether to ship a single `pipeline/chunkers.py` module or a `pipeline/chunkers/` sub-package.

---

## Deferred Ideas

(Mirror of `02-CONTEXT.md` `<deferred>`. Listed here so the audit trail is self-contained.)

- OCR for image-only PDFs (Phase 3 polish or beyond).
- Whisper-tiny audio capture (BON-04, Phase 3).
- BON-01 latency fallback / BON-02 candidate-selection feedback / BON-03 iris/gaze (Phase 3).
- NLI faithfulness scorer in inspector / ablation toggles in UI (Phase 4).
- Settings panel to edit cue calibration in the UI (post-May-6 polish).
- LLM-infer cue calibration from folder corpus (rejected — drift risk).
- Streamlit folder-picker community component / Tkinter native dialog (rejected — third-party-component ban; popup-on-server-host risk).
- Persistence in OS user-config dir (rejected for v1).
- Auto-restart on stall (rejected for v1 — invisible to user).
- Recursive folder walk depth-control UI (recursive is fine for v1).

---

*Discussion log generated: 2026-05-02 via /gsd-discuss-phase 2 (post-pivot replan).*
