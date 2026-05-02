"""Multimodal AAC Demo - Streamlit shell.

Implements UI-01 (persona dropdown), UI-02 (webcam tile + cue badge),
UI-03 (mode toggle), UI-08 (env-only secrets). Plan 02-05 layers in
UI-04, UI-05, UI-06, UI-07 (partner input, candidates, inspector,
reset).

Sources of truth:
    .planning/phases/02-multimodal-streamlit-demo/02-UI-SPEC.md
    .planning/phases/02-multimodal-streamlit-demo/02-CONTEXT.md
    .planning/phases/02-multimodal-streamlit-demo/02-PATTERNS.md

Hard rules:
    - No third-party Streamlit components (UI-SPEC Registry Safety).
    - GROQ_API_KEY is read from os.environ; never hard-coded.
    - The folder ../Multimodal AAC Implementation/ is OUT OF SCOPE.
    - No fine-tuning, no audio capture, no iris (Phase 3 BONUS).
    - Never mutate a widget-bound session_state key AFTER the widget
      has rendered on the same pass (issue #1 / #4 fix). Use the
      _pending_cue_mode key instead and fold it BEFORE the radio.
"""
from __future__ import annotations

import logging
import os
from typing import Optional

import streamlit as st

from pipeline import respond
from pipeline import config as pl_config
from pipeline.config import PERSONA_IDS
from pipeline.orchestrator import accept_feedback, reset_priors, snapshot_priors
from perception import CueStream
from perception import config as p_config

_logger = logging.getLogger("app")

# ---------- page config (must run before any st.* widget call) ----------
st.set_page_config(page_title="Multimodal AAC Demo", layout="wide")

# ---------- _pending_cue_mode FOLD (must run BEFORE the radio renders) ----------
# When the cache_resource factory catches the LIVE-mode RuntimeError
# it cannot write st.session_state["cue_mode"] directly because the
# radio with key="cue_mode" has already (or will shortly) render on
# the same pass. Instead the factory writes _pending_cue_mode and
# triggers a rerun. On the next pass we fold the pending value into
# the real key here, BEFORE any widget instantiation. This is the ONLY
# legal mutation path for st.session_state["cue_mode"] in this file.
if "_pending_cue_mode" in st.session_state:
    st.session_state["cue_mode"] = st.session_state.pop("_pending_cue_mode")

# ---------- one-shot CSS injection ----------
_CSS = """
<style>
/* Cue freshness pill */
.cue-pill {
  display: inline-block;
  padding: 6px 12px;
  border-radius: 999px;
  font-family: 'Roboto Mono', monospace;
  font-size: 13px;
  font-weight: 400;
  line-height: 1.4;
}
.cue-live    { background: #16A34A; color: #FFFFFF; }
.cue-stale   { background: #9CA3AF; color: #FFFFFF; }
.cue-missing { background: #F3F4F6; color: #6B7280; }
/* Webcam tile container */
.webcam-frame {
  border-radius: 8px;
  background: #F5F7FA;
  padding: 8px;
}
/* Persona-switch caption */
.persona-caption {
  font-size: 14px;
  font-weight: 600;
  color: #6B7280;
  margin-top: 4px;
}
/* Banner shapes (warning + error) - Streamlit's st.error / st.warning
   already render with the right palette via .streamlit/config.toml,
   so no override needed here. */
</style>
"""
st.markdown(_CSS, unsafe_allow_html=True)

# ---------- session state defaults (UI-SPEC State Contracts) ----------
_DEFAULTS = {
    "persona_id": PERSONA_IDS[0],          # 'aac_user_01' = Alex
    "history": [],
    "cue_mode": "Live MediaPipe",
    "live_loop_run": True,
    "last_response": None,
    "last_cue_label": None,
    "last_cue_age_s": None,
}
for _k, _v in _DEFAULTS.items():
    st.session_state.setdefault(_k, _v)

_PERSONA_LABELS = {
    "aac_user_01": "Alex (ALS)",
    "aac_user_02": "Maria (CP)",
    "aac_user_03": "Jamie (ASD)",
}


def _persona_label(pid: str) -> str:
    """Return the UI-facing label for a persona_id (UI-SPEC Copywriting)."""
    return _PERSONA_LABELS.get(pid, pid)


# ---------- shared session reset helper ----------
# Plan 02-05 will amend this helper to also clear _last_query (issue #6).
# Keep the signature stable so the amendment is a single-line addition.
def _reset_session(state) -> None:
    """Clear conversation history, last response, and last cue.

    Does NOT touch persona_id (the caller decides whether to keep
    or change it) and does NOT touch _live_unavailable (set by the
    cache_resource factory - only cleared when LIVE actually
    recovers, which is a manual restart in this build).

    Plan 02-05 amendment (closed): the helper now also clears the
    cached `_last_query` key so the Reset button cannot leave a stale
    partner query attached to the next history append (issue #6 fix).
    The signature `(state)` stays stable.
    """
    state["history"] = []
    state["last_response"] = None
    state["last_cue_label"] = None
    state["last_cue_age_s"] = None
    state.pop("_last_query", None)  # added by Plan 02-05 (issue #6)


# ---------- CueStream cache ----------
@st.cache_resource(show_spinner=False)
def _cue_stream(persona_id: str, mode: str) -> Optional[CueStream]:
    """Build (or fetch from cache) a CueStream for the given (persona, mode).

    Cache is keyed by the function arguments; persona / mode change
    invalidates the entry. The previous instance's stop() runs in
    the eviction path (Streamlit's cache_resource will call
    __del__ / .close on eviction). We expose .stop() so the
    explicit teardown can also be triggered if needed.

    On LIVE-mode RuntimeError (cv2/mediapipe missing OR camera
    cannot open):
        1. Set st.session_state["_live_unavailable"] = reason.
        2. Set st.session_state["_pending_cue_mode"] = "Simulated cue log".
        3. Trigger st.rerun() so the next pass folds the pending key
           into cue_mode BEFORE any widget renders.
        4. Return None (this pass) - the caller renders the warning
           banner; on the next pass cue_mode will already be
           "Simulated cue log" and a fresh SIMULATED CueStream will
           be built.

    NOTE: This is the ONLY function in this file that may write
    st.session_state["_pending_cue_mode"]. Any other write path is a
    contract violation.
    """
    try:
        cs_mode = "LIVE" if mode == "Live MediaPipe" else "SIMULATED"
        cs = CueStream(mode=cs_mode, persona_id=persona_id)
        cs.start()
        return cs
    except RuntimeError as e:
        reason = str(e)
        _logger.warning("CueStream LIVE unavailable: %s", reason)
        # Stash a non-widget key + flag, then rerun so the FOLD at the
        # top of the script (before the radio) sets cue_mode safely.
        st.session_state["_live_unavailable"] = reason
        st.session_state["_pending_cue_mode"] = "Simulated cue log"
        st.rerun()
        return None  # unreachable, but pleases the type checker


# ---------- top banner: missing GROQ_API_KEY (UI-08) ----------
def _render_groq_banner() -> None:
    """Render the destructive banner if GROQ_API_KEY is unset.

    Per UI-SPEC: the banner does NOT block the partner-input form (the
    form is still visible - submit just will not reach the LLM; that
    wiring is Plan 02-05's problem).
    """
    if not os.environ.get("GROQ_API_KEY"):
        st.error(
            "GROQ_API_KEY is not set in your environment. Generation will "
            "return placeholder text. Add it to .env and restart the app."
        )


# ---------- left column: persona, webcam, cue badge, mode, reset ----------
def _render_left(left) -> None:
    """Render persona dropdown, webcam tile, cue badge, mode toggle, reset."""
    with left:
        st.subheader("Persona")
        # Detect persona switch - if the dropdown's selection differs from the
        # cached value used to build the CueStream, we treat that as a switch
        # and reset the conversational/prior state. Streamlit's cache_resource
        # already invalidates the CueStream cache when persona_id changes.
        prev_persona = st.session_state.get("_active_persona_id")
        persona_id = st.selectbox("Persona",
            PERSONA_IDS,
            format_func=_persona_label,
            key="persona_id",
            placeholder="Select an AAC user...",
            label_visibility="collapsed",
        )
        if prev_persona is not None and prev_persona != persona_id:
            # Persona switched: reset priors + history + cached cue state.
            reset_priors(persona_id)
            _reset_session(st.session_state)
        st.session_state["_active_persona_id"] = persona_id

        st.markdown(
            "<div class='persona-caption'>Switching personas resets conversation history and bucket priors.</div>",
            unsafe_allow_html=True,
        )

        st.write("")  # md spacing

        # Webcam tile - fetch CueStream FIRST (may rerun via factory).
        st.subheader("Webcam")
        cs = _cue_stream(persona_id, st.session_state["cue_mode"])
        # cs is None only if the factory just rerun'd (unreachable on
        # this pass) OR if both LIVE and SIMULATED somehow failed.
        # In the unreachable case we render an empty webcam tile and
        # a missing-cue badge.

        frame_slot = st.empty()
        cue_slot = st.empty()
        _render_webcam_tile(cs, frame_slot, cue_slot)

        # MediaPipe-unavailable banner (yellow / warning) - render
        # BELOW the webcam tile so the user sees the placeholder
        # graphic AND the explanation together.
        reason = st.session_state.get("_live_unavailable")
        if reason:
            # Truncate the long RuntimeError to a friendly suffix.
            short = reason.split(":", 1)[-1].strip() if ":" in reason else reason
            st.warning(
                f"Live MediaPipe is unavailable on this machine ({short}). "
                "Falling back to Simulated cue log mode."
            )

        st.write("")

        # Mode toggle (UI-03). When Live is unavailable, disable the
        # ENTIRE radio (whole-widget disable - UI-SPEC line 205 fix).
        mode_options = ["Live MediaPipe", "Simulated cue log"]
        live_disabled = "_live_unavailable" in st.session_state
        st.radio("Cue source",
            mode_options,
            horizontal=True,
            key="cue_mode",
            disabled=live_disabled,
            help=(
                "Live MediaPipe is currently unavailable on this machine "
                "(see warning above). Restart with cv2 + mediapipe + a "
                "working camera to re-enable."
            ) if live_disabled else None,
        )
        # NOTE: do NOT mutate st.session_state["cue_mode"] here. The
        # _pending_cue_mode FOLD at the top of the script is the
        # only place that key may be programmatically written.

        st.write("")

        # Reset session button (UI-07). The handler invokes the
        # shared _reset_session helper so Plan 02-05 can extend it
        # with a single-line addition (clear _last_query).
        if st.button("Reset session", type="secondary", key="reset_btn"):
            reset_priors(st.session_state["persona_id"])
            _reset_session(st.session_state)
            st.toast("Session reset.", icon="✓")
            st.rerun()


def _render_webcam_tile(cs: Optional[CueStream], frame_slot, cue_slot) -> None:
    """One-shot render of webcam frame + cue badge.

    Plan A polling: the frame is read once per Streamlit rerun. A
    production live loop with a sub-second polling cadence would
    require st_autorefresh or threading inside the script body,
    which Streamlit explicitly discourages. The per-rerun read is
    sufficient for the demo (the user's interactions with widgets
    already trigger reruns at human cadence).

    Order matters (issue #2 fix):
        1. read latest_cue + has_fired,
        2. compute badge HTML,
        3. write last_cue_label / last_cue_age_s into session_state,
        4. emit the badge.
    """
    # Frame
    if cs is not None and cs.mode == "LIVE":
        frame = cs.latest_frame_rgb()
        if frame is not None:
            frame_slot.image(
                frame,
                channels="RGB",
                caption="Webcam (live)",
                width=p_config.WEBCAM_FRAME_W,
            )
        else:
            frame_slot.markdown(
                f"<div class='webcam-frame' style='width:{p_config.WEBCAM_FRAME_W}px;"
                f"height:{p_config.WEBCAM_FRAME_H}px;display:flex;"
                f"align-items:center;justify-content:center;color:#6B7280;'>"
                "Starting webcam...</div>",
                unsafe_allow_html=True,
            )
    else:
        frame_slot.markdown(
            f"<div class='webcam-frame' style='width:{p_config.WEBCAM_FRAME_W}px;"
            f"height:{p_config.WEBCAM_FRAME_H}px;display:flex;"
            f"align-items:center;justify-content:center;color:#6B7280;'>"
            "Simulated mode - no live preview</div>",
            unsafe_allow_html=True,
        )

    # Cue badge - IMPORTANT: compute the HTML BEFORE writing
    # last_cue_label / last_cue_age_s into session_state. The badge
    # uses cs.has_fired() (NOT a session_state lookup) to detect the
    # never-fired state, so the order is: (a) read latest_cue +
    # has_fired, (b) compute HTML, (c) write session_state, (d) emit.
    if cs is not None:
        label, age_s = cs.latest_cue()
        ever_fired = cs.has_fired()
    else:
        label, age_s, ever_fired = "neutral", 0.0, False

    badge_html = _cue_badge_html(cs, label, age_s, ever_fired)
    st.session_state["last_cue_label"] = label
    st.session_state["last_cue_age_s"] = age_s
    cue_slot.markdown(badge_html, unsafe_allow_html=True)


def _cue_badge_html(
    cs: Optional[CueStream],
    label: str,
    age_s: float,
    ever_fired: bool,
) -> str:
    """Pick token + copy per UI-SPEC cue-freshness contract.

    Three states (UI-SPEC Color -> cue freshness):
        - missing : CueStream is None OR has_fired() is False.
                    Copy: "cue: - (waiting)" on a grey/neutral pill.
        - stale   : has_fired() is True AND latest_cue() returned the
                    forced "neutral" because age > 2 s.
                    Copy: "cue: neutral (stale)" on a darker grey pill.
        - live    : has_fired() is True AND age <= 2 s.
                    Copy: "cue: {label} @ {age:.1f}s ago" on a green pill.

    Issue #2 fix: the "waiting" branch uses cs.has_fired() (passed in
    as `ever_fired`), not a session_state["last_cue_label"] lookup.
    The session_state value gets clobbered earlier in
    _render_webcam_tile, which made the old check unreachable.
    """
    # Missing: no CueStream OR no event has ever fired.
    # Note: the em-dash + space + "(waiting)" wording is the UI-SPEC
    # copy contract (line 183 of 02-UI-SPEC.md).
    if cs is None or not ever_fired:
        return "<div class='cue-pill cue-missing'>cue: — (waiting)</div>"
    # Stale: aged-out (latest_cue() forced neutral due to freshness window).
    if label == "neutral" and age_s > (p_config.CUE_FRESHNESS_MS / 1000.0):
        return "<div class='cue-pill cue-stale'>cue: neutral (stale)</div>"
    # Live (in-window real label) - including freshly-emitted neutral.
    return (
        f"<div class='cue-pill cue-live'>cue: {label} @ {age_s:.1f}s ago</div>"
    )


# ---------- right column: submit handler, candidates, inspector ----------
def _on_submit(query: str) -> None:
    """Submit flow per UI-SPEC §Interaction Contracts → 'Submit flow'.

    1. Read latest cue from CueStream.latest_cue() at submit time.
    2. If age_s > CUE_FRESHNESS_MS / 1000, force the cue to 'neutral'
       (CUE-06 — only cues within a 2-s window of the query count).
    3. Build conversation_history (≤ pl_config.CONV_WINDOW retained).
    4. Wrap pipeline.respond() in st.spinner('Generating candidates…').
    5. On success, stash the result + the partner query (so the accept
       handler can attribute the next history append to the right
       utterance). On exception, render the destructive st.error
       banner (UI-SPEC line 206) — previous candidates remain visible
       because we do NOT clear last_response on the error path.
    """
    persona_id = st.session_state["persona_id"]

    # 1. Read latest cue (CUE-06 — 2-s freshness override)
    cs = _cue_stream(persona_id, st.session_state["cue_mode"])
    if cs is None:
        cue_label, age_s = "neutral", 0.0
    else:
        cue_label, age_s = cs.latest_cue()
    if age_s > (p_config.CUE_FRESHNESS_MS / 1000.0):
        cue_label = "neutral"
    st.session_state["last_cue_label"] = cue_label
    st.session_state["last_cue_age_s"] = age_s

    # 2. Build conversation_history (UI-SPEC: ≤ CONV_WINDOW=4 retained)
    history = st.session_state["history"][-pl_config.CONV_WINDOW:]
    history_for_pipeline = []
    for turn in history:
        history_for_pipeline.append({"role": "partner", "text": turn["partner"]})
        history_for_pipeline.append({"role": "user", "text": turn["aac"]})

    # 3. Spinner-wrapped respond() call
    try:
        with st.spinner("Generating candidates…"):
            result = respond(persona_id, query, cue_label, history_for_pipeline)
        st.session_state["last_response"] = result
        st.session_state["_last_query"] = query  # remembered for accept handler
    except Exception as exc:
        st.error(
            f"Could not generate a response: {type(exc).__name__}: {exc}. "
            "Try Reset session or re-submit. Logs in outputs/run.log."
        )
        _logger.exception("respond() raised")


def _render_candidates(last: dict) -> None:
    """Render the 3-candidate row (UI-05).

    Three columns of equal width (gap='medium' = 16 px = lg token).
    Each card uses st.container(border=True) and contains the candidate
    text + a primary 'Accept' button with a stable per-position key.
    """
    st.subheader("Candidates")
    c1, c2, c3 = st.columns(3, gap="medium")
    candidates = last.get("candidates", []) or []
    evidence = last.get("evidence", []) or []
    top_bucket = evidence[0]["bucket"] if evidence else None

    for n, (col, text) in enumerate(zip([c1, c2, c3], candidates), start=1):
        with col:
            with st.container(border=True):
                st.markdown(
                    f"<div style='font-size:16px;line-height:1.5;'>{text}</div>",
                    unsafe_allow_html=True,
                )
                if st.button("Accept", type="primary", key=f"accept_{n}"):
                    _on_accept(n, text, top_bucket)


def _on_accept(n: int, response_text: str, top_bucket: Optional[str]) -> None:
    """Accept-button flow per UI-SPEC §Interaction Contracts → 'Accept-button flow'.

    1. If the response had any evidence, bump that bucket's prior via
       pipeline.orchestrator.accept_feedback. Open-domain queries
       (evidence == []) skip the prior bump (top_bucket is None).
    2. Append {'partner': last_query, 'aac': response_text} to
       session history; truncate to last pl_config.CONV_WINDOW turns.
    3. Toast + rerun so the bar chart re-renders with the new prior.
    """
    persona_id = st.session_state["persona_id"]
    if top_bucket:
        accept_feedback(persona_id, top_bucket)
    # History append (truncate to last CONV_WINDOW)
    partner_q = st.session_state.get("_last_query", "")
    st.session_state["history"].append(
        {"partner": partner_q, "aac": response_text}
    )
    st.session_state["history"] = st.session_state["history"][-pl_config.CONV_WINDOW:]
    st.toast(f"Candidate {n} accepted.", icon="✓")
    st.rerun()


def _render_right(right) -> None:
    """Render app title, GROQ banner, partner-input form, candidates, inspector.

    Plan 02-05 replaces the previous placeholder body with the full
    submit-flow implementation. The form uses st.form so pressing Enter
    inside the text input triggers Submit. After submit, the candidates
    row + inspector render below; the empty-state copy only shows on
    the very first paint (before any submit).

    NOTE (Plan 02-05 Task 1): _render_inspector is added by Task 2 of
    this plan. The reference here is intentional and consistent with
    the plan body — Python resolves names at call time, so the file
    imports cleanly and the headless-boot smoke passes; the inspector
    only renders after a submit, which Task 2 makes available.
    """
    with right:
        st.title("Multimodal AAC Demo")
        _render_groq_banner()

        # Partner input + Submit (UI-04) — st.form so Enter triggers submit
        with st.form("partner_form", clear_on_submit=False):
            query = st.text_input(
                "Partner says:",
                key="partner_q",
                placeholder='e.g. "Want to watch a movie tonight?"',
            )
            submitted = st.form_submit_button("Submit", type="primary")

        # Submit flow
        if submitted and query and query.strip():
            _on_submit(query.strip())

        last = st.session_state.get("last_response")
        if last is None:
            st.info(
                "Submit a partner utterance to see retrieval, intent class, "
                "and latency for this turn."
            )
            st.markdown(
                "<div style='color:#6B7280;font-size:16px;'>"
                "Three candidate responses will appear here after you submit."
                "</div>",
                unsafe_allow_html=True,
            )
            return

        _render_candidates(last)
        _render_inspector(last)


# ---------- main layout ----------
def main() -> None:
    """Two-column layout (40 / 60). Left = controls, right = output."""
    left, right = st.columns([2, 3], gap="medium")
    _render_left(left)
    _render_right(right)


main()
