import json
import os
from typing import List, Sequence, Dict, Any, Optional

import faiss
import numpy as np

from config import FAISS_INDEX_PATH, CHUNKS_PATH

class VectorStore:
    """Persist and query a FAISS index with associated text chunks containing concept metadata."""

    def __init__(self) -> None:
        self.index: Optional[faiss.Index] = None
        self.chunks: List[Dict[str, Any]] = []

    def create_index(self, embeddings: np.ndarray, chunks: Sequence[Dict[str, Any]]) -> None:
        """Create a FAISS index from embeddings and store the associated text chunks metadata."""
        if embeddings is None or len(embeddings) == 0:
            raise ValueError("Embeddings are empty. Cannot create FAISS index.")
        if not chunks:
            raise ValueError("No chunks were provided for indexing.")

        dimension = embeddings.shape[1]
        self.index = faiss.IndexFlatL2(dimension)
        self.index.add(embeddings)
        self.chunks = list(chunks)

    def save_index(self) -> None:
        """Persist the FAISS index to disk."""
        if self.index is None:
            raise ValueError("No FAISS index available to save.")

        os.makedirs(os.path.dirname(FAISS_INDEX_PATH), exist_ok=True)
        faiss.write_index(self.index, FAISS_INDEX_PATH)

    def load_index(self) -> None:
        """Load the FAISS index and chunk mapping from disk."""
        if not os.path.exists(FAISS_INDEX_PATH):
            raise FileNotFoundError(f"FAISS index not found at {FAISS_INDEX_PATH}")

        self.index = faiss.read_index(FAISS_INDEX_PATH)
        
        if not os.path.exists(CHUNKS_PATH):
            raise FileNotFoundError(f"Chunks file not found at {CHUNKS_PATH}")
        
        with open(CHUNKS_PATH, "r", encoding="utf-8") as handle:
            self.chunks = json.load(handle)

    def search(self, query_embedding: np.ndarray, top_k: int = 5) -> List[str]:
        """Retrieve the closest text chunks for a query embedding."""
        if self.index is None:
            raise ValueError("FAISS index is not loaded. Call load_index() or create_index() first.")
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        distances, indices = self.index.search(np.array([query_embedding]), top_k)
        results: List[str] = []
        for index in indices[0]:
            if 0 <= index < len(self.chunks):
                results.append(self.chunks[index]["content"])
        return results

    def search_by_concept(self, concept_name: str, query_embedding: np.ndarray, top_k: int = 5) -> List[str]:
        """Retrieve the closest text chunks that belong to a specific concept."""
        if self.index is None:
            raise ValueError("FAISS index is not loaded.")
        if top_k <= 0:
            raise ValueError("top_k must be greater than zero.")

        # Check if there are chunks for this concept
        has_concept = any(c.get("concept") == concept_name for c in self.chunks)
        if not has_concept:
            logger_warning = f"No chunks tagged with concept '{concept_name}'. Falling back to global search."
            # Fallback to standard search
            return self.search(query_embedding, top_k)

        # Retrieve a large number of candidates to filter
        total_chunks = len(self.chunks)
        distances, indices = self.index.search(np.array([query_embedding]), total_chunks)
        
        results: List[str] = []
        for index in indices[0]:
            if 0 <= index < total_chunks:
                chunk = self.chunks[index]
                if chunk.get("concept") == concept_name:
                    results.append(chunk["content"])
                    if len(results) >= top_k:
                        break
        return results
