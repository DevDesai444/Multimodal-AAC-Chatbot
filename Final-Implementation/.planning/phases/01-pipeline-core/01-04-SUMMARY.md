---
phase: 01-pipeline-core
plan: 04
subsystem: generation
tags: [generation, prompt, cue, groq, llm-client]
requires:
  - "01-01-PLAN (config constants, EvidenceItem TypedDict, llm_client.chat_completion)"
provides:
  - "pipeline.cue_resolver.resolve_cue (persona cue → constraint string)"
  - "pipeline.prompt_composer.compose_prompt (M2 SYSTEM/USER layout with cue_constraint slot)"
  - "pipeline.prompt_composer.format_evidence (top-3 cap; no-evidence variant)"
  - "pipeline.prompt_composer.format_history (last CONV_WINDOW=4 turns)"
  - "pipeline.generation.generate_three_candidates (3 candidates, T=[0.4, 0.7, 0.7], max_tokens=120)"
  - "pipeline.generation.GenerationResult TypedDict (candidates, total_latency_ms, prompt_tokens, completion_tokens)"
affects: []
tech_stack:
  added: []
  patterns:
    - "Per-candidate exception isolation: catching at each chat_completion call so a single failure replaces only that candidate with a sentinel string ('[generation unavailable]') instead of bubbling up"
    - "Sequential mixed-temperature sampling: 1×T=0.4 + 2×T=0.7 in three sequential calls (parallel-call deferred to Phase 4 if needed)"
    - "Module-namespace patching for tests: stubs replace pipeline.generation.chat_completion (the imported symbol), not pipeline.llm_client.chat_completion (the source) — required because of `from pipeline.llm_client import chat_completion`"
key_files:
  created:
    - "Final-Implementation/pipeline/cue_resolver.py"
    - "Final-Implementation/pipeline/prompt_composer.py"
    - "Final-Implementation/pipeline/generation.py"
  modified: []
decisions:
  - "_FALLBACK_CANDIDATE = '[generation unavailable]' — chosen as a sentinel string (not a polite-text fallback like 'Sorry, I cannot answer right now') so the orchestrator's smoke test can detect the failure case unambiguously while the user-facing wording stays neutral. The orchestrator (Plan 05) is free to swap it for persona-aware text, but the contract is: always exactly 3 strings, never an exception."
  - "Mixed-temperature schedule [0.4, 0.7, 0.7] is hard-coded in generate_three_candidates rather than parameterized — Phase 1 has no use case for runtime temperature tuning, and the values are pinned in CONTEXT.md <decisions> 'Generation (GEN)'."
  - "compose_prompt takes evidence as a parameter (does NOT call retrieval). Keeps the composer pure and synchronous — orchestrator (Plan 05) is the only place where retrieval-output and prompt-input meet."
  - "no_evidence is an explicit kwarg, not derived from `len(evidence) == 0`. The EVIDENCE_FLOOR rule (top-1 score < 0.15) means a non-empty evidence list can still trigger the no-evidence string; that decision lives in the orchestrator."
  - "Conversation-history role labels stay as 'partner' / 'user' (not OpenAI-style 'assistant' / 'user'). The M2 prompt was a flat string; preserving the labels keeps baseline-vs-Phase-3 deltas comparable for the paper."
  - "DO NOT add the BON-01 latency-fallback / tier-2 model. Phase 1 timeout is 8s per call (one bump from the llm_client default of 5s, accommodating 3 sequential calls under the 5s LATENCY_BUDGET_MS); the orchestrator surfaces total wall-clock and the smoke test asserts <budget."
metrics:
  duration_minutes: ~5
  tasks_completed: 3
  files_created: 3
  commits: 3
  completed_date: "2026-05-01"
---

# Phase 01 Plan 04: Cue Resolver + Prompt Composer + 3-Candidate Generation — Wave 2 Summary

**One-liner:** Three importable modules wiring the persona cue → constraint string, the exact Milestone 2 SYSTEM/USER prompt layout, and the 3-candidate mixed-temperature Groq generation step — all with `from pipeline.llm_client import chat_completion` plumbed and per-candidate failure isolation; closes GEN-01..04 in one self-contained Wave 2 plan.

## What was built

This plan ships the generation half of the Phase 1 pipeline. Three tasks, three commits, no deviations. The composer was deliberately kept pure (no retrieval imports — evidence comes in as a parameter), so the orchestrator (Plan 05) is the only place where retrieval and prompt composition meet.

### Task ledger

| Task | Name                                                                  | Commit    | Notable artifacts                                                                          |
|------|-----------------------------------------------------------------------|-----------|--------------------------------------------------------------------------------------------|
| 1    | pipeline/cue_resolver.py (persona cue → constraint string)            | `e84a982` | `resolve_cue(profile, cue_event) -> str`, `DEFAULT_CONSTRAINT = "no additional constraint"` |
| 2    | pipeline/prompt_composer.py (exact M2 layout + no-evidence variant)   | `cf2ffbe` | `compose_prompt`, `format_evidence`, `format_history` with CONV_WINDOW=4 truncation         |
| 3    | pipeline/generation.py (3 candidates, mixed temps, defensive fallback) | `c28211f` | `generate_three_candidates`, `GenerationResult` TypedDict, `_FALLBACK_CANDIDATE` sentinel   |

## Sample SYSTEM and USER strings (`aac_user_01`)

Captured at runtime via `pipeline.prompt_composer.compose_prompt` with cue=`thumbs_up`, three retrieved-evidence items, two history turns, and the partner query `"What time is your therapy today?"`:

**SYSTEM:**

```
You are an AAC assistant for Alex Carter, 34, ALS (Amyotrophic Lateral Sclerosis), diagnosed 2021.
Style: short and humorous, uses sarcasm, dislikes being spoken to like a patient.
Speak as Alex Carter in first person.
affirmative - boost positive tone
```

**USER:**

```
## Retrieved evidence:
1. Alex has tube feed at 8am, 1pm, 6pm.
2. Alex sees PT Tuesdays at 2pm.
3. Alex wife Sam usually drives him.
## Conversation context:
- partner: How are you?
- user: OK, a bit tired.
## Partner says: What time is your therapy today?
Respond as Alex Carter.
```

The cue_constraint (`affirmative - boost positive tone`) is the last line of the SYSTEM block, exactly as the M2 baseline placed it; the paper attributes the cue→tone alignment to that placement.

**No-evidence variant:** When `no_evidence=True` (open-domain or EVIDENCE_FLOOR triggered) the `## Retrieved evidence:` section is replaced with the literal:

```
## Retrieved evidence:
None — answer from general knowledge only and acknowledge the absence of personal context.
```

When `conversation_history` is empty/None, `## Conversation context:` shows `(no prior turns)`.

## `_FALLBACK_CANDIDATE` and rationale

```python
_FALLBACK_CANDIDATE = "[generation unavailable]"
```

**Why a sentinel string instead of an exception:**
- The orchestrator's contract (per CONTEXT.md `<decisions>` "Top-level orchestrator") guarantees `candidates: [str, str, str]` in the `RespondResult`. Bubbling an exception would force the orchestrator to inject a fallback for the same case the generator already knows about — duplicate logic.
- The smoke test can unambiguously detect the failure case by string-matching this sentinel, which would not be possible if we used a friendly persona-voiced fallback.
- `_logger.warning` still fires per-failure with `(type, message)`, so the failure is observable in stderr and (transitively) in any log capture configured by the test runner.

The orchestrator (Plan 05) is free to swap the sentinel for persona-aware text when surfacing to the UI, but the contract — always exactly 3 strings, never an exception — holds at the `pipeline.generation` boundary.

## Per-call latency observation (one persona, stubbed `chat_completion`)

Real Groq calls were not made (no `GROQ_API_KEY` invocation in this plan; that's Plan 05's smoke test). With a stub returning 50ms simulated latency per call, the wall-clock for one persona's three sequential calls measured 154ms (3 × ~50ms + serial overhead), with `prompt_tokens=126` and `completion_tokens=54` aggregated across the three calls.

The `llm_client` JSONL writer at `outputs/run.log` records per-call `latency_ms`, `prompt_tokens`, and `completion_tokens` per Plan 01's contract — `pipeline.generation` is intentionally a thin wrapper that aggregates these into `GenerationResult.total_latency_ms` (wall-clock across all 3 calls).

For real Groq `llama-3.1-8b-instant` calls (300-700ms typical for 120-token completions), the 3-call wall-clock is expected to sit around 1-2s. The 8s per-call timeout chosen here gives generous headroom inside the overall <5s budget; if a single call hits the 8s ceiling the budget is already blown and BON-01 (Phase 3) will route to a faster tier — out of scope for Phase 1.

## Verification record

All three tasks' verify blocks ran green before commit. Plan-level overall checks performed:

```
$ python3 -c "from pipeline.cue_resolver import resolve_cue; from pipeline.prompt_composer import compose_prompt; from pipeline.generation import generate_three_candidates; print('OK')"
OK
```

Specific contracts verified:

- `resolve_cue(profile, "thumbs_up")` for `aac_user_01` → `"affirmative - boost positive tone"`
- `resolve_cue(profile, "head_shake")` → `"no - politely decline or correct"`
- `resolve_cue(profile, "neutral")` → `"no additional constraint"`
- `resolve_cue(profile, None | "" | "shrug")` → `DEFAULT_CONSTRAINT`
- `resolve_cue({"name": "X"}, "thumbs_up")` → `DEFAULT_CONSTRAINT` (profile missing `cue_calibration`)
- `compose_prompt(...)` for two-evidence + two-history call: SYSTEM contains `Alex Carter`, `34`, `ALS`, `first person`, cue constraint; USER contains evidence section, history section with `partner: How are you?`, `## Partner says: ...`, `Respond as Alex Carter.`
- `compose_prompt(no_evidence=True, evidence=[], conversation_history=None)`: USER contains `None — answer from general knowledge only` and `(no prior turns)`
- `format_history` with 10-turn input → only last 4 turns (`t6`–`t9`) appear
- `generate_three_candidates` signature is exactly `(system_message, user_message)`
- All 3 LLM calls failing → 3 × `[generation unavailable]`, `prompt_tokens=0`, `completion_tokens=0`
- Stubbed `chat_completion` records temperatures `[0.4, 0.7, 0.7]` and `max_tokens=120` for all three calls; tokens aggregate to `prompt=30, completion=15` for `(10, 5)`-token-per-call stub

## Deviations from Plan

None — plan executed exactly as written. Wave 2 path-translation rules from the executor's `<critical_path_resolution>` block were applied (cwd is `Final-Implementation/`, not the parent), but no logical changes to the plan content. The Task 3 verify scripts already correctly stub `gen_mod.chat_completion` (not `lc.chat_completion`) — required because `pipeline.generation` uses `from pipeline.llm_client import chat_completion`, so the symbol lives in `pipeline.generation`'s namespace.

`python3` (not `python`) was used per the host's available interpreter (3.11.3, established in Wave 1).

## Authentication gates

None encountered. This plan never invokes `chat_completion` against real Groq — all verify blocks stub it. The `GROQ_API_KEY` gate fires only at runtime in Plan 05 (orchestrator smoke test) when a real call is attempted.

## Known stubs

`_FALLBACK_CANDIDATE = "[generation unavailable]"` is a **defensive runtime fallback**, not a stub: it only appears when the underlying LLM call raises. The intentional behavior is documented in `<decisions>` above and is part of the plan's contract (`must_haves.truths` line 6 of the PLAN frontmatter). No "TODO" / "coming soon" placeholders, no hardcoded empty data structures flowing to UI rendering.

## Threat Flags

None. This plan adds no new network endpoints, auth paths, file-access patterns, or schema changes at trust boundaries beyond what Plan 01 (`llm_client`) already established. Outbound HTTPS to Groq's API is the existing Phase 1 surface; no new trust boundary introduced here.

## Self-Check: PASSED

- `Final-Implementation/pipeline/cue_resolver.py` — FOUND
- `Final-Implementation/pipeline/prompt_composer.py` — FOUND
- `Final-Implementation/pipeline/generation.py` — FOUND
- Commit `e84a982` (Task 1) — FOUND in `git log`
- Commit `cf2ffbe` (Task 2) — FOUND in `git log`
- Commit `c28211f` (Task 3) — FOUND in `git log`
- No reference to `Multimodal AAC Implementation/` in any created file (`grep` returned no matches)
- All `must_haves.truths` lines from PLAN frontmatter verified at runtime (see Verification record above)
