"""Phase 4 single-command orchestrator: ``python -m eval``.

Runs the full sweep in sequence:
    1. eval.run_eval.main()    -> outputs/phase3_results.json
    2. eval.ablations.main()   -> outputs/ablations.json
    3. eval.plots.main()       -> outputs/*.png  (4 PNGs)

Each step exits 0 on success; non-zero short-circuits the chain. Total
wall time per CONTEXT.md <decisions> is 15-20 min on a Groq-healthy
machine (60-query sweep + 4 ablations + plot rendering).

CLI flags::

    python -m eval                            # full sweep
    python -m eval --skip ablations           # run_eval + plots only
    python -m eval --skip run_eval            # use existing JSON; ablations + plots
    python -m eval --skip run_eval,ablations  # plots-only (re-render from existing JSON)

Lazy-import discipline: the per-step ``main`` is imported INSIDE the
dispatch loop body so a fresh ``import eval.__main__`` (or
``python -m eval --help``) does NOT pull pipeline.orchestrator,
sentence_transformers, torch, or matplotlib. Each step's heavy import
cost is paid only when that step runs. ``--skip run_eval,ablations,plots``
runs no step and pulls no heavy module — useful for the orchestrator's
own smoke tests.
"""
from __future__ import annotations

import argparse
import sys
import time


def main() -> int:
    """Sequentially run run_eval -> ablations -> plots; short-circuit on failure.

    Each step's ``main()`` is imported lazily INSIDE the loop so a
    failure (or an explicit ``--skip``) short-circuits before the next
    step's heavy imports. ``SystemExit`` from a step's ``main()`` is
    caught and converted to a return-code check; an unexpected exception
    is logged and returns rc=1.

    Returns 0 on success, non-zero on any step failure.
    """
    parser = argparse.ArgumentParser(description="Phase 4 full eval sweep")
    parser.add_argument(
        "--skip", type=str, default="",
        help="Comma-separated steps to skip: {run_eval, ablations, plots}",
    )
    args = parser.parse_args()
    skip = {x.strip().lower() for x in args.skip.split(",") if x.strip()}

    t0 = time.perf_counter()
    steps = [
        ("run_eval", "eval.run_eval"),
        ("ablations", "eval.ablations"),
        ("plots", "eval.plots"),
    ]
    for step_name, _mod_name in steps:
        if step_name in skip:
            print(f"[SKIP] {step_name}")
            continue
        print(f"\n[STEP] {step_name} ...")
        t_step = time.perf_counter()
        # Import + dispatch inline so a failure in one step doesn't crash
        # the orchestrator with a stack-traceless RuntimeError, AND so
        # heavy modules (matplotlib, sentence_transformers, torch) are
        # not imported when their step is skipped.
        try:
            if step_name == "run_eval":
                from eval.run_eval import main as step_main
            elif step_name == "ablations":
                from eval.ablations import main as step_main
            elif step_name == "plots":
                from eval.plots import main as step_main
            else:
                raise ValueError(f"unknown step {step_name!r}")
            rc = step_main()
        except SystemExit as e:
            # run_eval.main / ablations.main / plots.main may call
            # sys.exit() from a __main__ block; treat that as the rc.
            rc = int(e.code or 0)
        except Exception as e:
            print(f"[FAIL] {step_name}: {type(e).__name__}: {e}")
            return 1
        wall_step = time.perf_counter() - t_step
        if rc != 0:
            print(f"[FAIL] {step_name} exited {rc} after {wall_step:.1f} s")
            return rc
        print(f"[OK] {step_name} done in {wall_step:.1f} s")

    wall_total = time.perf_counter() - t0
    print(f"\n=== PHASE 4 EVAL COMPLETE ===")
    print(f"Total wall time: {wall_total:.1f} s ({wall_total / 60:.1f} min)")
    print(f"WALL_TIME={wall_total:.1f} s")
    if wall_total > 20 * 60:
        print(
            f"WARNING: total wall time {wall_total / 60:.1f} min exceeds the "
            f"20-min budget from CONTEXT.md"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
