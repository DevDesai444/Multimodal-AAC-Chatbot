# Demo Video Beat Sheet — Multimodal AAC Chatbot

> CSE 635 Spring 2026 Project 4 — recording script for `outputs/demo_video.mp4`.
> Open this file on a second monitor (or print it) before pressing Record.
> The beat sheet is the **single source of truth** between takes.

## Recording target

- **Length**: 3–5 minutes (course spec). Aim for **~4 minutes total** (the
  8 segments below sum to exactly 240 s = 4:00).
- **Capture tool**: macOS QuickTime Screen Recording **or** OBS — narrator's
  choice. OBS is recommended because it natively handles webcam
  picture-in-picture; QuickTime needs a second app for the PiP tile.
- **Output path**: `outputs/demo_video.mp4` (export from QuickTime as MP4 in
  File → Export As → 1080p; OBS records MP4 directly).
- **Resolution**: 1080p (1920×1080). H.264. Expected file size: 30–100 MB.

## Pre-record gate

Before opening QuickTime / OBS, confirm:

1. `python scripts/preflight_demo.py` exits 0 (warnings on cv2/mediapipe are
   acceptable — SIMULATED-cue mode is the safe demo path).
2. All 10 boxes in `outputs/video_preflight_checklist.md` ticked.
3. Streamlit app already booted in a separate terminal — `streamlit run app.py`,
   first-run folder picker showing.

## The 8 beats — read while recording

| Time | Duration | Beat | What you say (narrator script) | What you do on screen |
|------|----------|------|--------------------------------|------------------------|
| 0:00 | 15s | **Title card + problem statement** | "This is a multimodal AAC chatbot for CSE 635 Project 4. AAC users have a fundamental problem: their generated voice sounds generic. Our system fixes that — training-free — by injecting personal evidence at runtime and reading the user's body language live." | Show title slide / overlay (project name, your name, course). Cut to the Streamlit folder-picker screen. |
| 0:15 | 30s | **Folder picker → bind → ingest** | "The product surface is folder-driven: any folder named after the AAC user, with profile.json plus memories or PDFs. Today I'll bind a sample folder — Alex Carter, ALS — and watch the ingest pipeline chunk, classify into 5 buckets, and embed into ChromaDB." | Click folder picker → select `data/aac_user_01` → click Bind. Wait for the ingest progress bar to fill (Plan 02-06 phased progress: chunk → classify → embed → done). |
| 0:45 | 30s | **Live cue detection** | "Now the multimodal layer. The webcam feed runs MediaPipe in the Python backend. As I give a thumbs-up, then a head-shake, then thumbs_down — watch the cue badge in the top-right flip in real time. The badges go through a debounce filter so a momentary blip doesn't fire." | Show the live webcam tile. Perform thumbs-up (green badge), pause, head-shake (red), pause, thumbs_down (red). Each badge transition should be visible in the recording. |
| 1:15 | 45s | **Partner query → 3 candidates → priors update → inspector** | "Partner asks 'Want to watch a movie?'. The intent router classifies as personal, retrieval pulls from 5 buckets — preferences leads — the cross-encoder reranks, and three candidate replies appear. I click the second one — see the bucket-prior bar update toward preferences, and the inspector below shows the top-3 retrieved evidence with bucket labels and intent chip." | Type "Want to watch a movie?" in the partner-input box → submit → wait <6 s → 3 candidates render. Click candidate 2 → priors bar animates → expand inspector → point at evidence rows + intent chip + latency chip. |
| 2:00 | 30s | **BON-01 latency fallback** | "Latency safety net: if generation exceeds 5 seconds, the system routes to a faster tier-2 model so end-to-end stays under the 6-second course budget. I'll trigger it artificially — a 7-second delay — and you'll see the yellow fallback badge appear, with the response still arriving in time." | Toggle the BON-01 debug switch (or set `STUB_GROQ_DELAY_MS=7000` in the sidebar) → resubmit query → yellow "fallback" badge appears → response renders. |
| 2:30 | 30s | **BON-03 gaze-based retrieval activation** | "Bonus 3: iris tracking. When the user looks at the Family region for over 1.5 seconds, the system treats it as a hard prior boost — bucket priors clamp to 2.0 for family. The next query retrieves family evidence even when the partner question has no keyword hint." | Look at the Family region of the UI for ≥1.5s → gaze-emitter badge fires → submit a generic query like "What's up?" → inspector shows family-bucket evidence dominating. |
| 3:00 | 30s | **BON-04 conflict resolution** | "Bonus 4: when the user's vocalisation and gestures disagree — head-shake plus the word 'yes' — the system surfaces a clarification candidate prepended to the normal three. The 'Did you mean…?' candidate has the opposite-leaning intent so the user can correct in one click." | Trigger a head-shake cue + simulated/typed "I said yes" → submit → first candidate is now a "Did you mean…?" clarifier with opposite intent → click it. |
| 3:30 | 30s | **Quick metrics overview + end card** | "From `outputs/phase3_results.json`: intent accuracy 90 percent, P-at-3 lifted from 28.9 to 67 percent, faithfulness on the NLI scorer 78 percent, P95 latency under the 6-second budget. Full ablations and 4 figures are in the paper. Thanks for watching." | Open `outputs/phase3_results.json` in the browser tab (or a code editor split-pane) → highlight the four numbers → cut to end card with the project title + email. |

## Recording tips

- **System audio MUTED** to avoid feedback loops with the microphone (the
  cue-event ding sound effect, if any, will not be recorded — fine).
- **Microphone ON** for narration. Test mic levels for 5 seconds before
  starting the real take.
- **Demo on a freshly-rebooted laptop** — closes hidden background apps that
  steal CPU and cause frame drops during the live cue beat.
- **Webcam picture-in-picture tile** — OBS handles this natively
  (Sources → Video Capture Device → resize and pin to a corner). With
  QuickTime, run a second QuickTime "Movie Recording" session showing the
  webcam feed and arrange both windows on screen — the screen recording
  captures both.
- **Single take is fine.** A 4-minute video edited from one take looks
  natural. Resist the urge to cut.

## If something goes wrong mid-take

- **Cue badge stuck on neutral** — click the `↻ Restart stream` button
  (Plan 02-08; CueStream `is_healthy()` watchdog).
- **Webcam grabbed by Continuity Camera mid-take** — use the camera
  selectbox in the sidebar to switch back to FaceTime HD Camera; the
  selectbox is sorted to surface built-in cameras first (Plan 02-09 +
  `perception/camera_enum.py`).
- **Generation hangs > 6 s** — BON-01 fallback should fire automatically;
  if it does not, the response arrives late but the demo continues. Note
  it in the narration and move on.
- **LIVE webcam mode fails entirely** — toggle to "Simulated cue log"
  (Plan 02-04 FOLD pattern). The cue stream feeds canned events on a
  ~1.5s cadence so the BON-03 + BON-04 beats still demonstrate.
- **Streamlit crashes** — `streamlit run app.py` restart is the nuclear
  option. Restart the take from beat 1 (folder picker is fast; the
  ChromaDB collection is already pre-warmed).

## Post-recording

1. Save / export to `outputs/demo_video.mp4` (1080p, H.264 MP4).
2. `ls -lh outputs/demo_video.mp4` → expect 30–100 MB.
3. Watch the file end-to-end at 1× speed before uploading; check the
   audio is intelligible and the cue badges (thumbs-up, head-shake,
   thumbs_down) are legible.
4. Sanity-check the metrics overview beat — all four numbers should
   be readable at 1080p without zooming.
5. Submit via the course portal per the course brief.

## Source-of-truth pointers

- Beats verbatim from `.planning/phases/05-paper-demo-video-slides-submission/05-CONTEXT.md`
  `<decisions>` Demo Video block (sections 0:00–0:15 through 3:30–4:00).
- Pre-record checklist: `outputs/video_preflight_checklist.md`.
- Hard rules (Continuity Camera, no fine-tuning, training-free): `CLAUDE.md`.
- Demo-version anchor `c70d7c0` is your rollback target if anything in
  the codebase regresses before recording.
