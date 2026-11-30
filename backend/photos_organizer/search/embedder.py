"""Text embedder protocol, sentence-transformer (BAAI/bge-m3), and lightweight fallback."""

from __future__ import annotations

import hashlib
import math
import struct
from typing import Protocol

from photos_organizer.db.session import EMBEDDING_DIM


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


def pack_vector(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


class SentenceTransformerEmbedder:
    """Multilingual local embedder (BAAI/bge-m3 by default)."""

    def __init__(self, model_name: str = "BAAI/bge-m3") -> None:
        from sentence_transformers import SentenceTransformer

        self._model = SentenceTransformer(model_name)

    def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vecs = self._model.encode(texts, normalize_embeddings=True, batch_size=32)
        return [v.tolist() for v in vecs]


class HashingEmbedder:
    """Deterministic bag-of-ngrams embedder for tests and environments without torch."""

    def __init__(self, dim: int = EMBEDDING_DIM) -> None:
        self._dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out: list[list[float]] = []
        for text in texts:
            v = [0.0] * self._dim
            tokens = text.lower().split()
            for tok in tokens:
                tok_clean = "".join(ch for ch in tok if ch.isalnum())
                if not tok_clean:
                    continue
                grams = [tok_clean] + [
                    tok_clean[i : i + 3] for i in range(max(0, len(tok_clean) - 2))
                ]
                for g in grams:
                    idx = (
                        int.from_bytes(
                            hashlib.blake2b(g.encode("utf-8"), digest_size=4).digest(), "big"
                        )
                        % self._dim
                    )
                    v[idx] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out


def make_embedder(model_name: str = "BAAI/bge-m3") -> Embedder:
    try:
        return SentenceTransformerEmbedder(model_name)
    except ImportError:
        return HashingEmbedder()
