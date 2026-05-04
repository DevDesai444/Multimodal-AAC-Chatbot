"""In-memory bucket priors store. πb ∈ [0.5, 2.0]. +0.1 on accept, -0.05 on reject.

Designed for extension: BON-02 (Phase 3) will bolt session-preferred-response
embedding boosting onto this same surface, so do NOT couple the storage to
ChromaDB.
"""
from collections import defaultdict

from pipeline.config import (
    ACCEPT_DELTA,
    BUCKET_PRIOR_INIT,
    BUCKET_PRIOR_MAX,
    BUCKET_PRIOR_MIN,
    BUCKETS,
    REJECT_DELTA,
)


class BucketPriors:
    """Per-persona, per-bucket prior multiplier.

    Initial value is BUCKET_PRIOR_INIT (1.0) for any (persona, bucket) pair on
    first read. accept() bumps the prior by +ACCEPT_DELTA (clamped at
    BUCKET_PRIOR_MAX = 2.0); reject() subtracts REJECT_DELTA (clamped at
    BUCKET_PRIOR_MIN = 0.5). Storage is a nested dict, intentionally decoupled
    from ChromaDB so Phase 3 BON-02 can extend the API without refactoring.
    """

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
        """Return current prior for (persona_id, bucket); init to 1.0 if unseen."""
        self._ensure(persona_id, bucket)
        return self._priors[persona_id][bucket]

    def accept(self, persona_id: str, bucket: str) -> float:
        """Bump prior by +ACCEPT_DELTA, clamped at BUCKET_PRIOR_MAX."""
        self._ensure(persona_id, bucket)
        new_val = min(
            BUCKET_PRIOR_MAX,
            self._priors[persona_id][bucket] + ACCEPT_DELTA,
        )
        self._priors[persona_id][bucket] = new_val
        return new_val

    def reject(self, persona_id: str, bucket: str) -> float:
        """Subtract REJECT_DELTA from prior, clamped at BUCKET_PRIOR_MIN."""
        self._ensure(persona_id, bucket)
        new_val = max(
            BUCKET_PRIOR_MIN,
            self._priors[persona_id][bucket] - REJECT_DELTA,
        )
        self._priors[persona_id][bucket] = new_val
        return new_val

    def gaze_bump(self, persona_id: str, bucket: str) -> float:
        """BON-03: Hard-set prior for `bucket` to GAZE_PRIOR_BUMP (=2.0).

        Overrides accept/reject history — the gaze hit is a stronger signal.
        Subsequent respond() calls will gradually decay this back toward
        BUCKET_PRIOR_INIT via gaze_decay_step.

        The perception.config import lives INSIDE the method so importing
        pipeline.bucket_priors does NOT pull perception.config into
        sys.modules at module-import time (lazy-import discipline; see
        plan 03-03 acceptance criteria).
        """
        self._ensure(persona_id, bucket)
        from perception.config import GAZE_PRIOR_BUMP
        self._priors[persona_id][bucket] = GAZE_PRIOR_BUMP
        return GAZE_PRIOR_BUMP

    def gaze_decay_step(self, persona_id: str) -> dict[str, float]:
        """BON-03: Decay every >BUCKET_PRIOR_INIT prior by GAZE_DECAY (=0.1),
        floored at BUCKET_PRIOR_INIT.

        Called once per respond() invocation. Buckets at or below
        BUCKET_PRIOR_INIT are untouched — the natural recovery operates
        only on the gaze-bump tail (so accept/reject history stays
        independently controlled).

        Safe on an unseen persona: returns the all-init snapshot without
        raising (gaze events can fire before the persona's first respond()
        in a fresh session).

        Returns the post-decay snapshot of all 5 buckets.
        """
        from perception.config import GAZE_DECAY
        # Only iterate buckets that actually exist for this persona; do NOT
        # auto-init the rest (snapshot below handles defaulting).
        per = self._priors.get(persona_id, {})
        for b, v in list(per.items()):
            if v > BUCKET_PRIOR_INIT:
                per[b] = max(BUCKET_PRIOR_INIT, v - GAZE_DECAY)
        return self.snapshot(persona_id)

    def reset(self, persona_id: str | None = None) -> None:
        """Clear priors. With no persona_id, full reset; else just that persona."""
        if persona_id is None:
            self._priors.clear()
        else:
            self._priors.pop(persona_id, None)

    def snapshot(self, persona_id: str) -> dict[str, float]:
        """Return all 5 buckets' priors for a persona, defaulting unread ones to init."""
        return {
            b: self._priors[persona_id].get(b, BUCKET_PRIOR_INIT)
            for b in BUCKETS
        }


if __name__ == "__main__":
    # Sanity: round-trip the contract.
    bp = BucketPriors()
    assert bp.get("aac_user_01", "family") == 1.0
    assert abs(bp.accept("aac_user_01", "family") - 1.1) < 1e-9
    print("bucket_priors self-check OK")
