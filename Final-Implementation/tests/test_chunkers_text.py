"""Plan 02-05 text chunker tests — synthetic .txt/.md inputs only.

D-10: chunk_size=400 tokens, overlap=50 tokens, markdown-header-aware
splits for .md. Token = whitespace-split word.
"""
from __future__ import annotations

import textwrap
from pathlib import Path

import pytest

from pipeline.chunkers import (
    CHUNK_OVERLAP_TOKENS,
    CHUNK_SIZE_TOKENS,
    SUPPORTED_EXTS,
    get_chunker_for,
)
from pipeline.chunkers.text_chunker import chunk_text


def test_dispatch_resolves_text_and_md(tmp_path: Path):
    assert get_chunker_for(".txt") is chunk_text
    assert get_chunker_for(".md") is chunk_text
    assert get_chunker_for(".unknown") is None


def test_supported_exts_locked():
    assert SUPPORTED_EXTS == frozenset({".pdf", ".txt", ".md", ".json", ".docx"})


def test_short_text_yields_single_chunk(tmp_path: Path):
    p = tmp_path / "short.txt"
    p.write_text("hello world this is a tiny doc.", encoding="utf-8")
    chunks = list(chunk_text(p))
    assert len(chunks) == 1
    assert chunks[0]["file"] == "short.txt"
    assert chunks[0]["page"] is None
    assert chunks[0]["bucket"] is None
    assert "hello world" in chunks[0]["text"]


def test_long_text_windows_with_overlap(tmp_path: Path):
    # Build 1000 unique tokens so we can detect overlap by content.
    tokens = [f"tok{i}" for i in range(1000)]
    p = tmp_path / "long.txt"
    p.write_text(" ".join(tokens), encoding="utf-8")
    chunks = list(chunk_text(p))
    assert len(chunks) >= 2
    for c in chunks:
        assert len(c["text"].split()) <= CHUNK_SIZE_TOKENS
    # Overlap proof: last 50 tokens of chunk[0] should appear in chunk[1].
    first_tail = chunks[0]["text"].split()[-CHUNK_OVERLAP_TOKENS:]
    second_head = chunks[1]["text"].split()[:CHUNK_OVERLAP_TOKENS]
    assert first_tail == second_head, (
        f"Expected 50-token overlap; got tail={first_tail!r} head={second_head!r}"
    )


def test_markdown_splits_on_h2_headers_even_when_short(tmp_path: Path):
    md = textwrap.dedent("""
    ## Section A
    Apple banana cherry.

    ## Section B
    Date elderberry fig.
    """).strip()
    p = tmp_path / "doc.md"
    p.write_text(md, encoding="utf-8")
    chunks = list(chunk_text(p))
    # Two sections, both short enough to fit in one chunk each.
    assert len(chunks) == 2
    texts = [c["text"] for c in chunks]
    assert any("Section A" in t and "banana" in t for t in texts)
    assert any("Section B" in t and "fig" in t for t in texts)


def test_md_without_headers_falls_through_to_plain_split(tmp_path: Path):
    p = tmp_path / "no_headers.md"
    p.write_text("plain markdown without any headers at all.", encoding="utf-8")
    chunks = list(chunk_text(p))
    assert len(chunks) == 1
    assert "plain markdown" in chunks[0]["text"]


def test_chunk_record_field_shape(tmp_path: Path):
    p = tmp_path / "x.txt"
    p.write_text("alpha beta gamma", encoding="utf-8")
    c = next(iter(chunk_text(p)))
    assert set(c.keys()) == {"file", "page", "bucket", "text"}
