"""Phase 1 configuration constants. Single source of truth for all tunables.

Values are pinned verbatim from .planning/phases/01-pipeline-core/01-CONTEXT.md
<specifics>. Downstream plans (retrieval, intent router, generation,
orchestrator) import from this module rather than re-deriving values.
"""

BUCKETS = ["family", "medical", "daily_routine", "preferences", "social"]

# PERSONA_IDS (post-pivot Plan 02-07): retained as a Phase-4-eval-only
# constant. The post-pivot product surface is folder-driven — the Streamlit
# app (Plan 02-09) reads the bound folder slug from `.streamlit/folder_history.json`
# at runtime, NOT from this list. The orchestrator's allowlist guard against
# this constant has been REMOVED (see pipeline/orchestrator.py post-Task-2).
# Keep this constant in place so the Phase 4 eval harness +
# `pipeline.retrieval.search_all_personas` + the
# `python -m pipeline.retrieval --ingest` CLI continue to find the 3
# fixture folders by their canonical slug.
PERSONA_IDS = ["aac_user_01", "aac_user_02", "aac_user_03"]
CUE_LABELS = ["thumbs_up", "thumbs_down", "head_nod_neg", "smile", "head_shake", "frown", "neutral"]

K = 8
RERANK_TOP = 3
EVIDENCE_FLOOR = -3.0
BUCKET_PRIOR_INIT = 1.0
BUCKET_PRIOR_MIN = 0.5
BUCKET_PRIOR_MAX = 2.0
ACCEPT_DELTA = 0.1
REJECT_DELTA = 0.05
GEN_TEMP_PRIMARY = 0.4
GEN_TEMP_DIVERSE = 0.7
MAX_TOKENS = 120
CONV_WINDOW = 4
TFIDF_TAU = 0.125

LLM_MODEL = "llama-3.1-8b-instant"
FALLBACK_LLM_MODEL = "llama-3.2-3b-instant"
EMBEDDER = "sentence-transformers/all-MiniLM-L6-v2"
EMBEDDER_ABLATION = "BAAI/bge-small-en-v1.5"
RERANKER = "cross-encoder/ms-marco-MiniLM-L-6-v2"

CHROMA_DIR = "./chroma_db"
RUN_LOG_PATH = "./outputs/run.log"
LATENCY_BUDGET_MS = 5000

# ---- Phase 3 BON-02: candidate-selection feedback (per CONTEXT.md D-decisions) ----
BON_FEEDBACK_ALPHA = 0.15        # boost weight: rerank_score += alpha * max_cosine(response_emb, session_preferred_responses)
BON_FEEDBACK_MAX_PAIRS = 10      # prune session_preferred to last N (query_emb, response_emb) pairs
