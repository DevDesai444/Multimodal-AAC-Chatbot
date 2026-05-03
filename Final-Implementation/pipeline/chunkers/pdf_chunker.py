"""PDF chunker via pypdf (Plan 02-05; D-10).

Per-page text extract → 400-token windows with 50-token overlap. The
`page` field of the resulting ChunkRecord is the 1-indexed page number
so the inspector can show "Recipes.pdf p.3" if surfaced.

OCR is out of scope (D-10): if a page's extracted text is empty (image-
only PDF), it is silently skipped — pytesseract is not in requirements.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterable

import pypdf

from pipeline.chunkers import ChunkRecord
from pipeline.chunkers.text_chunker import _window_tokens

_logger = logging.getLogger("pipeline.chunkers.pdf_chunker")


def chunk_pdf(path: Path) -> Iterable[ChunkRecord]:
    name = path.name
    try:
        reader = pypdf.PdfReader(str(path))
    except Exception as e:
        _logger.warning("pypdf failed to open %s: %s; skipping file", path, e)
        return
    for page_idx, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception as e:
            _logger.warning(
                "pypdf extract_text failed on %s page %d: %s; skipping page",
                path, page_idx, e,
            )
            continue
        text = text.strip()
        if not text:
            continue  # image-only page; OCR is out of scope (D-10)
        for chunk in _window_tokens(text):
            yield ChunkRecord(
                file=name,
                page=page_idx,
                bucket=None,
                text=chunk,
            )
