"""Embedding-client protocol + a deterministic in-memory fake for tests.

The real embedder (LiteLLM) lives in the ai-worker to keep heavy provider deps out of
`utl_shared`. All the shared package needs is a Protocol so callers on either side of
the wire can pass a compatible client.
"""

from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    vector: list[float]
    model: str
    prompt_tokens: int


class EmbeddingClient(Protocol):
    """Async embed one query or document text at a time.

    Implementations should be safe to call concurrently. Batching APIs will grow around
    this protocol later without breaking the single-item path.
    """

    async def embed(self, text: str) -> EmbeddingResult: ...


class FakeEmbeddingClient:
    """Deterministic embedder for tests.

    Hash the input into `dim` floats normalised to unit length. Similarity between two
    strings under this scheme correlates loosely with their character-level structure —
    enough that "hello world" retrieves "hello world" but not "totally different text".
    """

    def __init__(self, *, dim: int = 128, model: str = "fake/embed-1") -> None:
        if dim <= 0 or dim > 4096:
            raise ValueError(f"dim must be in [1, 4096], got {dim}")
        self._dim = dim
        self._model = model

    @property
    def dim(self) -> int:
        return self._dim

    @property
    def model(self) -> str:
        return self._model

    async def embed(self, text: str) -> EmbeddingResult:
        vector = _hash_vector(text.lower().strip(), self._dim)
        return EmbeddingResult(
            vector=vector, model=self._model, prompt_tokens=max(1, len(text.split()))
        )


def _hash_vector(text: str, dim: int) -> list[float]:
    """Derive a `dim`-length unit vector from a text string.

    We treat each `hashlib.blake2b` byte as an unsigned 8-bit integer, subtract 128 to
    centre around zero, then L2-normalise the result. blake2b is chosen so callers can
    reason about the vector purely from the input (no BLAS deps, no locale).
    """

    digest = hashlib.blake2b(text.encode("utf-8"), digest_size=dim).digest()
    raw = [b - 128 for b in digest]
    norm = math.sqrt(sum(v * v for v in raw)) or 1.0
    return [v / norm for v in raw]


__all__ = ["EmbeddingClient", "EmbeddingResult", "FakeEmbeddingClient"]
