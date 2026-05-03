"""Pipeline chunkers — per-file-type splitters for the folder-driven ingest path (Plan 02-05).

Each chunker yields ChunkRecord dicts. `bucket=None` signals "needs LLM
classification" (consumed by pipeline.bucket_classifier downstream in
pipeline.ingest); a non-None bucket is the M2-schema JSON fast-path
(D-10b) that bypasses classification.

Supported extensions (D-10): .pdf .txt .md .json .docx.
OCR is out (no pytesseract). RTF is skipped.

Token = whitespace-split word. Chunk size = 400 tokens. Chunk overlap =
50 tokens. Tunables live as module constants in this package; ingest
callers should NOT inline literals.
"""
from __future__ import annotations

from typing import Callable, Optional, TypedDict

# ---- Tunables (D-10) --------------------------------------------------

CHUNK_SIZE_TOKENS = 400
CHUNK_OVERLAP_TOKENS = 50

# Supported extensions are exactly the v1 set from D-10. RTF and image-
# only PDFs (OCR) are deferred. Anything else returns None from
# get_chunker_for and is silently skipped by the ingest walker.
SUPPORTED_EXTS = frozenset({".pdf", ".txt", ".md", ".json", ".docx"})


class ChunkRecord(TypedDict):
    """Uniform output of every chunker."""
    file: str
    page: Optional[int]
    bucket: Optional[str]
    text: str


def get_chunker_for(ext: str) -> Optional[Callable]:
    """Dispatch a file extension to its chunker. Returns None for unsupported."""
    ext = ext.lower()
    if ext == ".txt" or ext == ".md":
        from pipeline.chunkers.text_chunker import chunk_text
        return chunk_text
    if ext == ".pdf":
        from pipeline.chunkers.pdf_chunker import chunk_pdf
        return chunk_pdf
    if ext == ".json":
        from pipeline.chunkers.json_chunker import chunk_json
        return chunk_json
    if ext == ".docx":
        from pipeline.chunkers.docx_chunker import chunk_docx
        return chunk_docx
    return None


__all__ = [
    "ChunkRecord",
    "CHUNK_SIZE_TOKENS",
    "CHUNK_OVERLAP_TOKENS",
    "SUPPORTED_EXTS",
    "get_chunker_for",
]
