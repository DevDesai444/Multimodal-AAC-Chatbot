"""Plain-text + Markdown chunker (Plan 02-05; D-10).

For .txt: pre-split on blank-line section boundaries when present, then
          window each section in 400-token chunks with 50-token overlap.
          Falls through to a single-section window when the file has no
          blank lines (wall of text).
For .md:  pre-split on level-1 / level-2 markdown headers (`#` / `##`)
          before windowing — preserves semantic boundaries even when
          two sections would fit in one chunk.

Token = whitespace-split word (no tokenizer dep; deterministic).
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable, List

from pipeline.chunkers import (
    CHUNK_OVERLAP_TOKENS,
    CHUNK_SIZE_TOKENS,
    ChunkRecord,
)

_MD_HEADER_RE = re.compile(r"^(#{1,6})\s+", re.MULTILINE)
_BLANK_LINE_RE = re.compile(r"\n[ \t]*\n")


def chunk_text(path: Path) -> Iterable[ChunkRecord]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    name = path.name
    ext = path.suffix.lower()

    if ext == ".md" and _MD_HEADER_RE.search(raw):
        sections = _split_on_markdown_headers(raw)
    elif ext == ".txt" and _BLANK_LINE_RE.search(raw):
        sections = _split_on_blank_lines(raw)
    else:
        sections = [raw]

    for section in sections:
        for chunk in _window_tokens(section):
            yield ChunkRecord(
                file=name,
                page=None,
                bucket=None,
                text=chunk,
            )


def _split_on_blank_lines(raw: str) -> List[str]:
    """Split a plain-text doc on blank-line boundaries.

    Blank line = a line that contains only whitespace. Each returned
    section preserves its full original content (including any header-
    style label line at the top) so the embedder gets a self-describing
    chunk. Empty sections are dropped.
    """
    parts = re.split(r"\n[ \t]*\n+", raw)
    return [p.strip() for p in parts if p.strip()]


def _split_on_markdown_headers(raw: str) -> List[str]:
    """Split a markdown document on `#` or `##` headers.

    Each section retains its leading header line so downstream readers
    keep the heading context.
    """
    # Find header line starts (positions of '#' that begin a line)
    starts = [m.start() for m in _MD_HEADER_RE.finditer(raw)]
    if not starts:
        return [raw]
    if starts[0] != 0:
        # Preamble before the first header
        starts = [0] + starts
    sections: List[str] = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(raw)
        sec = raw[start:end].strip()
        if sec:
            sections.append(sec)
    return sections


def _window_tokens(text: str) -> Iterable[str]:
    """Yield 400-token chunks with 50-token overlap. Text shorter than
    CHUNK_SIZE_TOKENS is yielded as a single chunk.
    """
    tokens = text.split()
    if not tokens:
        return
    if len(tokens) <= CHUNK_SIZE_TOKENS:
        yield " ".join(tokens)
        return
    step = CHUNK_SIZE_TOKENS - CHUNK_OVERLAP_TOKENS  # = 350
    for i in range(0, len(tokens), step):
        chunk_tokens = tokens[i : i + CHUNK_SIZE_TOKENS]
        if not chunk_tokens:
            break
        yield " ".join(chunk_tokens)
        if i + CHUNK_SIZE_TOKENS >= len(tokens):
            break
