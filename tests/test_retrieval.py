"""Tests for retrieval mechanics.

These use a stub embedder with no semantic meaning, so they assert mechanics --
ordering, clamping, metadata round-tripping, empty-store behaviour -- rather than
whether the right document comes back. Semantic quality is the eval harness's job,
measured against the real embedding model.
"""
import chromadb

from rag import config
from rag.retriever import RetrievedChunk, Retriever
from rag.vectorstore import distance_to_score


class TestDistanceToScore:
    def test_zero_distance_is_a_perfect_score(self):
        assert distance_to_score(0.0) == 1.0

    def test_maximum_distance_is_zero(self):
        assert distance_to_score(2.0) == 0.0

    def test_orthogonal_scores_zero(self):
        # Chroma reports 1 - cosine_similarity, so a distance of 1.0 means the
        # vectors are orthogonal, i.e. a similarity of 0.
        assert distance_to_score(1.0) == 0.0

    def test_clamps_floating_point_overshoot(self):
        # Chroma occasionally returns a hair below zero for an exact match.
        assert distance_to_score(-0.0001) == 1.0
        assert distance_to_score(2.5) == 0.0


class TestSearch:
    def test_returns_chunks(self, retriever):
        results = retriever.search("PTO policy", top_k=3)
        assert results
        assert all(isinstance(chunk, RetrievedChunk) for chunk in results)

    def test_respects_top_k(self, retriever):
        assert len(retriever.search("policy", top_k=2)) == 2

    def test_results_are_ordered_by_descending_score(self, retriever):
        scores = [chunk.score for chunk in retriever.search("policy", top_k=4)]
        assert scores == sorted(scores, reverse=True)

    def test_scores_are_within_range(self, retriever):
        for chunk in retriever.search("policy", top_k=4):
            assert 0.0 <= chunk.score <= 1.0

    def test_metadata_round_trips_through_the_store(self, retriever):
        # Citations are only trustworthy if the source survives storage intact.
        for chunk in retriever.search("PTO", top_k=3):
            assert chunk.source in {"pto.md", "security.md"}
            assert chunk.doc_title in {"PTO Policy", "Security Policy"}

    def test_top_k_above_the_maximum_is_clamped(self, retriever):
        results = retriever.search("policy", top_k=999)
        assert len(results) <= config.MAX_TOP_K

    def test_top_k_below_the_minimum_is_clamped(self, retriever):
        # Zero or negative would otherwise mean "no context", which silently turns
        # every answer into an abstention.
        assert len(retriever.search("policy", top_k=0)) >= config.MIN_TOP_K
        assert len(retriever.search("policy", top_k=-5)) >= config.MIN_TOP_K

    def test_top_k_larger_than_the_corpus_returns_what_exists(self, retriever):
        results = retriever.search("policy", top_k=config.MAX_TOP_K)
        assert len(results) <= retriever.count()

    def test_identical_queries_are_deterministic(self, retriever):
        first = [c.source for c in retriever.search("PTO carryover", top_k=3)]
        second = [c.source for c in retriever.search("PTO carryover", top_k=3)]
        assert first == second


class TestEmptyStore:
    def test_empty_collection_returns_no_results(self, embedder):
        client = chromadb.EphemeralClient()
        empty = client.create_collection(name="empty", metadata={"hnsw:space": "cosine"})
        retriever = Retriever(embedder=embedder, collection=empty)

        assert retriever.count() == 0
        # Must return empty rather than raising: a service started before ingestion
        # should report "not ready", not crash on the first question.
        assert retriever.search("anything", top_k=5) == []


class TestSnippet:
    def test_short_text_is_returned_whole(self):
        chunk = RetrievedChunk("Short text.", "a.md", "A", "H", 0.9)
        assert chunk.snippet() == "Short text."

    def test_long_text_is_truncated_with_an_ellipsis(self):
        chunk = RetrievedChunk("word " * 200, "a.md", "A", "H", 0.9)
        snippet = chunk.snippet(length=100)
        assert len(snippet) <= 103
        assert snippet.endswith("...")

    def test_whitespace_is_collapsed(self):
        chunk = RetrievedChunk("line one\n\n   line two", "a.md", "A", "H", 0.9)
        assert chunk.snippet() == "line one line two"

    def test_as_dict_carries_everything_needed_to_cite(self, retriever):
        payload = retriever.search("PTO", top_k=1)[0].as_dict()
        assert set(payload) == {"source", "doc_title", "heading", "score", "snippet"}
