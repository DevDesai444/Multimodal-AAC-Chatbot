---
phase: 01-pipeline-core
plan: 03
subsystem: intent-router
tags: [intent-router, llm-cot, tfidf-fallback, groq, milestone2-anchors]
requires:
  - "01-01-PLAN (pipeline.config.TFIDF_TAU + LLM_MODEL, pipeline.llm_client.chat_completion)"
provides:
  - "pipeline.intent_router.classify(query, *, conversation_history=None) -> IntentResult"
  - "pipeline.intent_router.IntentResult TypedDict (intent_class, confidence, fallback_used, latency_ms, reason)"
  - "pipeline.intent_router.IntentClass Literal['personal','contextual','open-domain']"
  - "pipeline.intent_router.PERSONAL_ANCHORS / CONTEXTUAL_ANCHORS / OPEN_DOMAIN_ANCHORS (M2 verbatim)"
  - "Open-domain bypass signal so Plan 05 orchestrator can skip retrieval (INT-04)"
affects:
  - "Plan 05 orchestrator (will import classify and read intent_class for the retrieval-bypass branch)"
tech_stack:
  added:
    - "scikit-learn TfidfVectorizer + cosine_similarity (already in requirements; first runtime use here)"
  patterns:
    - "Two-layer router: LLM CoT primary, TF-IDF anchor fallback, single classify() facade"
    - "Cached TF-IDF matrix (_TFIDF_CACHE) so repeat fallback calls are O(query) not O(corpus)"
    - "Last-balanced-JSON parser: scan {/} depth, json.loads candidates in reverse, accept only valid class strings"
    - "Verbatim Milestone 2 contextual-keyword shortcut layer fires before TF-IDF math for deterministic 'repeat that' routing"
key_files:
  created:
    - "Final-Implementation/pipeline/intent_router.py"
  modified: []
decisions:
  - "Anchor lists lifted VERBATIM from Milestone2/AAC_Milestone2_Baseline.ipynb cell 8 (INTENT_ANCHORS dict). Sizes: personal=8, contextual=7, open-domain=12. The plan body proposed paraphrased query-style anchors of size 10 each; the spawn constraint required verbatim M2 lists, which won."
  - "Open-domain class label uses the hyphen form 'open-domain' at the router boundary (matches IntentClass contract). The M2 dict keyed it as 'open_domain' (underscore); only the content carried over, not the dict key."
  - "Per-class anchor score is the MAX cosine similarity within the class pool (matches plan body) -- not the M2 baseline's MEAN. Combined with tau=0.125 softmax this still routes the three signature queries correctly while giving the dominant matching anchor more pull."
  - "M2 contextual-keyword shortcut layer preserved verbatim (15 trigger phrases) so 'Can you repeat that?' routes to contextual without depending on bigram coverage."
  - "LLM router uses temperature=0.0 (determinism for INT-02 reproducibility) and max_tokens=200 (room for 1-2 sentences of CoT plus the JSON line). Distinct from generation's T=0.4 / 120-token budget."
  - "JSON parser only accepts class values in _VALID_CLASSES; any other string returned by the LLM forces fallback. Confidence is clamped to [0,1]; reason is truncated to 200 chars."
  - "conversation_history is accepted by classify() for Plan 05 API compatibility but is not consumed by the router prompt yet (deferred to Phase 2 contextual handling)."
metrics:
  duration_minutes: ~5
  tasks_completed: 2
  files_created: 1
  commits: 2
  completed_date: "2026-05-01"
---

# Phase 01 Plan 03: LLM CoT Intent Router with TF-IDF Fallback — Wave 2 Summary

**One-liner:** Single `pipeline/intent_router.py` module that runs a Groq llama-3.1-8b-instant CoT prompt with 3 few-shot examples per class as the primary router and falls back to the verbatim Milestone 2 TF-IDF anchor classifier (with the M2 contextual-keyword shortcut) on any LLM exception, JSON parse failure, or unrecognised class value — closing INT-01 through INT-04 in one self-contained file.

## What was built

| Task | Name                                                 | Commit    | Notable artifacts                                               |
|------|------------------------------------------------------|-----------|-----------------------------------------------------------------|
| 1    | TF-IDF anchor fallback classifier                    | `e7327ab` | M2 verbatim anchors + tau=0.125 softmax + keyword shortcut      |
| 2    | LLM CoT primary + strict-JSON parser + fallback wire | `bd0ea13` | `_SYSTEM_PROMPT` (3 examples/class) + `_parse_router_json` + `classify()` |

Both tasks edited the same file (`pipeline/intent_router.py`); the file was assembled bottom-up so Task 1's TF-IDF safety net was committable in isolation before Task 2 added the network-dependent LLM path.

## System prompt actually used (verbatim from `pipeline/intent_router.py`)

```
You are a routing classifier for an AAC chatbot. Given a partner's utterance directed at the AAC user, decide which of three intent classes it belongs to.

CLASSES:
- personal: the partner is asking about a fact specific to the AAC user's life (family, medical, daily routine, preferences, social circle). Example: "What does Alex take for medication?"
- contextual: the partner is referring to the immediately prior conversation ("repeat that", "what did we just talk about"). No new factual lookup is needed; the recent dialogue is the answer.
- open-domain: a general-knowledge question with no personal grounding ("What is the capital of France?", "How does a BiPAP machine work?"). The AAC user's personal memory store has no answer; this should NOT trigger personal retrieval.

Think step-by-step in 1-2 short sentences, then output STRICT JSON on the LAST line only:

{"class": "personal" | "contextual" | "open-domain", "confidence": <float 0..1>, "reason": "<one short sentence>"}

EXAMPLES:

Q: What is Alex wife name?
Reasoning: Asks for a personal family fact about the AAC user.
{"class": "personal", "confidence": 0.97, "reason": "family fact about the user"}

Q: What medication does Alex take?
Reasoning: Personal medical detail.
{"class": "personal", "confidence": 0.95, "reason": "personal medical fact"}

Q: What show does Alex watch every evening?
Reasoning: Personal daily-routine detail.
{"class": "personal", "confidence": 0.95, "reason": "daily routine fact"}

Q: Can you repeat that?
Reasoning: Refers to the prior turn; no new lookup.
{"class": "contextual", "confidence": 0.96, "reason": "refers to prior turn"}

Q: What did we just talk about?
Reasoning: Asks about conversation history.
{"class": "contextual", "confidence": 0.95, "reason": "asks about recent dialogue"}

Q: What were we discussing before?
Reasoning: Same -- references conversation flow.
{"class": "contextual", "confidence": 0.94, "reason": "references conversation flow"}

Q: What is ALS?
Reasoning: General medical knowledge, not personal.
{"class": "open-domain", "confidence": 0.96, "reason": "general medical knowledge"}

Q: How does a BiPAP machine work?
Reasoning: General mechanism question.
{"class": "open-domain", "confidence": 0.95, "reason": "general mechanism question"}

Q: What is the capital of France?
Reasoning: General knowledge, no personal grounding.
{"class": "open-domain", "confidence": 0.99, "reason": "general knowledge"}

Now classify the next query. Reasoning first, then JSON on the last line.
```

LLM call parameters (set inside `classify`):

| Param         | Value                  | Why                                                  |
|---------------|------------------------|------------------------------------------------------|
| `model`       | `config.LLM_MODEL`     | `llama-3.1-8b-instant` per CONTEXT.md                |
| `temperature` | `0.0`                  | Deterministic routing (INT-02 reproducibility)       |
| `max_tokens`  | `200`                  | Room for 1-2 CoT sentences + the JSON line           |
| `timeout_s`   | `5.0`                  | Forces fallback within budget on slow networks       |
| messages[0]   | system: `_SYSTEM_PROMPT` | 3 examples per class                               |
| messages[1]   | user: `f"Q: {query}"`  | Mirrors the in-prompt `Q: ...` example layout        |

## Anchor pools (verbatim, paste from `pipeline/intent_router.py`)

These are the M2 baseline anchors lifted from `Milestone2/AAC_Milestone2_Baseline.ipynb` cell 8 (`INTENT_ANCHORS` dict). The plan body suggested paraphrased query-style anchors; the spawn-time constraint required verbatim M2, which is what shipped.

```python
PERSONAL_ANCHORS: list[str] = [
    "what is the user personal information",
    "tell me about this person life routine preferences",
    "information about family medical history habits",
    "what does this individual do in daily life",
    "specific details about this person likes dislikes",
    "user profile routine medication family schedule",
    "what time does this person see caregiver therapy",
    "personal memory biography autobiography details",
]  # 8 anchors

CONTEXTUAL_ANCHORS: list[str] = [
    "what did we just discuss in this conversation",
    "refer back to something said earlier in this chat",
    "what was the previous topic we were talking about",
    "can you repeat or clarify what was mentioned before",
    "follow up on the last thing that was said",
    "remind me what we talked about earlier session",
    "what was that go back previous message again",
]  # 7 anchors

OPEN_DOMAIN_ANCHORS: list[str] = [
    "what is a general fact about the world",
    "explain a concept or provide general knowledge",
    "what is the definition of a medical condition disease",
    "general question about science history medicine culture",
    "how does something work in general public knowledge",
    "what is cerebral palsy autism als parkinson disease",
    "capital city country history event definition explain",
    "what is the meaning of a clinical term diagnosis",
    "explain a therapy treatment procedure in general",
    "what does a medication drug do in general",
    "general biology anatomy neurology terminology",
    "what is a syndrome disorder condition in medicine",
]  # 12 anchors

_CONTEXTUAL_KEYWORDS: list[str] = [
    "repeat", "said earlier", "last message", "previous", "just talked",
    "a minute ago", "what did we", "remind me", "scroll back",
    "what was that", "earlier in", "just mentioned", "can you repeat",
    "go back", "what were we",
]  # 15 trigger phrases (M2 verbatim shortcut)
```

The verify constraint `len(PERSONAL_ANCHORS) >= 8`, `len(CONTEXTUAL_ANCHORS) >= 6`, `len(OPEN_DOMAIN_ANCHORS) >= 8` is satisfied by the M2 sizes (8, 7, 12).

## TF-IDF fallback math

- `TfidfVectorizer(lowercase=True, ngram_range=(1, 2), min_df=1)` -- matches M2 baseline's vectorizer settings (M2 also used `ngram_range=(1,2)`).
- Per-class score: `max(cos_sim(query, anchors_in_class))` (max, not mean -- the dominant matching anchor wins).
- Softmax with `tau = config.TFIDF_TAU = 0.125` over the three per-class max scores; numerical stability via subtracting the row max before `exp`.
- Result: `(class, softmax_probability_of_class)`.
- The contextual-keyword shortcut (15 verbatim M2 phrases) fires before the TF-IDF math; if any phrase is a substring of the lowercased query, returns `("contextual", 0.95)` immediately.
- `_TFIDF_CACHE` holds the fitted vectorizer + matrix + class boundaries; built lazily on first call so module import is cheap.

## Public contract (paste from `pipeline/intent_router.py`)

```python
IntentClass = Literal["personal", "contextual", "open-domain"]


class IntentResult(TypedDict):
    intent_class: IntentClass
    confidence: float
    fallback_used: bool
    latency_ms: int
    reason: str


def classify(
    query: str,
    *,
    conversation_history: list[dict] | None = None,
) -> IntentResult: ...
```

## Fallback path coverage

The `except Exception` clause around `chat_completion(...)` + JSON-parse covers all four failure modes called out in INT-03:

| Trigger                                              | Mechanism                                                            |
|------------------------------------------------------|----------------------------------------------------------------------|
| Network/auth (e.g. `RuntimeError: GROQ_API_KEY not set`) | Raised inside `chat_completion._get_client()`; bubbles to the except |
| Timeout (5 s)                                         | `httpx.TimeoutException` from the Groq SDK                            |
| Malformed JSON (no balanced object, or all blocks fail `json.loads`) | `_parse_router_json` returns `None`, raised as `ValueError`     |
| Unknown class label (e.g. `"weather"`)                | `_parse_router_json` skips it, returns `None` if no other block has a valid class |

Every fallback emits `WARNING` via `logging.getLogger("pipeline.intent_router")` with the exception type and message before invoking `_classify_tfidf`.

## Verification record

All four `<verify>` blocks across the two tasks ran green during execution.

Task 1 (TF-IDF only, intermediate file state):

```
$ python3 -c "
from pipeline.intent_router import _classify_tfidf, PERSONAL_ANCHORS, CONTEXTUAL_ANCHORS, OPEN_DOMAIN_ANCHORS
... (5 asserts)
print('OK')"
OK
```

Task 2 (full file):

```
$ python3 -c "
from pipeline.intent_router import _parse_router_json
... (5 parser asserts)
print('OK')"
OK

$ env -u GROQ_API_KEY python3 -c "
import os; os.environ.pop('GROQ_API_KEY', None)
from pipeline.intent_router import classify
r = classify('What is the capital of France?')
... (3 asserts: open-domain, fallback_used, reason)
r2 = classify('What time does Alex have his tube feed?')
... (2 asserts: personal, fallback_used)
print('OK')"
intent_router: falling back to TF-IDF (RuntimeError: GROQ_API_KEY not set. ...)
intent_router: falling back to TF-IDF (RuntimeError: GROQ_API_KEY not set. ...)
OK

$ python3 -c "
import inspect
from pipeline.intent_router import classify, IntentResult
sig = inspect.signature(classify)
... (signature asserts)
print('OK')"
OK
```

Plan-level verification (`python -c "from pipeline.intent_router import classify; print(classify('What is ALS?'))"`):

```
intent_router: falling back to TF-IDF (RuntimeError: GROQ_API_KEY not set. ...)
{'intent_class': 'open-domain', 'confidence': 0.7111352670887625, 'fallback_used': True, 'latency_ms': 1, 'reason': 'tfidf-fallback'}
```

Confidence 0.71 on the open-domain fallback for "What is ALS?" reflects the softmax distribution over three classes given the strong overlap with the verbatim anchor `"what is cerebral palsy autism als parkinson disease"`.

## Empirical accuracy of the LLM path

**Not measured in this plan.** No `.env` / `GROQ_API_KEY` is configured on the executor host (`.env` does not exist; `os.environ.get('GROQ_API_KEY')` returns `None`), so the live LLM path could not be exercised end-to-end. The fallback path is fully tested. Phase 4's eval suite (EVAL-01..05) is the right place to compute the >=90% accuracy target on the 60-query eval set; Plan 05's smoke test will validate the >=8/10 personal routing requirement in this phase.

## Timeouts / fallback rates observed

Smoke runs in this plan only exercised the offline fallback path (no Groq key set). Observed fallback rate in the verify harness: 100% (intentional -- the verify deliberately strips `GROQ_API_KEY` to prove fallback works). Offline `_classify_tfidf` latency was sub-millisecond (`latency_ms: 1` in the ALS test). With a key configured, real-world fallback rate will be dominated by Groq SDK timeouts (>5 s) and is expected to be <1% in steady state.

## Deviations from Plan

Tracked under the executor's deviation rules. Items 1-2 are from the spawn-time `<additional_constraints>` block, which overrides the plan body where they conflict.

### Constraint-driven adjustments

**1. [Constraint - VERBATIM] Anchor lists lifted from Milestone 2 notebook, not from plan body**

- **Found during:** Task 1 planning
- **Issue:** The plan body's `<action>` proposed three anchor lists of 10 paraphrased query-style entries each (e.g. "what is alex wife name"). The spawn constraints required *verbatim* anchor lists from `Milestone2/AAC_Milestone2_Baseline.ipynb`.
- **Resolution:** Lifted `INTENT_ANCHORS` cell 8 verbatim. Resulting sizes: personal 8, contextual 7, open-domain 12. The verify line `len(...) >= N` was non-strict for all three, so the verify still passes.
- **File modified:** `pipeline/intent_router.py`
- **Commit:** `e7327ab`

**2. [Rule 2 - Critical functionality] Added M2 contextual-keyword shortcut layer**

- **Found during:** Task 1 implementation
- **Issue:** The Milestone 2 baseline classifier has *two* layers in cell 8: a hard-coded `CONTEXTUAL_KEYWORDS` substring shortcut that fires before the TF-IDF cosine math. The plan body only described the TF-IDF half. Without the keyword shortcut, "Can you repeat that?" routes contextually only because TF-IDF + bigrams happen to land that way -- a fragile dependency on min_df, ngram_range, and stop words. The shortcut makes the verify deterministic.
- **Resolution:** Preserved the verbatim 15-phrase shortcut as a private constant `_CONTEXTUAL_KEYWORDS` and made `_classify_tfidf` consult it before doing TF-IDF math. Substring match on the lowercased query returns `("contextual", 0.95)` immediately.
- **File modified:** `pipeline/intent_router.py`
- **Commit:** `e7327ab`

### Auto-fixed Issues

None -- no bugs encountered, no blocking issues encountered, no architectural changes needed.

## Authentication gates

None encountered. The smoke verify deliberately runs without a `GROQ_API_KEY` to exercise the fallback path -- absence of the key is the expected gate-free state for this plan. Plan 05 (smoke test) and Phase 4 (eval) will need a real key configured.

## Known stubs

- `conversation_history` parameter on `classify()` is accepted but discarded (`del conversation_history`). This is an intentional Wave-2 stub: Phase 2 contextual handling will wire conversation context into the router prompt. Documented in the docstring; not a UI-rendering placeholder.
- No hardcoded empty data, no mock data, no "coming soon" / "TODO" strings reach the user-visible surface.

## Threat Flags

None. The router only adds outbound HTTPS to Groq (already documented in CONTEXT.md decisions and Plan 01's surface) and no new file paths, auth surfaces, or schema boundaries. The TF-IDF fallback is dependency-free of the network.

## Self-Check: PASSED

- `Final-Implementation/pipeline/intent_router.py` -- FOUND
- Commit `e7327ab` (Task 1, TF-IDF fallback) -- FOUND in `git log`
- Commit `bd0ea13` (Task 2, LLM CoT primary) -- FOUND in `git log`
- `from pipeline.intent_router import classify, IntentResult, PERSONAL_ANCHORS, CONTEXTUAL_ANCHORS, OPEN_DOMAIN_ANCHORS` -- importable (verified during Task 1 + Task 2 verifies prior to commit)
- All four `<verify>` blocks (Task 1 once, Task 2 three times) returned `OK` before their respective commits
- Plan-level smoke `classify('What is ALS?')` -- returns `{'intent_class': 'open-domain', ..., 'fallback_used': True, ...}` (recorded above)
