"""DOCX chunker test (Plan 02-05). Builds a synthetic in-memory DOCX."""
from __future__ import annotations

from pathlib import Path

import docx as docx_lib

from pipeline.chunkers.docx_chunker import chunk_docx


def test_docx_chunker_yields_chunks_for_short_doc(tmp_path: Path):
    p = tmp_path / "short.docx"
    d = docx_lib.Document()
    d.add_paragraph("Alpha beta gamma.")
    d.add_paragraph("Delta epsilon zeta.")
    d.save(str(p))

    chunks = list(chunk_docx(p))
    assert len(chunks) >= 1
    combined = " ".join(c["text"] for c in chunks)
    assert "Alpha beta gamma" in combined
    assert "Delta epsilon zeta" in combined
    for c in chunks:
        assert c["file"] == "short.docx"
        assert c["page"] is None
        assert c["bucket"] is None


def test_docx_chunker_long_doc_windows(tmp_path: Path):
    p = tmp_path / "long.docx"
    d = docx_lib.Document()
    for i in range(50):
        d.add_paragraph(" ".join(f"word{i*20+j}" for j in range(20)))  # 50*20 = 1000 tokens
    d.save(str(p))
    chunks = list(chunk_docx(p))
    assert len(chunks) >= 2  # 1000 tokens > 400 → windowed


def test_docx_chunker_empty_doc_yields_nothing(tmp_path: Path):
    p = tmp_path / "empty.docx"
    docx_lib.Document().save(str(p))
    assert list(chunk_docx(p)) == []
