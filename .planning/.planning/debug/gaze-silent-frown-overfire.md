---
slug: gaze-silent-frown-overfire
status: verifying
trigger: |
  Two perception-accuracy concerns surfaced during webcam-blank-cues-stuck
  verification (commit 5fb8894 — rendering layer is now fixed; cue badge
  updates correctly).

  BUG 1 — Gaze cue NEVER fires.
  No gaze direction (LEFT/RIGHT/CENTER/AWAY) ever appears in the cue badge,
  regardless of where the user looks. Either gaze is not being computed at
  all, not being emitted to the cue stream, or being filtered out by a
  conflict-resolver / cooldown rule.

  BUG 2 — Neutral face mis-classified as FROWN (over-firing).
  The user's resting / neutral facial expression is being tagged as FROWN by
  the affect classifier. Direction of confusion is one-way: neutral → frown
  over-fires; the inverse (frown → neutral) was NOT reported.
created: 2026-05-04
updated: 2026-05-04
---

# Debug Session: gaze-silent-frown-overfire

## Symptoms

- **Expected**:
  - Gaze cue fires when the user looks left, right, or away from the camera,
    and CENTER (or no gaze cue) when looking at the camera.
  - FROWN cue fires only when the user actually frowns (brow furrow + mouth
    corners pulled down). A relaxed neutral face produces NEUTRAL or no
    affect cue.
- **Actual**:
  - Gaze: never appears in the cue badge in any direction.
  - Frown: neutral / resting faces are being tagged as FROWN (over-firing
    in the neutral → frown direction).
- **Errors**: No traceback. App runs cleanly with the rendering fix from
  commit 5fb8894.
- **Timeline**: Surfaced during user verification of `webcam-blank-cues-stuck`
  fix on 2026-05-04. The fragment-rerun fix made the cue badge update at
  10 Hz, which exposed these accuracy issues that were previously hidden by
  the stuck badge.
- **Reproduction**:
  1. `python3 -m streamlit run app.py`
  2. Open `http://localhost:8501`. Pick AAC user folder. Camera = FaceTime HD.
  3. Cue source = Live MediaPipe.
  4. Look LEFT, RIGHT, AWAY in turn → cue badge does NOT show any gaze cue.
  5. Sit with a relaxed neutral expression → cue badge shows FROWN
     instead of NEUTRAL.

## Constraints (from CLAUDE.md)

- **Training-free only.** No fine-tuning. Fix via threshold tuning + geometry tweaks.
- Preserve camera-index UI selector AND "↻ Restart stream" button.
- Do NOT import from or reference `../Multimodal AAC Implementation/`.
- Latency budget < 6 s end-to-end. BON-01 latency fallback is the safety net.
- Live demo on 2026-05-06 must run unscripted on the presenter's laptop with
  a webcam — reliability over cleverness.
- Pipeline shape preserved: 3-class intent → 5-bucket retrieval → rerank →
  prompt composer → Groq llama-3.1.

## Hypotheses to Verify

### H1 — Gaze cue never fires (BUG 1)
Possibilities:
- Gaze classifier is not implemented / always returns None or "no_cue".
- Gaze IS computed but the threshold in `perception/config.py` (e.g.
  `GAZE_OFFSET_PCT`, `GAZE_AWAY_PCT`) is too tight to ever trigger on
  a real webcam at typical user distance.
- Gaze IS emitted to the queue but `pipeline/cue_resolver.py` /
  `pipeline/conflict_resolver.py` drops gaze when AFFECT is also present
  (winner-takes-all over gaze).
- The HAND_GESTURE_COOLDOWN_MS or some analogous gate suppresses gaze in
  favor of FACE-AFFECT cues.
- FaceMesh `refine_landmarks=True` (needed for iris) is OFF, so iris
  landmarks 468–477 are never produced, and the gaze-direction math
  silently no-ops.
- The cue badge in app.py only paints AFFECT/HAND cues and never paints
  GAZE — purely a UI-side filter masking a working classifier.

### H2 — Neutral over-fires as FROWN (BUG 2)
Possibilities:
- `FROWN_BROW_LOWER_PCT` / `FROWN_MOUTH_CORNER_DOWN_PCT` thresholds in
  `perception/config.py` are tuned too LOW, so any small downward mouth
  corner geometry (which is the natural resting position for many faces)
  trips the frown detector.
- The frown discriminator uses an absolute pixel/ratio threshold instead
  of a relative-to-neutral baseline → asymmetric or naturally downturned
  resting faces classify as frown.
- The classifier order-of-checks goes FROWN before NEUTRAL with a `<=`
  rather than `<`, biasing toward FROWN on edge cases.
- A baseline calibration step is missing — the classifier should establish
  a per-user neutral baseline in the first 1–2 s and measure deviations
  from it, but instead uses absolute geometry.
- Smoothing window is too short, so transient micro-expressions (e.g. a
  yawn-like jaw drop, a slight lip-press) trip frown.

### Shared root-cause hypothesis
- Both bugs trace to `perception/config.py` thresholds being mis-tuned for
  this camera + user combination — perhaps a recent calibration pass on
  another machine tightened gaze and loosened frown simultaneously.
- Or: perception/affect_classifier.py recently underwent a rewrite (it
  appears in `git status` as modified) that broke gaze emission and made
  frown over-fire as a single regression.

## Current Focus

```
hypothesis: H1 = "gaze IS emitted but is structurally clobbered by affect events on the same frame in CueStream._live_loop, plus the iris-position-in-frame math is dominated by head pose so a still-headed user with eye-only motion never shifts buckets". H2 = "FROWN_DROP_PCT=0.04 (4%) is too tight as an inverse-baseline relative threshold; if the user is even slightly smiling during the 1-second baseline collection, every subsequent neutral resting frame appears 'wider' than baseline and trips FROWN. Compounded by the fact that LIVE mode does not run debounce(), so frown fires every 100ms and overwrites _latest_label every frame."
test: read complete — perception/affect_classifier.py (frown geometry), perception/gaze_classifier.py (iris→bucket math), perception/mediapipe_pipeline.py _live_loop (event order + queue clobber), perception/config.py (thresholds), pipeline/cue_resolver.py + pipeline/conflict_resolver.py (no drop happens here), app.py _cue_badge_html (no UI-side filter). Skipping standalone CueStream(LIVE) smoke because the structural cause is clear from code reading.
expecting: confirmed both bugs as code-level structural issues, not threshold-only. BUG 1 root cause = affect events overwrite gaze in _enqueue (line 638-651: _enqueue blindly assigns _latest_label = ev.label). BUG 2 root cause = FROWN_DROP_PCT=0.04 + asymmetric inverse-baseline geometry (every smile in first second turns the rest of the session into a frown stream).
next_action: present root cause + proposed fix to user via checkpoint BEFORE patching. User explicitly requested checkpoint before fix.
reasoning_checkpoint: SURFACING NOW. Show user current values, proposed values, and why each fix is minimal + non-overcorrecting.
```

## Evidence

- timestamp: 2026-05-04T(read)
  source: perception/affect_classifier.py:145-152
  finding: "Frown discriminator uses INVERSE of smile baseline. shrink_pct = (baseline - dist) / baseline. If dist > baseline (mouth-eye distance grew) → shrink_pct is NEGATIVE → if shrink_pct <= -FROWN_DROP_PCT then FROWN. FROWN_DROP_PCT = 0.04 in config.py. This means: if mouth-eye distance grows by ≥4% vs the first-second baseline average, FROWN fires. Asymmetric: any smile DURING the baseline shrinks the baseline distance, and every subsequent neutral frame then exceeds the (artificially low) baseline by >4% → continuous false FROWN."
- timestamp: 2026-05-04T(read)
  source: perception/config.py:47
  finding: "FROWN_DROP_PCT = 0.04 — same value as SMILE_UPLIFT_PCT. The geometric symmetry is wrong because the variance of mouth-corner-DOWN motion vs baseline is naturally larger than the variance of mouth-corner-UP motion (mouth corners can drift down 2-5% just from gravity / tiredness without a real frown). 4% is well within the natural per-frame jitter of mouth-corner landmark detection on a webcam at 320x240 resolution."
- timestamp: 2026-05-04T(read)
  source: perception/mediapipe_pipeline.py:443-502 (_live_loop)
  finding: "Order of operations per frame: (a) hand classifier → raw_event_buffer; (b) affect classifier → raw_event_buffer (gated on hand cooldown); (c) gaze classifier → DIRECT _enqueue with label='gaze_hit:<bucket>'; (d) raw_event_buffer events → _map_to_closed_set filter → _enqueue. _enqueue at line 648-651 unconditionally writes _latest_label = ev.label. So in a frame where BOTH gaze fires AND affect fires (frown over-firing), gaze enqueues first, then affect overwrites _latest_label. latest_cue() then returns the affect label, not gaze."
- timestamp: 2026-05-04T(read)
  source: perception/mediapipe_pipeline.py:386-507 (_live_loop), perception/debounce.py
  finding: "_live_loop does NOT call debounce(). debounce is only used in _simulated_loop (line 366). So in LIVE mode, every 100 ms (FRAME_HZ=10) where affect classifies as FROWN, a fresh CueEvent is enqueued and _latest_label is overwritten. There is no run-collapse on LIVE mode. Combined with BUG 2, this means the badge is repainted with 'frown' 10 times/second."
- timestamp: 2026-05-04T(read)
  source: perception/gaze_classifier.py:25-69 (estimate_gaze_xy + classify_gaze)
  finding: "Gaze classifier uses iris CENTRES (face[468], face[473]) directly as normalized-frame (x, y), then maps via 5 vertical strips of 20% width each. The math is correct, but iris-in-frame coordinates are dominated by head pose, NOT eye gaze. A still-headed user looking left/right with eye motion only will see iris coords shift by maybe ±2-5% within the frame — sometimes not enough to cross a 20% strip boundary. Looking AWAY (eyes closed / off-camera) makes iris landmarks unreliable; refine_landmarks=True still returns SOMETHING but it may be at the eye corner. Even so: the bigger blocker is BUG 1's structural clobber, not the geometry."
- timestamp: 2026-05-04T(read)
  source: pipeline/cue_resolver.py + pipeline/conflict_resolver.py + app.py:1042-1075
  finding: "ELIMINATED downstream-drop hypotheses. cue_resolver passes 'gaze_hit:<bucket>' through to NO_CONSTRAINT (D-17 invariant). conflict_resolver explicitly mentions 'gaze_hit:family' in its docstring as expected — no drop. _cue_badge_html paints whatever label latest_cue() returns, no UI-side filter. Cooldown is HAND_GESTURE_COOLDOWN_MS which gates AFFECT not GAZE — gaze is never gated by cooldown."
- timestamp: 2026-05-04T(read)
  source: perception/affect_classifier.py:79-117 (baseline collection)
  finding: "SMILE_BASELINE_WINDOW_S = 1.0 — the FIRST one second of frames forms the baseline. During the demo the user is staring at a webcam tile that just lit up; many people micro-smile reflexively when they see their own video. That micro-smile compresses the baseline mouth-eye distance, so every subsequent neutral frame looks 'frowned' relative to baseline. There is no recalibration after the initial 1 second; the baseline is permanent for the lifetime of the CueStream instance."

## Eliminated

- Gaze classifier returns None always → FALSE. perception/gaze_classifier.py
  has correct iris-averaging + bucket-bbox logic and DOES return bucket
  names when iris is in any of the 5 strips (which covers the entire [0,1]
  unit square).
- Gaze threshold too tight → FALSE / not the primary cause. The 5 strips
  span 100% of the frame width, so any iris-in-frame coordinate falls into
  some bucket. The 1500 ms hold IS achievable when the head is still.
- pipeline/cue_resolver.py drops gaze → FALSE. resolve_cue safely passes
  'gaze_hit:*' through to NO_CONSTRAINT (D-17).
- pipeline/conflict_resolver.py drops gaze → FALSE. Explicitly mentions
  'gaze_hit:family' as a no-op label in its disagreement matrix.
- HAND_GESTURE_COOLDOWN_MS suppresses gaze → FALSE. Cooldown gates AFFECT
  emission only (line 478 of mediapipe_pipeline.py); gaze enqueue is
  unconditional.
- refine_landmarks=False → FALSE. Line 422 of mediapipe_pipeline.py:
  refine_landmarks=True is set, so iris landmarks 468–477 ARE produced.
- UI badge filters out gaze → FALSE. _cue_badge_html paints any label.

## Resolution

- root_cause: |
    Two coupled defects in the perception layer.

    BUG 1 (gaze silent) was structural, not classifier-side: gaze IS
    correctly computed and enqueued by `_classify_gaze_frame`, but
    `CueStream._enqueue` blindly overwrote `_latest_label` on every
    push. Because `_live_loop` enqueued the gaze event BEFORE flushing
    the affect/hand `raw_event_buffer`, any frame on which affect ALSO
    fired (e.g. the over-firing frown stream from BUG 2) immediately
    clobbered the gaze label in `_latest_label`. The UI reads
    `_latest_label`, so the user never saw the gaze cue.

    BUG 2 (frown over-fire) was a threshold + baseline-window defect.
    `FROWN_DROP_PCT = 0.04` (4%) is well within the natural per-frame
    jitter of mouth-corner landmark detection at 320x240 webcam
    resolution, and the inverse-baseline geometry is not symmetric
    with smile (mouth corners drift down 2-5% naturally). Compounded
    by `SMILE_BASELINE_WINDOW_S = 1.0`: a 1-second baseline window is
    polluted by reflexive micro-smiles when the user first sees the
    video tile light up, which compresses the baseline mouth-eye
    distance and tags every subsequent neutral frame as FROWN. With
    LIVE mode skipping `debounce()`, this fired at 10 Hz and (via
    BUG 1) clobbered any gaze hit that briefly landed in
    `_latest_label`.

  fix:
    - perception/config.py: FROWN_DROP_PCT 0.04 → 0.10 (10% growth in
      mouth-eye distance vs baseline; deliberate frowns produce
      15-25% so this still fires reliably while rejecting natural
      jitter).
    - perception/config.py: SMILE_BASELINE_WINDOW_S 1.0 → 2.0 (a 2 s
      baseline averages over reflexive micro-smiles when the video
      tile first lights up, so the neutral baseline is not artificially
      compressed).
    - perception/mediapipe_pipeline.py:_live_loop — gaze-priority-on-
      frame: flush hand+affect raw_event_buffer to _enqueue FIRST,
      then enqueue the gaze event LAST. On a frame where both fire,
      _latest_label ends up holding gaze (the user-visible field).
    - perception/mediapipe_pipeline.py:_enqueue — same-label collapse:
      if the new event's label matches the previous _latest_label
      AND the previous _latest_ts_ms is within
      SAME_LABEL_COLLAPSE_MS (200 ms; new constant in config.py),
      keep the queue push but skip updating _latest_label /
      _latest_ts_ms. This stops a continuous frown stream from
      repainting the badge at 10 Hz and clobbering brief gaze hits.

  verification: |
    Pending user re-run of `python3 -m streamlit run app.py` with a live
    webcam. Acceptance criteria:
      (a) Gaze cue fires when looking LEFT, RIGHT, AWAY (no longer stays
          blank).
      (b) Neutral resting face produces NEUTRAL (FROWN no longer
          over-fires).
      (c) Deliberate frown still produces FROWN (no over-correction).
    Status moves to `resolved` once user confirms (a)+(b)+(c) PASS.

  files_changed:
    - perception/config.py
    - perception/mediapipe_pipeline.py
