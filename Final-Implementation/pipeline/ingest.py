"""Folder-driven ingest orchestration (Plan 02-06; D-11..D-14).

Single public entrypoint:
    ingest_folder(abs_path, folder_slug, *, embedder_name=None, progress_cb=None) -> IngestResult

Walks the user folder, dispatches each supported file (.pdf .txt .md .json .docx)
to its chunker (pipeline.chunkers), classifies bucket=None chunks via Groq
(pipeline.bucket_classifier.classify_chunk), embeds them via the same
SentenceTransformer ChromaDB embedding function used by Phase 1 retrieval,
and writes them into 5 per-folder collections at ./chroma_db/<folder_slug>/.

Surfaces phased progress (D-12) via a `progress_cb(IngestProgress)` callback.
The Streamlit caller (Plan 02-09) uses progress_cb for ergonomics with
st.progress; pure-Python tests can pass `events.append`.

D-13: persists per-file sha256 + per-chunk bucket in <abs_path>/.aac_index.json
so re-opens (same folder, unchanged files) skip chunking + classifying entirely.

D-14: subfolder names are NOT used as bucket names. The walker descends
recursively; subfolders are just-more-sources.

REQ-IDs: post-pivot UI-04 robustness (the partner-input form's retrieval
depends on every bound folder having a populated chroma_db collection set).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, List, Optional

from pipeline.bucket_classifier import classify_chunk
from pipeline.chunkers import (
    ChunkRecord,
    SUPPORTED_EXTS,
    get_chunker_for,
)
from pipeline.config import BUCKETS, EMBEDDER

_logger = logging.getLogger("pipeline.ingest")

# .aac_index.json constants ---------------------------------------------
INDEX_FILENAME = ".aac_index.json"
INDEX_SCHEMA_VERSION = 1


# ---- Public types -----------------------------------------------------

class IngestPhase(str, Enum):
    READING = "reading"
    CHUNKING = "chunking"
    CLASSIFYING = "classifying"
    EMBEDDING = "embedding"
    PERSISTING = "persisting"
    DONE = "done"


@dataclass
class IngestProgress:
    phase: IngestPhase
    detail: str  # human-readable; Streamlit surfaces verbatim
    pct: float   # 0.0 .. 1.0

    def as_dict(self) -> dict:
        return {"phase": self.phase.value, "detail": self.detail, "pct": self.pct}


@dataclass
class IngestResult:
    folder_slug: str
    abs_path: str
    file_count: int
    chunk_count: int
    classified_count: int
    cached_chunk_count: int
    collections_written: List[str] = field(default_factory=list)


# ---- Public entrypoint ------------------------------------------------

def ingest_folder(
    abs_path: str,
    folder_slug: str,
    *,
    embedder_name: Optional[str] = None,
    progress_cb: Optional[Callable[[IngestProgress], None]] = None,
) -> IngestResult:
    """Ingest every supported file in `abs_path` into ./chroma_db/<folder_slug>/.

    See module docstring for D-11..D-14 + UI progress contract.
    """
    embedder_name = embedder_name or EMBEDDER
    folder = Path(abs_path).resolve()
    if not folder.is_dir():
        raise FileNotFoundError(f"ingest_folder: not a directory: {folder}")

    def _emit(p: IngestProgress) -> None:
        if progress_cb is not None:
            try:
                progress_cb(p)
            except Exception:
                pass  # never let UI callback break ingest

    # ---- 1. Walk + collect supported files ---------------------------
    files = _walk_supported_files(folder)
    _emit(IngestProgress(IngestPhase.READING, f"Reading {len(files)} files…", 0.05))

    if not files:
        _emit(IngestProgress(IngestPhase.DONE, "No supported documents found.", 1.0))
        return IngestResult(
            folder_slug=folder_slug,
            abs_path=str(folder),
            file_count=0,
            chunk_count=0,
            classified_count=0,
            cached_chunk_count=0,
            collections_written=[],
        )

    # ---- 2. Load .aac_index.json cache -------------------------------
    cache = _load_index(folder)

    # ---- 3. Chunking (with cache hits) -------------------------------
    _emit(IngestProgress(IngestPhase.CHUNKING, "Chunking…", 0.30))

    # Each item is a dict with keys: file, page, bucket, text, _id (str)
    fresh_chunks: List[dict] = []
    cached_chunks: List[dict] = []
    next_id = _next_chunk_id_seed(cache)
    new_files_index: dict = {}

    for file_path in files:
        rel_name = file_path.name
        digest = _sha256_of(file_path)
        cached_entry = cache.get("files", {}).get(rel_name)

        if cached_entry and cached_entry.get("sha256") == digest:
            # Cache hit: reuse all chunks for this file
            for cid in cached_entry.get("chunk_ids", []):
                rec = cache.get("chunks", {}).get(cid)
                if rec is None:
                    continue
                cached_chunks.append({
                    "_id": cid,
                    "file": rec["file"],
                    "page": rec.get("page"),
                    "bucket": rec["bucket"],
                    "text": rec["text"],
                })
            new_files_index[rel_name] = {
                "sha256": digest,
                "chunk_ids": list(cached_entry.get("chunk_ids", [])),
            }
            continue

        # Cache miss: chunk this file
        chunker = get_chunker_for(file_path.suffix.lower())
        if chunker is None:
            continue
        new_chunk_ids: List[str] = []
        try:
            chunk_iter = chunker(file_path)
        except Exception as exc:
            _logger.warning(
                "Chunker for %s raised %s; skipping file", file_path, exc,
            )
            continue
        for chunk in chunk_iter:
            cid = f"c{next_id:06d}"
            next_id += 1
            fresh_chunks.append({
                "_id": cid,
                "file": chunk["file"],
                "page": chunk.get("page"),
                "bucket": chunk.get("bucket"),
                "text": chunk["text"],
            })
            new_chunk_ids.append(cid)
        new_files_index[rel_name] = {
            "sha256": digest,
            "chunk_ids": new_chunk_ids,
        }

    # ---- 4. Classify bucket=None chunks via Groq ---------------------
    _emit(IngestProgress(
        IngestPhase.CLASSIFYING, "Classifying buckets via Groq…", 0.55,
    ))
    classified_count = 0
    for ch in fresh_chunks:
        if ch.get("bucket") is None:
            ch["bucket"] = classify_chunk(ch["text"])
            classified_count += 1

    # ---- 5. Embed + persist into per-folder ChromaDB -----------------
    all_chunks: List[dict] = list(fresh_chunks) + list(cached_chunks)
    chunk_count = len(all_chunks)
    _emit(IngestProgress(
        IngestPhase.EMBEDDING, f"Embedding {chunk_count} chunks…", 0.75,
    ))

    _emit(IngestProgress(IngestPhase.PERSISTING, "Persisting to ChromaDB…", 0.92))
    collections_written = _persist_to_chromadb(
        folder_slug=folder_slug,
        chunks=all_chunks,
        embedder_name=embedder_name,
    )

    # ---- 6. Write the .aac_index.json cache --------------------------
    new_chunks_section: dict = {}
    for ch in fresh_chunks:
        new_chunks_section[ch["_id"]] = {
            "file": ch["file"],
            "page": ch.get("page"),
            "bucket": ch["bucket"],
            "text": ch["text"],
        }
    for ch in cached_chunks:
        new_chunks_section[ch["_id"]] = {
            "file": ch["file"],
            "page": ch.get("page"),
            "bucket": ch["bucket"],
            "text": ch["text"],
        }

    new_index = {
        "schema_version": INDEX_SCHEMA_VERSION,
        "ingested_at_iso": dt.datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
        "files": new_files_index,
        "chunks": new_chunks_section,
    }
    _atomic_write_json(folder / INDEX_FILENAME, new_index)

    _emit(IngestProgress(
        IngestPhase.DONE,
        f"Indexed {chunk_count} chunks across {len(files)} files.",
        1.0,
    ))

    return IngestResult(
        folder_slug=folder_slug,
        abs_path=str(folder),
        file_count=len(files),
        chunk_count=chunk_count,
        classified_count=classified_count,
        cached_chunk_count=len(cached_chunks),
        collections_written=collections_written,
    )


# ---- Internals --------------------------------------------------------

def _walk_supported_files(folder: Path) -> List[Path]:
    """Recursive walk; returns supported files in deterministic (sorted) order.

    Skips hidden files (incl. the .aac_index.json cache itself).
    """
    out: List[Path] = []
    for p in sorted(folder.rglob("*")):
        if not p.is_file():
            continue
        if p.name.startswith("."):
            continue
        if p.suffix.lower() in SUPPORTED_EXTS:
            out.append(p)
    return out


def _sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_index(folder: Path) -> dict:
    p = folder / INDEX_FILENAME
    if not p.exists():
        return {"schema_version": INDEX_SCHEMA_VERSION, "files": {}, "chunks": {}}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        _logger.warning("Failed to load %s (%s); treating as empty cache", p, e)
        return {"schema_version": INDEX_SCHEMA_VERSION, "files": {}, "chunks": {}}
    if data.get("schema_version") != INDEX_SCHEMA_VERSION:
        _logger.warning(
            "Index schema_version mismatch in %s (%r); treating as empty cache",
            p, data.get("schema_version"),
        )
        return {"schema_version": INDEX_SCHEMA_VERSION, "files": {}, "chunks": {}}
    if not isinstance(data.get("files"), dict) or not isinstance(data.get("chunks"), dict):
        _logger.warning(
            "Index %s missing files/chunks dicts; treating as empty cache", p,
        )
        return {"schema_version": INDEX_SCHEMA_VERSION, "files": {}, "chunks": {}}
    return data


def _next_chunk_id_seed(cache: dict) -> int:
    """Highest existing chunk-id integer + 1 (so new ids never collide)."""
    max_id = 0
    for cid in cache.get("chunks", {}).keys():
        if isinstance(cid, str) and cid.startswith("c"):
            try:
                max_id = max(max_id, int(cid[1:]))
            except ValueError:
                continue
    return max_id + 1


def _persist_to_chromadb(
    folder_slug: str,
    chunks: list,
    embedder_name: str,
) -> List[str]:
    """Write chunks into 5 per-bucket collections at ./chroma_db/<folder_slug>/.

    Mirrors pipeline.retrieval.ingest's pattern (idempotent: skip a bucket whose
    count already matches expected). One PersistentClient per folder per D-11.
    Replicates the layout — does NOT import retrieval._persona_dir (Plan 02-07
    sibling owns that rename; we stay consume-only on the existing surface).
    """
    import chromadb
    from chromadb.utils import embedding_functions

    project_root = Path(__file__).resolve().parent.parent
    folder_root = project_root / "chroma_db" / folder_slug
    folder_root.mkdir(parents=True, exist_ok=True)

    client = chromadb.PersistentClient(path=str(folder_root))
    ef = embedding_functions.SentenceTransformerEmbeddingFunction(model_name=embedder_name)

    # Group chunks by bucket
    by_bucket: dict[str, list[dict]] = {b: [] for b in BUCKETS}
    for ch in chunks:
        b = ch.get("bucket")
        if b in by_bucket:
            by_bucket[b].append(ch)

    written: List[str] = []
    for bucket in BUCKETS:
        bucket_chunks = by_bucket[bucket]
        expected = len(bucket_chunks)
        if expected == 0:
            continue
        coll = client.get_or_create_collection(name=bucket, embedding_function=ef)
        current = coll.count()
        if current == expected:
            written.append(bucket)  # collection exists at the right size
            continue
        if current > 0:
            client.delete_collection(bucket)
            coll = client.get_or_create_collection(name=bucket, embedding_function=ef)

        ids = [ch["_id"] for ch in bucket_chunks]
        documents = [ch["text"] for ch in bucket_chunks]
        metadatas = [
            {
                "file": ch.get("file") or "",
                "page": ch.get("page") if ch.get("page") is not None else -1,
            }
            for ch in bucket_chunks
        ]
        coll.add(ids=ids, documents=documents, metadatas=metadatas)
        written.append(bucket)

    return written


def _atomic_write_json(path: Path, data: dict) -> None:
    """Write data to path via a tmp + rename for atomicity."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


__all__ = [
    "INDEX_FILENAME",
    "INDEX_SCHEMA_VERSION",
    "IngestPhase",
    "IngestProgress",
    "IngestResult",
    "ingest_folder",
]
