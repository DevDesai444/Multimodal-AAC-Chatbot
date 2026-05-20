"""PDF chunker test (Plan 02-05). Builds a synthetic PDF in tmp_path."""
from __future__ import annotations

from pathlib import Path

import pypdf
import pytest

from pipeline.chunkers.pdf_chunker import chunk_pdf


def _build_pdf(path: Path, pages_text: list[str]) -> None:
    """Write a minimal PDF with one page per entry in pages_text.

    Prefers reportlab (text-bearing pages) when available; falls back to
    pypdf-only blank pages when reportlab isn't present (in which case
    text-content tests will skip).
    """
    try:
        from reportlab.pdfgen import canvas
        c = canvas.Canvas(str(path))
        for txt in pages_text:
            c.drawString(72, 720, txt)
            c.showPage()
        c.save()
    except ImportError:
        # Minimal pypdf-only fallback: write a blank PDF (no text).
        w = pypdf.PdfWriter()
        for _ in pages_text:
            w.add_blank_page(width=72, height=72)
        with open(path, "wb") as f:
            w.write(f)


def _has_reportlab() -> bool:
    try:
        import reportlab  # noqa: F401
        return True
    except ImportError:
        return False


@pytest.mark.skipif(not _has_reportlab(), reason="reportlab not installed; cannot synthesise text-bearing PDF")
def test_pdf_chunker_yields_one_chunk_per_short_page(tmp_path: Path):
    p = tmp_path / "two.pdf"
    _build_pdf(p, ["Alpha beta gamma.", "Delta epsilon zeta."])
    chunks = list(chunk_pdf(p))
    assert len(chunks) >= 2  # at least one chunk per page
    pages = sorted({c["page"] for c in chunks})
    assert pages == [1, 2]
    for c in chunks:
        assert c["file"] == "two.pdf"
        assert c["bucket"] is None


@pytest.mark.skipif(not _has_reportlab(), reason="reportlab not installed; cannot synthesise text-bearing PDF")
def test_pdf_chunker_long_page_windows(tmp_path: Path):
    long_payload = " ".join(f"tok{i}" for i in range(800))
    p = tmp_path / "long.pdf"
    _build_pdf(p, [long_payload])
    chunks = list(chunk_pdf(p))
    page1 = [c for c in chunks if c["page"] == 1]
    assert len(page1) >= 2  # 800 tokens > 400 → windowed


def test_pdf_chunker_handles_unparseable_file(tmp_path: Path):
    p = tmp_path / "bad.pdf"
    p.write_text("NOT A PDF", encoding="utf-8")
    chunks = list(chunk_pdf(p))
    assert chunks == []  # gracefully empty, no exception
