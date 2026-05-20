---
status: testing
phase: 02-multimodal-streamlit-demo
source: [02-VERIFICATION.md]
started: 2026-05-02T05:32:39Z
updated: 2026-05-02T05:42:00Z
---

## Current Test

[UAT paused 2026-05-02T05:50Z — user requested a product-direction pivot
during Test 3 (drop the 3 hardcoded personas in favour of a folder-picker
product). Pivot conflicts with the CLAUDE.md "carry forward Milestone 2
baseline" hard rule and arrives 4 days before the May 6 in-class demo.
Awaiting owner decision before resuming or replanning. See
`## Gaps` and `feedback_product_is_folder_driven.md` (memory).]

## Tests

### 1. Webcam tile live within 5 s of page load (ROADMAP SC1, REQ UI-01)
expected: streamlit run app.py opens at localhost:8501 and the webcam tile is live within 5 s.
result: issue
reported: "It is stuck, also it is starting to use camera of my iphone. There is no refresh option, to make this delay free."
severity: major

### 2. Thumbs-up + head-shake flip the cue badge within 1 s (ROADMAP SC2, REQ CUE-01 + CUE-02)
expected: A thumbs-up in front of the camera flips a green badge `cue: thumbs_up` within 1 s; a head-shake flips it to `head_shake`.
result: blocked
blocked_by: prior-test
reason: "blocked - live mode broken, skip (depends on Test 1 — live cue stream is stuck per the iPhone camera + producer-hang report)"

### 3. Persona switch changes cue→constraint mapping in inspector (ROADMAP SC3, REQ UI-04)
expected: Switching the persona dropdown to Jamie changes the inspector "Cue constraint" line (different from Alex's profile).
result: scope_change_requested
reported: "I do not want spesific names prefeed, I am developing product that many user may use. SO what I want is in this way. There should be option to connect to a preticular folder in laptop which is named as name of the AAC user. That folder contains all kind of documents, in .pdf or .json or any file like we previourly discussed. And then when we connect. This chartbot should have access to all of the files in it and useing them responses should be generated along with the multumodal cue. THis should look like a production product not just a school project."
severity: major
classification: scope_change
note: |
  This response is NOT a Test 3 failure — the Alex→Jamie cue-constraint
  mapping path itself was never exercised. The user is rejecting the
  3-persona Milestone-2 baseline as a product surface and asking for a
  folder-picker product where each AAC user is a local folder. This
  conflicts with the CLAUDE.md hard rule "Carry forward the Milestone 2
  baseline ... 75 memory docs, 60 eval queries, and 3 profile JSONs
  unchanged." Pivot path needs an explicit owner decision (next
  milestone vs slip the demo vs staged delivery). Saved as a persistent
  feedback memory: feedback_product_is_folder_driven.md.

### 4. Submit + accept produces 3 candidates within 6 s and bumps bucket prior (ROADMAP SC4, REQ UI-04 + UI-05 + UI-06)
expected: Submitting "Want to watch a movie?" with thumbs-up renders 3 candidates in st.columns(3) within 6 s wall-clock; inspector shows top-3 evidence with bucket labels; clicking Accept on candidate-2 visibly bumps that bucket's prior in the bar chart on the next rerun.
result: [pending]

### 5. Live ↔ Simulated toggle works without restart (ROADMAP SC5, REQ UI-08)
expected: When both modes are available, flipping the radio toggle switches CueStream mode without restarting the app; cue badge keeps updating.
result: [pending]

### 6. Reset session wipes history + priors back to 1.0 (ROADMAP SC6, REQ UI-07)
expected: Clicking "Reset session" clears conversation history, resets all 5 bucket priors to 1.0, and clears any cue trajectory state. Issue-#6 regression: a query submitted then reset (without accepting) does not leak its `_last_query` into the next submitted query's history.
result: [pending]

### 7. Bar chart x-axis order is locked (REQ UI-06)
expected: Bucket-priors bar chart x-axis renders in fixed order family → medical → daily_routine → preferences → social — NOT alphabetised.
result: [pending]

### 8. Forced-exception path keeps prior candidates visible (REQ UI-04 robustness)
expected: When `respond()` raises (e.g. delete `chroma_db/` before launching), the red error banner appears with the UI-SPEC copy AND the previous candidates remain visible (last_response is not cleared).
result: [pending]

## Summary

total: 8
passed: 0
issues: 1
pending: 5
skipped: 0
blocked: 1
scope_change_requested: 1

## Gaps

- truth: "Webcam tile is live within 5 s of page load; OR Simulated fallback path activates with greyed-out toggle and yellow banner"
  status: failed
  reason: "User reported: It is stuck, also it is starting to use camera of my iphone. There is no refresh option, to make this delay free."
  severity: major
  test: 1
  artifacts: []
  missing: []
  sub_issues:
    - "Live cue stream appears stuck — page does not become responsive after camera open"
    - "cv2.VideoCapture(WEBCAM_INDEX=0) is selecting the iPhone Continuity Camera on macOS instead of the built-in FaceTime camera. WEBCAM_INDEX is not configurable from the UI; users cannot pick a device."
    - "No in-app retry / refresh / restart-stream control. When the live producer hangs there is no way to recover without killing and restarting the entire Streamlit process."

- truth: "Persona dropdown surfaces three named users (Alex / Maria / Jamie) carried forward from the Milestone 2 baseline"
  status: scope_change_requested
  reason: "User has rejected the 3-hardcoded-persona model as the product surface. They want a folder-picker product: the AAC user names a local folder; the chatbot ingests every file in it (.pdf, .json, plain text, etc.) at runtime and uses them for retrieval-augmented generation alongside the multimodal cue layer. The current 3-persona scaffold is acceptable as a baseline implementation but NOT as the shipped UX. Production polish bar applies."
  severity: major
  classification: scope_change
  test: 3
  conflicts_with:
    - "CLAUDE.md hard rule: 'Carry forward the Milestone 2 baseline ... 75 memory docs, 60 eval queries, and 3 profile JSONs unchanged.'"
    - "PROJECT.md persona definitions"
    - "ROADMAP.md Phase 2 success criterion 3 (Jamie persona switch)"
  affects_files:
    - "app.py (persona dropdown options + display labels)"
    - "data/profile_aac_user_0{1,2,3}.json (current source-of-truth for personas)"
    - "data/all_memories.json (75 hardcoded memory docs)"
    - "pipeline/config.py (PERSONA_IDS, persona display name map)"
    - "pipeline/orchestrator.py (per-persona priors, cue calibration loader)"
    - "perception/simulated_cue.py (PERSONA_IDS validator)"
    - "ChromaDB collection layout (./chroma_db/<persona_id>/ → ./chroma_db/<folder_name>/)"
  needs_decision_from_owner: true
  saved_to_memory: "feedback_product_is_folder_driven.md"
  artifacts: []
  missing:
    - "Folder-picker / folder-path input UI control on the Streamlit page"
    - "Multi-format ingest pipeline (PDF chunker, JSON loader, plain-text loader)"
    - "Runtime indexing path: chunks → embeddings → ChromaDB collection keyed by folder name"
    - "First-run onboarding for the folder-picker (empty-state, error states)"
    - "Persistence: remember last-used folder across sessions"
    - "Generic persona-display logic (folder name as display name, no hardcoded label dict)"
