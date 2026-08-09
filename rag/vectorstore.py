"""Chroma vector store access.

Kept separate from ingestion and retrieval so tests can point the same helpers at
an in-memory client instead of the on-disk store.
"""
from typing import Any

import chromadb
from chromadb.api.models.Collection import Collection

from rag import config


def get_client(persist_dir: str | None = None) -> Any:
    """Return a persistent Chroma client rooted at `persist_dir`."""
    path = persist_dir or str(config.CHROMA_DIR)
    config.CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=path)


def get_collection(client: Any, name: str | None = None) -> Collection:
    """Get or create the document collection.

    Cosine distance, not the Chroma default of L2. Our embeddings are normalised,
    so cosine gives a distance in 0..2 that maps cleanly onto a 0..1 similarity
    score -- which is what the relevance guardrail and the UI both display.
    """
    return client.get_or_create_collection(
        name=name or config.COLLECTION_NAME,
        metadata={"hnsw:space": "cosine"},
    )


def distance_to_score(distance: float) -> float:
    """Convert a Chroma cosine distance (0..2) into a 0..1 similarity score.

    Chroma reports `1 - cosine_similarity`, so a distance of 0 is a perfect match
    and 2 is the exact opposite. Clamped because floating-point error occasionally
    produces a distance a hair below zero.
    """
    return max(0.0, min(1.0, 1.0 - distance))
