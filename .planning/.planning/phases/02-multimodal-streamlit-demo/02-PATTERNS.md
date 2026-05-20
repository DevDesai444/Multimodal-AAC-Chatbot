# Phase 2: Multimodal Streamlit Demo — Pattern Map

**Mapped:** 2026-05-01
**Files analyzed:** 12 new files (7 perception modules + 1 Streamlit app + 4 tests)
**Analogs found:** 11 / 12 (Streamlit `app.py` has no in-repo analog)

> **Hard rules carried over from CLAUDE.md / CONTEXT.md `<decisions>`:**
>
> - Phase 1 surfaces are **sealed**. Patterns are **mirrored, not modified**.
>   Perception code MUST NOT edit any file under `pipeline/` or `data/`.
> - The folder `../Multimodal AAC Implementation/` is **out of scope**.
>   No analog from that directory is referenced anywhere in this map.
> - The only call into the agentic core is `from pipeline import respond`
>   (and the four feedback helpers re-exported from
>   `pipeline.orchestrator`). All other pipeline internals stay untouched.

---

## File Classification

| New File | Role | Data Flow | Closest In-Repo Analog | Match Quality |
|---|---|---|---|---|
| `perception/__init__.py` | package init / public re-export | n/a (module surface) | `pipeline/__init__.py` | exact |
| `perception/config.py` | module-level config constants | n/a | `pipeline/config.py` | exact |
| `perception/mediapipe_pipeline.py` | IO / external resource client (camera + mediapipe) with thread-safe producer | streaming (10 Hz) | `pipeline/llm_client.py` (lazy init + missing-env-var degradation) + `pipeline/orchestrator.py` (process-wide stateful object) | role-match |
| `perception/gesture_classifier.py` | pure-Python rules / transform | request-response (frame in → label out) | `pipeline/cue_resolver.py` (small pure dict-lookup module) | role-match |
| `perception/affect_classifier.py` | pure-Python rules / transform with rolling state | request-response | `pipeline/cue_resolver.py` (closest in-repo) + `pipeline/bucket_priors.py` (state-holding class) | role-match |
| `perception/debounce.py` | pure-Python generator / transform | streaming | `pipeline/cue_resolver.py` (pure-fn shape) — no streaming generator analog exists | role-match |
| `perception/simulated_cue.py` | JSON IO + replay | streaming + file-I/O | `pipeline/data_loader.py` (JSON load with path resolved against project root) | role-match |
| `app.py` | UI shell (Streamlit) | event-driven / request-response | **none in repo** — Streamlit single-file shell is new for this project | none |
| `tests/test_gesture_classifier.py` | pytest unit test | n/a | `tests/test_pipeline_smoke.py` (pytest, fixtures, parametrize) | role-match |
| `tests/test_affect_classifier.py` | pytest unit test | n/a | `tests/test_pipeline_smoke.py` | role-match |
| `tests/test_debounce.py` | pytest unit test | n/a | `tests/test_pipeline_smoke.py` | role-match |
| `tests/test_simulated_cue.py` | pytest unit test | n/a | `tests/test_pipeline_smoke.py` | role-match |

---

## Pattern Assignments

### `perception/__init__.py` (package init / public re-export)

**Analog:** `pipeline/__init__.py` (lines 1–10)

Mirror the **lazy-import + `__all__`** shape so importing `perception` does
not transitively load `cv2` / `mediapipe` (heavy deps that should only load
when `LIVE` mode is selected).

**Imports + re-export pattern** (`pipeline/__init__.py` lines 1–10):

```python
"""Phase 1 AAC pipeline package."""
from pipeline.types import RespondResult, EvidenceItem, IntentClass

__all__ = ["respond", "RespondResult", "EvidenceItem", "IntentClass"]


def respond(persona_id: str, query: str, cue_event: str, conversation_history=None):
    """Top-level entry point. Implementation wired in Plan 05 (orchestrator)."""
    from pipeline.orchestrator import respond as _respond
    return _respond(persona_id, query, cue_event, conversation_history)
```

**Apply to `perception/__init__.py`:**

- Re-export the `CueEvent` dataclass and `CueStream` class via `__all__`.
- The `CueEvent` dataclass is light → import eagerly at the top.
- `CueStream` may pull in heavy submodules (cv2, mediapipe) → expose it via
  a thin wrapper function that defers the `from perception.mediapipe_pipeline
  import CueStream as _CueStream` until first use, exactly like `respond()`
  defers `from pipeline.orchestrator import respond as _respond`.
- Recommended skeleton:
  ```python
  """Phase 2 multimodal perception package."""
  from perception.types import CueEvent  # dataclass — light

  __all__ = ["CueStream", "CueEvent"]

  def CueStream(*args, **kwargs):
      from perception.mediapipe_pipeline import CueStream as _CueStream
      return _CueStream(*args, **kwargs)
  ```
  (If a class is preferred over the factory function, place the heavy imports
  inside `__init__` of the actual class in `mediapipe_pipeline.py`.)

---

### `perception/config.py` (module-level config constants)

**Analog:** `pipeline/config.py` (lines 1–34)

Mirror the **single-source-of-truth, all-uppercase, single-import flat
namespace** shape. Every threshold / window / Hz value lives here so the
demo dry-run can tune them without grepping the modules.

**Imports + constants pattern** (`pipeline/config.py` lines 1–24):

```python
"""Phase 1 configuration constants. Single source of truth for all tunables.

Values are pinned verbatim from .planning/phases/01-pipeline-core/01-CONTEXT.md
<specifics>. Downstream plans (retrieval, intent router, generation,
orchestrator) import from this module rather than re-deriving values.
"""

BUCKETS = ["family", "medical", "daily_routine", "preferences", "social"]
PERSONA_IDS = ["aac_user_01", "aac_user_02", "aac_user_03"]
CUE_LABELS = ["thumbs_up", "head_nod_neg", "smile", "head_shake", "neutral"]

K = 5
RERANK_TOP = 3
EVIDENCE_FLOOR = 0.15
...
```

**Apply to `perception/config.py`:**

- Module docstring same shape: cite Phase 2 CONTEXT.md `<specifics>` table
  as the source of truth.
- Constants the planner MUST pin (concrete values from CONTEXT.md):
  ```python
  FRAME_HZ = 10                       # CUE-01 capture rate
  DEBOUNCE_MS = 600                   # CUE-03
  CUE_FRESHNESS_MS = 2000             # CUE-06; older cues override to 'neutral'
  SMILE_UPLIFT_PCT = 0.04             # CUE-02 — 4% uplift vs first-second baseline
  HEAD_SHAKE_FLIPS = 2                # within HEAD_SHAKE_WINDOW_MS
  HEAD_SHAKE_WINDOW_MS = 1500
  HEAD_SHAKE_YAW_DEG = 8.0
  HEAD_NOD_FLIPS = 2
  HEAD_NOD_WINDOW_MS = 1500
  HEAD_NOD_PITCH_DEG = 6.0
  WEBCAM_INDEX = 0
  WEBCAM_FRAME_W = 320                # post-resize width for st.image push
  WEBCAM_FRAME_H = 240
  THUMBS_UP_CONSECUTIVE_FRAMES = 2    # CUE-01 stability requirement
  CUE_QUEUE_MAX = 64                  # back-pressure cap on producer→consumer queue
  ```
- **DO NOT** re-export `pipeline.config.CUE_LABELS`. Instead, when the
  perception module needs the closed-set vocabulary, `from pipeline.config
  import CUE_LABELS` at the call-site. This keeps Phase 1 as the single
  source of truth for the cue vocabulary (the hard-rule "must match
  `pipeline.config.CUE_LABELS`" from CONTEXT.md `<specifics>`).

---

### `perception/mediapipe_pipeline.py` (IO / external-resource client + producer thread)

**Analogs:**
1. `pipeline/llm_client.py` lines 1–37 — lazy init of an external resource
   client + graceful degradation when an env-var / dep is missing.
2. `pipeline/orchestrator.py` lines 36–56 — process-wide single-instance
   stateful object accessed via thin module-level functions.

**Lazy-init + missing-resource pattern** (`pipeline/llm_client.py` lines 23–36):

```python
_client = None  # lazy-init Groq client


def _get_client():
    global _client
    if _client is None:
        api_key = os.environ.get("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError(
                "GROQ_API_KEY not set. Copy .env.example to .env and fill in your key."
            )
        from groq import Groq
        _client = Groq(api_key=api_key)
    return _client
```

**Apply to `perception/mediapipe_pipeline.py`:**

- The `cv2` and `mediapipe` imports MUST be **deferred inside the
  constructor / first call**, exactly like `from groq import Groq` is
  deferred inside `_get_client`. This way `import perception` doesn't
  blow up on a machine that never installed the heavy CV stack.
- Mirror the `RuntimeError` message shape:
  ```python
  try:
      import cv2
      import mediapipe as mp
  except ImportError as e:
      raise RuntimeError(
          "MediaPipe live mode unavailable: missing dependency "
          f"({e.name}). Install mediapipe + opencv-python or use Simulated mode."
      ) from e
  cap = cv2.VideoCapture(config.WEBCAM_INDEX)
  if not cap.isOpened():
      raise RuntimeError(
          f"MediaPipe live mode unavailable: cv2.VideoCapture({config.WEBCAM_INDEX}) "
          "could not open the camera. Use Simulated mode instead."
      )
  ```
- The exact `RuntimeError("MediaPipe live mode unavailable")` substring is
  required by CONTEXT.md `<decisions>` so `app.py` can match on it.

**Process-wide stateful object pattern** (`pipeline/orchestrator.py` lines 36–56):

```python
# Process-wide priors store. Exposed via the four feedback helpers below so a
# Phase 2 Streamlit session or a Phase 3 BON-02 candidate-selection booster can
# reach in without importing the private name.
_PRIORS = BucketPriors()


def accept_feedback(persona_id: str, bucket: str) -> float:
    """User accepted a candidate from `bucket`; bump prior. Returns new value."""
    return _PRIORS.accept(persona_id, bucket)
...
def snapshot_priors(persona_id: str) -> dict[str, float]:
    """All 5 buckets' priors for a persona (defaults unread to init=1.0)."""
    return _PRIORS.snapshot(persona_id)
```

**Apply to `CueStream` in `mediapipe_pipeline.py`:**

- `CueStream` itself is a class (matches the orchestrator's `BucketPriors`
  shape — internal dict + thin public methods), but **the producer thread
  and `queue.Queue` are private members** (`self._stop_evt`, `self._queue`,
  `self._latest`).
- Public surface (locked by CONTEXT.md): `CueStream(mode="LIVE"|"SIMULATED",
  persona_id, ...)`, `start()`, `stop()`, `latest_cue() -> tuple[str, float]`.
- The `latest_cue()` return contract: drain the queue (non-blocking
  `queue.get_nowait()` in a loop), update `self._latest = (label, ts)`,
  and return `(label, time.time() - ts)` as `(cue_label, age_seconds)`.
- `stop()` sets `self._stop_evt.set()` and `self._thread.join(timeout=1.0)`.
  The producer loop checks `if self._stop_evt.is_set(): break` after each
  `cap.read()` so mode-toggle in Streamlit can swap producers cleanly
  (CONTEXT.md `<specifics>` "Streamlit threading caveat").

---

### `perception/gesture_classifier.py` (pure-Python rules / transform)

**Analog:** `pipeline/cue_resolver.py` (lines 1–19)

Mirror the **small pure module with a single public function, dataclass-free
input dict, and explicit `None` / sentinel return on the unknown branch**.

**Pure pattern + sentinel return** (`pipeline/cue_resolver.py` lines 1–19):

```python
"""Cue → constraint resolver. Reads persona profile['cue_calibration'].

Phase 1 stub cue labels (from CONTEXT.md `<specifics>`):
    thumbs_up, head_nod_neg, smile, head_shake, neutral

Unknown cue labels (or cue=None / cue='') return 'no additional constraint' so
the prompt composer can slot in a benign string without leaking 'unknown cue'
language into the system message.
"""
from typing import Any

DEFAULT_CONSTRAINT = "no additional constraint"


def resolve_cue(profile: dict[str, Any], cue_event: str | None) -> str:
    if not cue_event:
        return DEFAULT_CONSTRAINT
    cal = profile.get("cue_calibration") or {}
    return cal.get(cue_event, DEFAULT_CONSTRAINT)
```

**Apply to `perception/gesture_classifier.py`:**

- Single public function: `def classify_hand(landmarks: dict | None) -> str | None`.
- Return `None` for "no recognised gesture" (mirrors `DEFAULT_CONSTRAINT`
  for the unknown branch — explicit sentinel rather than raising).
- Return one of `"thumbs_up"`, `"thumbs_down"` only. (`"thumbs_down"` is
  not in `pipeline.config.CUE_LABELS`; the caller is responsible for
  translating `"thumbs_down"` → `"head_nod_neg"` if the profile maps both
  to negation, OR for filtering it out before passing to `respond()`.
  See `<decisions>` cue-label vocabulary.)
- Skeleton:
  ```python
  """Pure-Python finger-state rules for MediaPipe hand landmarks."""
  from typing import Any

  THUMBS_UP = "thumbs_up"
  THUMBS_DOWN = "thumbs_down"

  def classify_hand(landmarks: dict[str, Any] | None) -> str | None:
      if not landmarks:
          return None
      # ... finger-state rules ...
      return None
  ```
- **Imports kept tiny.** No `numpy`, no `mediapipe` — landmarks come in as
  a plain dict (or list of dicts) so the unit test can synthesise inputs
  without importing mediapipe.

---

### `perception/affect_classifier.py` (rules + rolling state)

**Analogs:**
1. `pipeline/cue_resolver.py` — pure-fn shape for the threshold check.
2. `pipeline/bucket_priors.py` lines 19–78 — small class with private dict
   state + small public surface.

**State-holding class pattern** (`pipeline/bucket_priors.py` lines 29–44):

```python
class BucketPriors:
    """Per-persona, per-bucket prior multiplier. ..."""

    def __init__(self) -> None:
        # priors[persona_id][bucket] -> float in [0.5, 2.0]
        self._priors: dict[str, dict[str, float]] = defaultdict(dict)

    def _ensure(self, persona_id: str, bucket: str) -> None:
        if bucket not in BUCKETS:
            raise ValueError(
                f"Unknown bucket: {bucket}. Expected one of {BUCKETS}"
            )
        if bucket not in self._priors[persona_id]:
            self._priors[persona_id][bucket] = BUCKET_PRIOR_INIT

    def get(self, persona_id: str, bucket: str) -> float:
        ...
```

**Apply to `perception/affect_classifier.py`:**

- Use a small class (e.g. `AffectClassifier`) holding:
  - `self._neutral_baseline_dist: float | None = None` (filled during
    first-second baseline window).
  - `self._yaw_history: deque[tuple[float, float]] = deque(maxlen=32)`
    (rolling `(ts, yaw_deg)` for sign-flip detection).
  - `self._pitch_history: deque[tuple[float, float]] = deque(maxlen=32)`.
- Public method: `update(face_landmarks: dict, ts: float) -> str | None`
  returning `"smile"`, `"head_shake"`, `"head_nod_neg"`, or `None`.
- Validate with `ValueError` for malformed landmark dicts, mirroring
  `_ensure`'s `f"Unknown bucket: {bucket}. Expected one of {BUCKETS}"`
  message shape.
- Read all thresholds (`SMILE_UPLIFT_PCT`, `HEAD_SHAKE_*`, `HEAD_NOD_*`)
  from `perception.config` — never inline literals.

---

### `perception/debounce.py` (pure-Python generator)

**Analog:** `pipeline/cue_resolver.py` (closest pure-fn module — there is
no in-repo streaming-generator pattern; this is the best partial match)

**Generator skeleton** — there is no in-repo generator; pattern derived
from CONTEXT.md `<decisions>` directly:

```python
"""Stateless debouncer over (label, ts) tuples.

Collapses runs of identical labels and suppresses any new event whose
timestamp is within window_ms of the previous emitted event. Pure-Python,
no I/O, unit-testable on synthetic event lists.
"""
from typing import Iterable, Iterator

from perception.config import DEBOUNCE_MS
from perception.types import CueEvent  # dataclass with .label, .ts_ms


def debounce(events: Iterable[CueEvent], window_ms: int = DEBOUNCE_MS) -> Iterator[CueEvent]:
    last_label: str | None = None
    last_ts_ms: int | None = None
    for ev in events:
        if last_label == ev.label:
            continue                           # collapse runs
        if last_ts_ms is not None and (ev.ts_ms - last_ts_ms) < window_ms:
            continue                           # suppress within window
        yield ev
        last_label = ev.label
        last_ts_ms = ev.ts_ms
```

**Why no perfect analog:** the existing pipeline modules return values
synchronously; there is no streaming generator anywhere in `pipeline/`.
The planner should treat this file as "consult CONTEXT.md `<decisions>`
debounce spec" rather than copying from a pipeline module.

---

### `perception/simulated_cue.py` (JSONL IO + replay)

**Analog:** `pipeline/data_loader.py` (lines 1–28)

Mirror the **path-resolved-against-project-root, validate-input-then-open,
explicit `ValueError` on unknown persona** shape.

**JSON load pattern** (`pipeline/data_loader.py` lines 1–28):

```python
"""Data access layer for Phase 1. Reads JSON files mirrored from Milestone2/data/."""
import json
import os
from pathlib import Path
from typing import Any

DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_profile(persona_id: str) -> dict[str, Any]:
    """Load one persona profile JSON. persona_id e.g. 'aac_user_01'."""
    if persona_id not in {"aac_user_01", "aac_user_02", "aac_user_03"}:
        raise ValueError(f"Unknown persona_id: {persona_id}")
    path = DATA_DIR / f"profile_{persona_id}.json"
    with open(path) as f:
        return json.load(f)
```

**Apply to `perception/simulated_cue.py`:**

- `DATA_DIR = Path(__file__).resolve().parent.parent / "data"` — same shape.
- Default JSONL path: `DATA_DIR / f"cue_log_{persona_id}.jsonl"`.
- If the file does not exist, return an inline default 8-event sequence
  (CONTEXT.md `<decisions>` spec: cycles through
  `[thumbs_up, smile, head_shake, neutral, thumbs_up, head_nod_neg, smile,
  neutral]` at 5 s intervals). This is the **graceful-degradation
  branch**, mirroring `llm_client._get_client`'s `RuntimeError` style of
  surfacing a useful diagnostic without crashing the demo.
- Public surface: `class SimulatedCueSource: def __init__(self,
  persona_id: str, path: Path | None = None, replay: bool = True): ...`
  with a `def stream(self) -> Iterator[CueEvent]:` generator.
- Reject unknown persona ids the same way:
  ```python
  if persona_id not in PERSONA_IDS:  # imported from pipeline.config
      raise ValueError(f"Unknown persona_id: {persona_id}")
  ```
- **Read JSONL line-by-line, not `json.load(whole file)`** — each line is
  one event. Use `json.loads(line)` inside a `for line in f:` loop.

---

### `app.py` (Streamlit single-file demo) — **NO IN-REPO ANALOG**

**Analog:** *none.* There is no Streamlit code anywhere in the repository,
no React/Vue/HTML UI shell, and no `app.*` file at the project root.

**The executor MUST consult these external resources** (already cited in
CONTEXT.md `<canonical_refs>`):

- Streamlit API reference: https://docs.streamlit.io/develop/api-reference
  — concrete widget calls (`st.selectbox`, `st.radio`, `st.text_input`,
  `st.columns`, `st.empty`, `st.bar_chart`, `st.image`, `st.session_state`,
  `st.form`, `st.cache_resource`, `st.spinner`, `st.toast`, `st.error`,
  `st.warning`).
- `02-UI-SPEC.md` **Component Inventory** table — that document already
  lists the exact `st.*` API calls per UI region (lines 232–254). The
  executor copies those verbatim; UI-SPEC is the authoritative source for
  every widget instantiation in `app.py`.
- `02-UI-SPEC.md` **Theme File** section (lines 437–453) — the exact
  `.streamlit/config.toml` contents.

**Patterns from `app.py` that DO have in-repo analogs (consume verbatim):**

- **Lazy-import of the `respond` entry point** — mirror
  `pipeline/__init__.py`'s deferred import to keep Streamlit's first-paint
  fast. The Streamlit shell should `from pipeline import respond` at the
  top (already lazy by virtue of `pipeline/__init__.py` line 9).
- **Reading `GROQ_API_KEY` from the environment** — DO NOT re-implement
  `dotenv` loading; `pipeline.llm_client` (lines 13–16) already loads
  `.env` at import time. The Streamlit app simply checks
  `os.environ.get("GROQ_API_KEY")` and renders the missing-key banner
  per UI-SPEC error-state copy.
- **Calling `pipeline.bucket_priors` feedback helpers via the orchestrator
  re-exports** — `from pipeline.orchestrator import accept_feedback,
  reset_priors, snapshot_priors` (lines 39–56 of `orchestrator.py`).
  Do NOT import `pipeline.bucket_priors._PRIORS` directly.

**Streamlit-specific patterns the planner should embed in `app.py`** (no
in-repo analog; lifted from CONTEXT.md `<specifics>` "Streamlit threading
caveat" + UI-SPEC):

- `@st.cache_resource` factory keyed by `(persona_id, mode)` to host the
  `CueStream` instance across reruns. Persona / mode change ⇒ cache key
  changes ⇒ old `CueStream.stop()` runs in the cache eviction path
  (Streamlit calls the resource's `__del__` or `.close()`).
- `st.form("partner_form", clear_on_submit=False)` wrapping the partner
  input + Submit button so Enter triggers submit (UI-SPEC lines 244, 326).
- `st.session_state` keys exactly per CONTEXT.md `<decisions>` "Session
  state shape" — no extras.

---

### `tests/test_*.py` (pytest unit tests)

**Analog:** `tests/test_pipeline_smoke.py` (lines 14–65) — the only existing
test module. It establishes the pytest fixture / parametrize / marker
conventions for this repo.

**Imports + fixture pattern** (`tests/test_pipeline_smoke.py` lines 14–45):

```python
"""Phase 1 smoke test: respond() produces correctly-shaped, correctly-routed results.

...
The non-network tests run in --smoke-offline mode (no Groq API key required) by
exercising retrieval + cross-encoder rerank + composer; the intent router falls
back to TF-IDF, and the generation stage's defensive fallback returns 3
sentinel strings so the shape contract still holds.
"""
from __future__ import annotations

import pytest

from pipeline import config
from pipeline.data_loader import load_eval_queries
from pipeline.orchestrator import respond, reset_priors
from pipeline.reranker import rerank
from pipeline.retrieval import search


@pytest.fixture(autouse=True)
def _clean_priors():
    """Tests must not leak priors state between cases."""
    reset_priors()
    yield
    reset_priors()


@pytest.mark.parametrize("persona_id", config.PERSONA_IDS)
def test_respond_shape(persona_id):
    """Every respond() call returns the full RespondResult shape."""
    r = respond(persona_id, "What is the capital of France?", "neutral")
    assert set(r.keys()) == EXPECTED_KEYS
    ...
```

**Apply to all four `tests/test_*.py`:**

- File header docstring: match the `tests/test_pipeline_smoke.py` shape —
  one-line summary, then a blank line, then a longer paragraph that names
  the REQ-IDs being validated (e.g. `CUE-01` for
  `test_gesture_classifier.py`, `CUE-02` for `test_affect_classifier.py`,
  `CUE-03` for `test_debounce.py`, `CUE-05` for `test_simulated_cue.py`).
- `from __future__ import annotations` at the top.
- Imports kept module-local — e.g. `test_gesture_classifier.py` imports
  only `from perception.gesture_classifier import classify_hand` plus
  pytest. **Do not import `cv2` or `mediapipe` in tests.** All inputs are
  synthetic landmark dicts — see CONTEXT.md `<specifics>` "Test strategy".
- Use `@pytest.mark.parametrize` for table-driven cases (mirrors the
  `@pytest.mark.parametrize("persona_id", config.PERSONA_IDS)` on
  `test_respond_shape`).
- **Do NOT use the `network` marker** for any of these tests. Synthetic
  landmark dicts and JSONL fixtures don't touch Groq / cv2 / mediapipe.
  Reading `conftest.py` lines 29–42 confirms the marker is only auto-skip
  for `network`-marked tests.
- For state-holding modules (`AffectClassifier`), provide a fresh instance
  per test via a small fixture, mirroring `_clean_priors` at lines 39–44:
  ```python
  @pytest.fixture
  def affect():
      from perception.affect_classifier import AffectClassifier
      return AffectClassifier()
  ```

---

## Shared Patterns (cross-cutting; apply to multiple new files)

### Module docstring shape

**Source:** every `pipeline/*.py` file (e.g. `pipeline/config.py` lines 1–6,
`pipeline/cue_resolver.py` lines 1–9, `pipeline/orchestrator.py` lines 1–16).

**Apply to:** every file in `perception/` and `app.py`.

```python
"""<one-line summary>.

<longer paragraph that names the REQ-IDs implemented (e.g. CUE-01 for
gesture, CUE-02 for affect, UI-04 for partner input) and references the
relevant CONTEXT.md / UI-SPEC.md section as the source of truth.>
"""
```

This shape is what reviewers grep for when tracing requirement coverage.

### `from __future__ import annotations`

**Source:** `pipeline/orchestrator.py` line 17, `pipeline/intent_router.py` line 16.

**Apply to:** any new `.py` file with type hints that reference forward
declarations or generic types (most perception files qualify).

### Project-root path resolution

**Source:** `pipeline/data_loader.py` line 7, `pipeline/llm_client.py`
lines 14, 18, `pipeline/retrieval.py` line 55.

**Apply to:** `perception/simulated_cue.py` and any module that needs to
locate `data/` or `outputs/` relative to the project root.

```python
from pathlib import Path
DATA_DIR = Path(__file__).resolve().parent.parent / "data"
```

The pattern is `parent.parent` because all source files live one level
deep (`pipeline/` or `perception/`). `app.py` lives at the project root,
so it would use `Path(__file__).resolve().parent / "data"` (one fewer
`.parent`).

### Validation + `ValueError` shape

**Source:** `pipeline/data_loader.py` line 12, `pipeline/orchestrator.py`
lines 78–81, `pipeline/bucket_priors.py` lines 34–37.

**Apply to:** `perception/simulated_cue.py` (unknown persona),
`perception/affect_classifier.py` (malformed landmark dict).

```python
if persona_id not in PERSONA_IDS:
    raise ValueError(
        f"Unknown persona_id: {persona_id}. Expected one of {PERSONA_IDS}"
    )
```

The `Expected one of {VALID_SET}` suffix is the established repo
convention; mirror it.

### Constants imported, never inlined

**Source:** `pipeline/bucket_priors.py` lines 9–16 — every threshold,
delta, and label list is `from pipeline.config import ...`.

**Apply to:** every `perception/*.py` file. No magic numbers in module
bodies. All thresholds (`SMILE_UPLIFT_PCT`, `DEBOUNCE_MS`, `FRAME_HZ`,
…) live in `perception/config.py` and are imported at the top of each
module that needs them.

### Best-effort logging that never breaks the call

**Source:** `pipeline/llm_client.py` lines 65–80.

```python
try:
    with open(_LOG_PATH, "a") as f:
        f.write(json.dumps(record) + "\n")
except OSError:
    pass  # Logging best-effort; never break the call.
```

**Apply to:** `perception/mediapipe_pipeline.py` if it logs cue events,
and `app.py` if it appends to `outputs/run.log`. Never let a logging
failure surface to the user.

### Test marker discipline

**Source:** `conftest.py` lines 20–42, `tests/test_pipeline_smoke.py` lines
124, 183, 205.

**Apply to:** all four new perception tests.

- `network` marker is reserved for **GROQ_API_KEY-dependent tests only.**
- The new perception tests use synthetic data and do not require any
  external resource → they have **no marker** and run by default in
  `--smoke-offline` mode.
- `slow` marker is reserved for `> 5 s` cross-encoder cold loads — it
  doesn't apply to perception tests either.

---

## No Analog Found

| File | Role | Reason |
|---|---|---|
| `app.py` | Streamlit single-file UI shell | Project has no prior Streamlit / web / TUI code. Executor consults `02-UI-SPEC.md` Component Inventory + Streamlit official docs cited in CONTEXT.md `<canonical_refs>`. The `pipeline.respond` import shape, `GROQ_API_KEY` env handling, and orchestrator feedback-helper imports are the only patterns lifted from the repo. |

`perception/debounce.py` is partially in this category: there is no
in-repo streaming-generator analog, but the algorithm is fully specified
in CONTEXT.md `<decisions>` "Debounce" — the planner can write it
straight from spec. The "no analog" classification on `app.py` is the
only true gap.

---

## Metadata

**Analog search scope:** `pipeline/`, `tests/`, `conftest.py`, project
root (no other Python source trees exist in-scope per CLAUDE.md hard
rules).

**Files scanned (Read tool):**
- `pipeline/__init__.py`
- `pipeline/config.py`
- `pipeline/types.py`
- `pipeline/cue_resolver.py`
- `pipeline/orchestrator.py`
- `pipeline/data_loader.py`
- `pipeline/llm_client.py`
- `pipeline/bucket_priors.py`
- `pipeline/retrieval.py` (partial — for project-root pathing pattern)
- `pipeline/intent_router.py` (partial — for `from __future__ import
  annotations` confirmation)
- `tests/test_pipeline_smoke.py`
- `conftest.py`
- `.planning/phases/02-multimodal-streamlit-demo/02-CONTEXT.md`
- `.planning/phases/02-multimodal-streamlit-demo/02-UI-SPEC.md`

**Out-of-scope directories (NOT scanned, per CLAUDE.md):**
- `../Multimodal AAC Implementation/` (flagged out-of-scope by owner).

**Pattern extraction date:** 2026-05-01.
