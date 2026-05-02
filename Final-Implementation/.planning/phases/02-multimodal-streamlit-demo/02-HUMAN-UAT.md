---
status: partial
phase: 02-multimodal-streamlit-demo
source: [02-VERIFICATION.md]
started: 2026-05-02T05:32:39Z
updated: 2026-05-02T05:32:39Z
---

## Current Test

[awaiting human testing — deferred to 2026-05-05 in-class dry-run window]

## Tests

### 1. Webcam tile live within 5 s of page load (ROADMAP SC1, REQ UI-01)
expected: streamlit run app.py opens at localhost:8501 and the webcam tile is live within 5 s.
result: [pending]

### 2. Thumbs-up + head-shake flip the cue badge within 1 s (ROADMAP SC2, REQ CUE-01 + CUE-02)
expected: A thumbs-up in front of the camera flips a green badge `cue: thumbs_up` within 1 s; a head-shake flips it to `head_shake`.
result: [pending]

### 3. Persona switch changes cue→constraint mapping in inspector (ROADMAP SC3, REQ UI-04)
expected: Switching the persona dropdown to Jamie changes the inspector "Cue constraint" line (different from Alex's profile).
result: [pending]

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
issues: 0
pending: 8
skipped: 0
blocked: 0

## Gaps
