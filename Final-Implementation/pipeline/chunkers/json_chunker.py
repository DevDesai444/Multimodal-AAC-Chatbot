"""JSON chunker with M2-schema fast-path (Plan 02-05; D-10b).

The M2 schema is the shape used by Milestone 2's `data/all_memories.json`
and the post-pivot `data/<slug>/memories.json` fixtures (Plan 02-02). It
is exactly one of these THREE shapes, all yielding chunks with the bucket
attribute carried VERBATIM from the input (bypassing LLM classification):

  shape A: top-level list[dict] where every dict has keys
           {bucket, text, id} and bucket is in pipeline.config.BUCKETS
  shape B: top-level dict[str, list[dict]] where the inner lists are
           shape A (legacy data/all_memories.json layout — keys are
           persona_ids, values are bucket-tagged docs)
  shape C: top-level dict[str, list[dict]] where the OUTER keys are
           bucket names from pipeline.config.BUCKETS and the inner dicts
           need not carry their own `bucket` field

Anything else falls through to the GENERIC path: top-level values are
flattened to text, each becomes one chunk with bucket=None (so the
bucket_classifier can label it via Groq downstream).
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, Iterable, List, Optional

from pipeline.chunkers import ChunkRecord
from pipeline.chunkers.text_chunker import _window_tokens
from pipeline.config import BUCKETS

_logger = logging.getLogger("pipeline.chunkers.json_chunker")
_BUCKETS_SET = frozenset(BUCKETS)


def chunk_json(path: Path) -> Iterable[ChunkRecord]:
    name = path.name
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        _logger.warning("Failed to parse JSON %s: %s; skipping file", path, e)
        return

    fast_chunks = _try_m2_fast_path(name, data)
    if fast_chunks is not None:
        yield from fast_chunks
        return

    yield from _generic_json_chunks(name, data)


def _try_m2_fast_path(filename: str, data: Any) -> Optional[List[ChunkRecord]]:
    """Return chunks if `data` matches one of the 3 M2 shapes, else None."""
    out: List[ChunkRecord] = []

    # Shape A: top-level list[{bucket, text, id}]
    if isinstance(data, list) and data and all(_is_m2_doc(d) for d in data):
        for d in data:
            out.append(ChunkRecord(
                file=filename, page=None,
                bucket=d["bucket"], text=str(d["text"]),
            ))
        return out

    # Shape B / C: top-level dict
    if isinstance(data, dict) and data and all(isinstance(v, list) for v in data.values()):
        # Shape C: outer keys are buckets
        if set(data.keys()).issubset(_BUCKETS_SET):
            for bucket, lst in data.items():
                for d in lst:
                    if not isinstance(d, dict) or "text" not in d:
                        return None
                    out.append(ChunkRecord(
                        file=filename, page=None,
                        bucket=bucket, text=str(d["text"]),
                    ))
            return out
        # Shape B: outer keys are arbitrary strings; inner dicts carry bucket
        if all(all(_is_m2_doc(d) for d in lst) for lst in data.values()):
            for _outer, lst in data.items():
                for d in lst:
                    out.append(ChunkRecord(
                        file=filename, page=None,
                        bucket=d["bucket"], text=str(d["text"]),
                    ))
            return out

    return None


def _is_m2_doc(d: Any) -> bool:
    """True iff `d` is `{bucket: <valid bucket>, text: <str>, ...}`."""
    return (
        isinstance(d, dict)
        and isinstance(d.get("bucket"), str)
        and d["bucket"] in _BUCKETS_SET
        and isinstance(d.get("text"), str)
    )


def _generic_json_chunks(filename: str, data: Any) -> Iterable[ChunkRecord]:
    """Flatten arbitrary JSON into text chunks with bucket=None."""
    flat = _flatten_to_text(data)
    if not flat.strip():
        return
    for chunk in _window_tokens(flat):
        yield ChunkRecord(file=filename, page=None, bucket=None, text=chunk)


def _flatten_to_text(value: Any, depth: int = 0) -> str:
    """Recursively render a JSON value as plain text; cap recursion at 4 levels."""
    if depth > 4:
        return ""
    if value is None:
        return ""
    if isinstance(value, (str, int, float, bool)):
        return str(value)
    if isinstance(value, list):
        return " ".join(_flatten_to_text(v, depth + 1) for v in value)
    if isinstance(value, dict):
        return " ".join(
            f"{k}: {_flatten_to_text(v, depth + 1)}" for k, v in value.items()
        )
    return ""
