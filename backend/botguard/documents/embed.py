"""Turns text into vectors, on this machine. No document text leaves it at this step."""

import hashlib
import math
import os
import re
from functools import lru_cache
from typing import Any

from botguard.config import get_settings
from botguard.models import EMBEDDING_DIMENSIONS


def embedding_model_name() -> str:
    settings = get_settings()
    return "hash-v1" if settings.embedder == "hash" else settings.embedding_model


def embed_passages(texts: list[str]) -> list[list[float]]:
    if get_settings().embedder == "hash":
        return [_hash_embedding(text) for text in texts]
    return [vector.tolist() for vector in _model().passage_embed(texts, batch_size=32)]


def embed_query(text: str) -> list[float]:
    if get_settings().embedder == "hash":
        return _hash_embedding(text)
    vector: list[float] = next(iter(_model().query_embed(text))).tolist()
    return vector


@lru_cache
def _model() -> Any:
    from fastembed import TextEmbedding  # slow import, only needed when embedding

    # Half the cores is as fast as all of them, and leaves room for everything else.
    threads = max(1, (os.cpu_count() or 2) // 2)
    return TextEmbedding(get_settings().embedding_model, threads=threads)


def _hash_embedding(text: str) -> list[float]:
    """A tiny word-hash embedding for tests. It needs no download and never changes."""
    vector = [0.0] * EMBEDDING_DIMENSIONS
    for word in re.findall(r"\w+", text.lower()):
        digest = hashlib.sha256(word.encode()).digest()
        vector[int.from_bytes(digest[:4]) % EMBEDDING_DIMENSIONS] += 1.0
    length = math.sqrt(sum(value * value for value in vector))
    if not length:
        vector[0] = length = 1.0
    return [value / length for value in vector]
