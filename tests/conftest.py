"""Shared fixtures.

Everything here is offline by design. The stub embedder means no model download,
and the in-memory Chroma client means no on-disk store, so the whole suite runs
in CI in seconds without an API key or a GPU.
"""
import hashlib
import uuid

import chromadb
import pytest

from rag.retriever import Retriever


class StubEmbedder:
    """Deterministic hash-based embedder standing in for sentence-transformers.

    Produces a stable vector per input with no model to load. It has no semantic
    meaning at all, which is the point: these tests check retrieval *mechanics* --
    ordering, clamping, metadata round-tripping -- not embedding quality. Semantic
    quality is what the eval harness measures, against the real model.
    """

    dimensions = 32

    def _vector(self, text: str) -> list[float]:
        digest = hashlib.sha256(text.encode("utf-8")).digest()
        raw = [digest[i % len(digest)] / 255.0 for i in range(self.dimensions)]
        norm = sum(value * value for value in raw) ** 0.5 or 1.0
        return [value / norm for value in raw]

    def embed_documents(self, texts):
        return [self._vector(text) for text in texts]

    def embed_query(self, text):
        return self._vector(text)


class SpyProvider:
    """LLM provider that records whether it was called.

    Used to assert the relevance guardrail short-circuits *before* generation --
    the whole value of that guard is that no model call happens, so testing the
    returned text alone would not prove anything.
    """

    name = "spy"
    model = "spy-model"

    def __init__(self, response: str = "Answer from block [1]."):
        self.response = response
        self.calls: list[tuple[str, str]] = []

    def generate(self, system: str, prompt: str):
        from rag.llm import LLMResult

        self.calls.append((system, prompt))
        return LLMResult(
            text=self.response,
            model=self.model,
            provider=self.name,
            input_tokens=100,
            output_tokens=20,
        )

    @property
    def called(self) -> bool:
        return bool(self.calls)


@pytest.fixture
def embedder():
    return StubEmbedder()


@pytest.fixture
def spy_provider():
    return SpyProvider()


@pytest.fixture
def sample_documents():
    """A miniature corpus with distinct topics, shaped like the real one."""
    return [
        (
            "pto.md",
            "# PTO Policy\n\n## Annual leave\n\nEmployees get 22 days of PTO per year.\n\n"
            "## Carryover\n\nUp to 5 days carry over and expire on 31 March.\n",
        ),
        (
            "security.md",
            "# Security Policy\n\n## Passwords\n\nPasswords must be 14 characters.\n\n"
            "## MFA\n\nSMS is not an accepted second factor.\n",
        ),
    ]


@pytest.fixture
def collection(embedder, sample_documents):
    """An in-memory Chroma collection populated from the sample corpus.

    The collection name is unique per test. Chroma caches EphemeralClient
    instances by settings, so consecutive tests share one client and a fixed name
    collides on the second use.
    """
    from rag.ingest import build_chunks, index_chunks

    client = chromadb.EphemeralClient()
    collection = client.create_collection(
        name=f"test_documents_{uuid.uuid4().hex[:12]}",
        metadata={"hnsw:space": "cosine"},
    )
    index_chunks(collection, build_chunks(sample_documents, size=400, overlap=50), embedder)
    return collection


@pytest.fixture
def retriever(embedder, collection):
    return Retriever(embedder=embedder, collection=collection)
