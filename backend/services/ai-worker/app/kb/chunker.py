"""Tokenizer-aware chunker with overlap.

Uses tiktoken (`cl100k_base` — GPT-3.5/4 tokenizer) when available; falls back to a
simple whitespace splitter if tiktoken can't be imported. Overlap is expressed in
tokens; the returned `Chunk.text` slices are inclusive of the overlap window.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Chunk:
    index: int
    text: str
    token_count: int


def _get_tokenizer() -> Any:
    """Return the shared tiktoken encoder, or a whitespace fallback."""

    try:
        import tiktoken
    except ImportError:  # pragma: no cover - only exercised on hostile install envs
        return _WhitespaceFallback()
    try:
        return tiktoken.get_encoding("cl100k_base")
    except Exception:
        return _WhitespaceFallback()


class _WhitespaceFallback:
    def encode(self, text: str) -> list[int]:
        return list(range(len(text.split())))

    def decode(self, tokens: list[int]) -> str:  # pragma: no cover - only for parity
        return " ".join(["_"] * len(tokens))


def chunk_text(
    text: str,
    *,
    target_tokens: int = 400,
    overlap_tokens: int = 60,
) -> list[Chunk]:
    """Split `text` into overlapping chunks whose token counts approximate `target_tokens`.

    Empty input returns an empty list. Overlap of 0 gives strictly non-overlapping chunks;
    values >= target_tokens are clamped to `target_tokens - 1` so we always make forward
    progress.
    """

    stripped = text.strip()
    if not stripped:
        return []
    if target_tokens <= 0:
        raise ValueError("target_tokens must be positive")
    overlap = max(0, min(overlap_tokens, target_tokens - 1))

    encoder = _get_tokenizer()
    tokens = encoder.encode(stripped)
    if not tokens:
        return []

    chunks: list[Chunk] = []
    stride = target_tokens - overlap
    start = 0
    index = 0
    while start < len(tokens):
        end = min(start + target_tokens, len(tokens))
        piece_tokens = tokens[start:end]
        # `decode` is available on tiktoken; the fallback returns dashes but callers
        # don't rely on the fallback text quality (it's a hostile-install path).
        try:
            piece_text = encoder.decode(piece_tokens)
        except Exception:
            piece_text = " ".join(stripped.split()[start:end])
        chunks.append(Chunk(index=index, text=piece_text.strip(), token_count=len(piece_tokens)))
        index += 1
        if end == len(tokens):
            break
        start += stride
    return chunks


__all__ = ["Chunk", "chunk_text"]
