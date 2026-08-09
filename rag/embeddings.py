"""Text embedding, behind a protocol so tests can run without downloading a model.

Embeddings are computed locally with sentence-transformers -- no API key, no
per-token cost. The `Embedder` protocol exists so the retrieval tests can inject a
deterministic stub instead of pulling a 90 MB model into CI.
"""
from typing import Protocol, Sequence, runtime_checkable

from rag import config


@runtime_checkable
class Embedder(Protocol):
    """Turns text into fixed-length vectors."""

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


class SentenceTransformerEmbedder:
    """Local sentence-transformers embedder. Loads the model lazily on first use."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or config.EMBEDDING_MODEL
        self._model = None

    @property
    def model(self):
        if self._model is None:
            # Imported here rather than at module scope so that importing this
            # module -- which config, the API, and the tests all do -- does not
            # drag in torch.
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name)
        return self._model

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self.model.encode(
            list(texts),
            normalize_embeddings=True,
            show_progress_bar=len(texts) > 32,
        )
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


def get_embedder() -> Embedder:
    """Return the configured embedder."""
    return SentenceTransformerEmbedder()


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity between two vectors, clamped to 0..1.

    Used by the similarity-based eval scorer, which needs a score without an API
    call. Negative similarities are clamped to 0 -- for this purpose "unrelated"
    and "opposite" are the same answer.
    """
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = sum(x * x for x in a) ** 0.5
    norm_b = sum(y * y for y in b) ** 0.5
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))
