"""Embedding helpers with an offline-safe fallback."""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Sequence

import numpy as np
from sentence_transformers import SentenceTransformer

from config import EMBEDDING_MODEL


logger = logging.getLogger(__name__)
_model: SentenceTransformer | None = None
_model_unavailable = False
_FALLBACK_DIMENSIONS = 384


def _local_embeddings(texts: Sequence[str]) -> np.ndarray:
    """Create deterministic hashed embeddings when the model is unavailable."""
    vectors = np.zeros((len(texts), _FALLBACK_DIMENSIONS), dtype=np.float32)
    for row, text in enumerate(texts):
        for word in re.findall(r"[a-zA-Z0-9]{2,}", text.lower()):
            digest = hashlib.blake2b(word.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            index = value % _FALLBACK_DIMENSIONS
            vectors[row, index] += 1.0 if value & 1 else -1.0
        norm = np.linalg.norm(vectors[row])
        if norm:
            vectors[row] /= norm
    return vectors


def generate_embeddings(chunks: Sequence[str]) -> np.ndarray:
    """Generate dense embeddings, using a local fallback if model loading fails."""
    global _model, _model_unavailable
    if not chunks:
        raise ValueError("No chunks provided for embedding generation.")

    if not _model_unavailable:
        try:
            if _model is None:
                _model = SentenceTransformer(EMBEDDING_MODEL)
            embeddings = _model.encode(list(chunks), convert_to_numpy=True)
            if embeddings is not None and len(embeddings):
                return embeddings
        except Exception as error:
            _model_unavailable = True
            logger.warning("Embedding model unavailable; using local fallback: %s", error)

    return _local_embeddings(chunks)


def generate_embedding(text: str) -> np.ndarray:
    """Generate one embedding compatible with ``generate_embeddings``."""
    return generate_embeddings([text])[0]
