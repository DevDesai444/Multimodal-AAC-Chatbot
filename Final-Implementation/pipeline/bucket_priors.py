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
