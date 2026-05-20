"""DOCX chunker via python-docx (Plan 02-05; D-10).

Concatenate all paragraphs (skipping empties), then 400-token windows
with 50-token overlap. python-docx imports as `docx` (legacy package
name).
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable

import docx as docx_lib  # python-docx

from pipeline.chunkers import ChunkRecord
from pipeline.chunkers.text_chunker import _window_tokens

_logger = logging.getLogger("pipeline.chunkers.docx_chunker")


def chunk_docx(path: Path) -> Iterable[ChunkRecord]:
    name = path.name
    try:
        doc = docx_lib.Document(str(path))
    except Exception as e:
        _logger.warning("python-docx failed to open %s: %s; skipping file", path, e)
        return
    paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
    if not paragraphs:
        return
    full_text = "\n".join(paragraphs)
    for chunk in _window_tokens(full_text):
        yield ChunkRecord(
            file=name,
            page=None,
            bucket=None,
            text=chunk,
        )
