"""ChromaDB-backed dense retrieval with bucket hinting and priors-aware merge.

Pipeline shape (this module owns retrieval; rerank lives in pipeline.reranker):
    ingest(persona_id) -> persists 5 collections under ./chroma_db/<folder_slug>/
    search(persona_id, query, top_k=5, priors=...) -> list[EvidenceItem]

Post-pivot Plan 02-07: the `persona_id` argument is renamed semantically to
`folder_slug` in docstrings and comments. The argument keyword stays
`persona_id` for backward compatibility with Phase 1 callsites (positional
in pipeline.orchestrator). The path-resolution code is unchanged: it
produces ./chroma_db/<slug>/ regardless of what string the caller passes,
so the 3 eval fixtures (`aac_user_0{1,2,3}`) and arbitrary user-bound
folder slugs (e.g. `dev-desai`, `myaac`) both flow through the same code.

Bucket-hinting keyword anchors below carry forward verbatim from Milestone 2's
TF-IDF anchor table so MEM-04 continuity is preserved.

The cross-encoder rerank is intentionally NOT inlined here; it lives in
pipeline.reranker and is invoked by the Plan 05 orchestrator.
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING

import chromadb
from chromadb.utils import embedding_functions

from pipeline import config
from pipeline.data_loader import load_memories
from pipeline.types import EvidenceItem

if TYPE_CHECKING:
    from pipeline.bucket_priors import BucketPriors


# ---------------------------------------------------------------------------
# Bucket-hinting keyword anchors (lifted verbatim from Milestone 2's TF-IDF
# anchor table; MEM-04 continuity requirement).
# ---------------------------------------------------------------------------
BUCKET_HINTS: dict[str, list[str]] = {
    "family":        ["wife", "husband", "spouse", "partner", "daughter", "son", "child",
                      "kid", "mother", "mom", "father", "dad", "brother", "sister",
                      "parent", "family", "pet", "dog", "cat"],
    "medical":       ["medication", "medicine", "drug", "doctor", "neurologist", "appointment",
                      "clinic", "hospital", "tube", "ventilator", "bipap", "peg", "diagnosis",
                      "symptom", "therapy", "directive", "medical"],
    "daily_routine": ["wake", "morning", "evening", "night", "bed", "sleep", "breakfast",
                      "lunch", "dinner", "feed", "schedule", "routine", "day", "weekday",
                      "weekend", "caregiver", "watch", "show"],
    "preferences":   ["like", "love", "favorite", "favourite", "music", "movie", "book",
                      "food", "team", "hobby", "enjoy", "prefer", "band", "song"],
    "social":        ["friend", "friends", "buddy", "best friend", "coworker", "colleague",
                      "neighbor", "neighbour", "group", "club", "social"],
}


# ---------------------------------------------------------------------------
# Path resolution
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parent.parent  # Final-Implementation/
_BGE_MODEL = "BAAI/bge-small-en-v1.5"


def _chroma_root_for(embedder_name: str) -> Path:
    """Pick the persistent root: chroma_db_bge/ for the bge ablation, chroma_db/ otherwise."""
    if embedder_name == _BGE_MODEL:
        return _PROJECT_ROOT / "chroma_db_bge"
    return _PROJECT_ROOT / "chroma_db"


def _persona_dir(persona_id: str, embedder_name: str) -> Path:
    """Return ./chroma_db/<folder_slug>/<embedder_subdir>/.

    Post-pivot Plan 02-07: the argument is named `persona_id` for backward
    compatibility but accepts ANY folder slug (the 3 eval-fixture slugs
    plus any user-bound folder slug from Plan 02-09). Path resolution is
    a single-segment join — identical behaviour pre- and post-pivot.
    """
    return _chroma_root_for(embedder_name) / persona_id


# ---------------------------------------------------------------------------
# Embedding-function cache. ChromaDB instantiates one underlying model per
# (model_name) so we cache by name to avoid reloading sentence-transformers.
# ---------------------------------------------------------------------------
_EF_CACHE: dict[str, embedding_functions.EmbeddingFunction] = {}


def _get_embedding_function(embedder_name: str):
    if embedder_name not in _EF_CACHE:
        _EF_CACHE[embedder_name] = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name=embedder_name
        )
    return _EF_CACHE[embedder_name]


# ---------------------------------------------------------------------------
# Ingest
# ---------------------------------------------------------------------------
def ingest(
    persona_id: str,
    *,
    force: bool = False,
    embedder_name: str | None = None,
) -> None:
    """Ingest a persona's memory docs into 5 ChromaDB collections.

    - One PersistentClient at ./chroma_db/<persona_id>/ (or
      ./chroma_db_bge/<persona_id>/ when embedder_name == BAAI/bge-small-en-v1.5).
    - Five collections, one per bucket name (config.BUCKETS).
    - Idempotent: if a collection already has the expected doc count and
      force is False, skip without re-embedding.
    """
    embedder_name = embedder_name or config.EMBEDDER
    persona_root = _persona_dir(persona_id, embedder_name)
    persona_root.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(path=str(persona_root))
    ef = _get_embedding_function(embedder_name)

    # Group docs by bucket
    docs = load_memories(persona_id)
    if not isinstance(docs, list):
        raise TypeError(
            f"Expected list of memory docs for {persona_id}, got {type(docs)}"
        )
    by_bucket: dict[str, list[dict]] = defaultdict(list)
    for d in docs:
        by_bucket[d["bucket"]].append(d)

    for bucket in config.BUCKETS:
        bucket_docs = by_bucket.get(bucket, [])
        expected = len(bucket_docs)

        coll = client.get_or_create_collection(name=bucket, embedding_function=ef)
        current = coll.count()

        if not force and current == expected and expected > 0:
            print(
                f"[ingest] persona={persona_id} bucket={bucket} skip "
                f"(already has {expected} docs)"
            )
            continue

        # Wipe-and-recreate so embeddings are clean (handles partial / stale state).
        if current > 0:
            client.delete_collection(bucket)
            coll = client.get_or_create_collection(name=bucket, embedding_function=ef)

        if expected == 0:
            print(
                f"[ingest] persona={persona_id} bucket={bucket} "
                f"empty bucket (no docs to add)"
            )
            continue

        coll.add(
            ids=[d["id"] for d in bucket_docs],
            documents=[d["text"] for d in bucket_docs],
        )
        print(
            f"[ingest] persona={persona_id} bucket={bucket} "
            f"added {expected} docs (embedder={embedder_name})"
        )


# ---------------------------------------------------------------------------
# Bucket hint resolution
# ---------------------------------------------------------------------------
def _matched_buckets(query: str) -> list[str]:
    """Return the list of bucket names whose hints whole-word-match the query.

    Uses re.search with \b word boundaries so 'tube' matches but 'youtube' does
    not. Multi-word hints like 'best friend' are still matched substring-style
    since \b on either side works for space-separated words.
    """
    q = query.lower()
    hits: list[str] = []
    for bucket, kws in BUCKET_HINTS.items():
        for kw in kws:
            if re.search(r"\b" + re.escape(kw) + r"\b", q):
                hits.append(bucket)
                break
    return hits


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def search(
    persona_id: str,
    query: str,
    *,
    top_k: int = config.K,
    priors: "BucketPriors | None" = None,
    embedder_name: str | None = None,
) -> list[EvidenceItem]:
    """Return up to top_k EvidenceItem dicts ordered by priors-scaled score (desc).

    Bucket hinting:
      - Lower-case the query and whole-word-match against BUCKET_HINTS.
      - Exactly one bucket matches -> search only that bucket.
      - Zero or 2+ matches          -> search all 5 buckets in parallel and
                                       merge by priors-scaled score.

    Score convention:
      score = (1.0 - cosine_distance) * priors.get(persona_id, bucket)
      Default prior is 1.0 when priors is None.
    """
    embedder_name = embedder_name or config.EMBEDDER
    persona_root = _persona_dir(persona_id, embedder_name)
    if not persona_root.exists():
        raise FileNotFoundError(
            f"chroma_db not built for persona {persona_id} at {persona_root}. "
            f"Run: python -m pipeline.retrieval --ingest"
        )

    client = chromadb.PersistentClient(path=str(persona_root))
    ef = _get_embedding_function(embedder_name)

    # Post-pivot: always search all 5 buckets. The bucket-hint becomes a
    # SOFT prior boost (HINT_BOOST) instead of a hard bucket filter. The
    # earlier "exactly one match → search only that bucket" logic created
    # a precision penalty when the LLM bucket_classifier (used at ingest
    # time post-pivot) disagreed with the keyword-based hint — e.g. for
    # the query "What time is your therapy?", "therapy" hint-matches the
    # medical bucket, but the actual therapy-schedule chunk lives in the
    # daily_routine bucket because it's a schedule. MEM-04 intent is
    # preserved as a score boost so hint-matched chunks still rank higher
    # in tied cases, but cross-bucket relevant chunks can no longer be
    # silently excluded.
    HINT_BOOST = 1.5
    hinted_buckets = set(_matched_buckets(query))
    targets = list(config.BUCKETS)

    candidates: list[EvidenceItem] = []
    for bucket in targets:
        try:
            coll = client.get_collection(name=bucket, embedding_function=ef)
        except Exception as exc:  # collection missing — surface clearly
            raise FileNotFoundError(
                f"chroma_db missing collection '{bucket}' for persona "
                f"{persona_id}. Run: python -m pipeline.retrieval --ingest"
            ) from exc

        if coll.count() == 0:
            continue

        n = min(top_k, coll.count())
        result = coll.query(query_texts=[query], n_results=n)

        # result["documents"][0] is the doc list for the (single) query.
        docs = result.get("documents", [[]])[0] or []
        distances = result.get("distances", [[]])[0] or []

        prior = priors.get(persona_id, bucket) if priors is not None else 1.0
        if bucket in hinted_buckets:
            prior *= HINT_BOOST
        for doc_text, dist in zip(docs, distances):
            score = (1.0 - float(dist)) * prior
            candidates.append({
                "bucket": bucket,
                "text": doc_text,
                "score": score,
            })

    candidates.sort(key=lambda c: c["score"], reverse=True)
    return candidates[:top_k]


def search_all_personas(
    query: str,
    *,
    top_k: int = config.K,
    embedder_name: str | None = None,
) -> dict[str, list[EvidenceItem]]:
    """PHASE-4-EVAL-ONLY convenience helper.

    Iterates `pipeline.config.PERSONA_IDS` (the 3 eval-fixture slugs) and
    runs search() on each. Post-pivot Plan 02-07: this function is NO LONGER
    used by the Streamlit app — the runtime folder picker (Plan 02-09)
    operates on a single user-bound folder slug. Kept here so Phase 4
    eval scripts that iterate the 3 fixture folders continue working.

    No priors applied.
    """
    return {
        slug: search(slug, query, top_k=top_k, embedder_name=embedder_name)
        for slug in config.PERSONA_IDS
    }


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Phase 1 retrieval CLI")
    parser.add_argument("--ingest", action="store_true", help="Ingest all 3 eval-fixture personas")
    parser.add_argument("--force", action="store_true", help="Wipe and re-ingest")
    parser.add_argument(
        "--embedder",
        default=None,
        help="Override embedder name (e.g. BAAI/bge-small-en-v1.5)",
    )
    parser.add_argument(
        "--folder",
        default=None,
        help="Single folder slug to ingest (post-pivot — bypasses the 3-fixture loop). "
             "Use pipeline.ingest.ingest_folder for arbitrary user folders outside data/.",
    )
    args = parser.parse_args()

    if args.ingest:
        if args.folder:
            ingest(args.folder, force=args.force, embedder_name=args.embedder)
        else:
            for pid in config.PERSONA_IDS:
                ingest(pid, force=args.force, embedder_name=args.embedder)
        print("[ingest] done")
    else:
        parser.print_help()
