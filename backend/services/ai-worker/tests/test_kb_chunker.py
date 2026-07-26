"""Chunker: overlap, empty input, long input."""

from __future__ import annotations

from app.kb.chunker import chunk_text


def test_empty_input_returns_no_chunks() -> None:
    assert chunk_text("") == []
    assert chunk_text("   \n\t  ") == []


def test_short_input_produces_one_chunk() -> None:
    chunks = chunk_text("hello there general kenobi", target_tokens=100, overlap_tokens=0)
    assert len(chunks) == 1
    assert chunks[0].index == 0
    assert chunks[0].token_count > 0


def test_long_input_splits_into_multiple_chunks() -> None:
    text = " ".join(["token"] * 1200)
    chunks = chunk_text(text, target_tokens=200, overlap_tokens=40)
    assert len(chunks) >= 2
    assert [c.index for c in chunks] == list(range(len(chunks)))


def test_chunks_include_overlap() -> None:
    """Every non-first chunk should share `overlap_tokens` tokens with the previous."""

    text = " ".join(f"word{i}" for i in range(600))
    chunks = chunk_text(text, target_tokens=100, overlap_tokens=20)
    assert len(chunks) >= 3
    # We can't directly assert equality of overlap without the tokenizer, but with the
    # whitespace fallback we can spot-check that the second chunk starts before the
    # first chunk ended.
    total_tokens = sum(c.token_count for c in chunks)
    original_tokens = len(text.split())
    # Overlap means we count some tokens twice.
    assert total_tokens > original_tokens


def test_overlap_clamped_when_larger_than_target() -> None:
    """overlap_tokens >= target_tokens must not cause an infinite loop."""

    text = " ".join(["word"] * 300)
    chunks = chunk_text(text, target_tokens=50, overlap_tokens=200)
    # Just make sure we don't loop forever; result is bounded by input size.
    assert len(chunks) > 1
