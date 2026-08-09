"""Semantic retrieval: turn a question into the most relevant document chunks.

Run as `python -m rag.retriever "your question"` to inspect retrieval quality
without involving an LLM -- if the wrong chunks come back here, no amount of
prompt engineering downstream will save the answer.
"""
import argparse
import sys
from dataclasses import dataclass

from rag import config
from rag.embeddings import Embedder, get_embedder
from rag.vectorstore import distance_to_score, get_client, get_collection


@dataclass
class RetrievedChunk:
    """A chunk returned by search, with its similarity score and citation metadata."""

    text: str
    source: str
    doc_title: str
    heading: str
    score: float

    def snippet(self, length: int = 240) -> str:
        """A short preview for display in the UI and eval reports."""
        body = " ".join(self.text.split())
        return body if len(body) <= length else body[:length].rstrip() + "..."

    def as_dict(self) -> dict:
        return {
            "source": self.source,
            "doc_title": self.doc_title,
            "heading": self.heading,
            "score": round(self.score, 4),
            "snippet": self.snippet(),
        }


class Retriever:
    """Semantic search over the ingested document collection."""

    def __init__(self, embedder: Embedder | None = None, collection=None) -> None:
        self._embedder = embedder
        self._collection = collection

    @property
    def embedder(self) -> Embedder:
        if self._embedder is None:
            self._embedder = get_embedder()
        return self._embedder

    @property
    def collection(self):
        if self._collection is None:
            self._collection = get_collection(get_client())
        return self._collection

    def count(self) -> int:
        """Number of indexed chunks. Zero means ingestion has not been run."""
        return self.collection.count()

    def search(self, question: str, top_k: int = config.TOP_K) -> list[RetrievedChunk]:
        """Return the `top_k` most similar chunks, best first.

        `top_k` is clamped rather than rejected: a caller asking for 500 chunks is
        making a mistake, not an attack, and silently capping is kinder than a 422.
        """
        top_k = max(config.MIN_TOP_K, min(config.MAX_TOP_K, top_k))

        indexed = self.count()
        if indexed == 0:
            return []

        result = self.collection.query(
            query_embeddings=[self.embedder.embed_query(question)],
            n_results=min(top_k, indexed),
        )

        documents = result["documents"][0]
        metadatas = result["metadatas"][0]
        distances = result["distances"][0]

        return [
            RetrievedChunk(
                text=document,
                source=str(metadata.get("source", "unknown")),
                doc_title=str(metadata.get("doc_title", "")),
                heading=str(metadata.get("heading", "")),
                score=distance_to_score(distance),
            )
            for document, metadata, distance in zip(documents, metadatas, distances)
        ]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Inspect retrieval quality for a question, without calling an LLM."
    )
    parser.add_argument("question", help="The question to search for")
    parser.add_argument("-k", "--top-k", type=int, default=config.TOP_K)
    args = parser.parse_args()

    retriever = Retriever()
    if retriever.count() == 0:
        print("Vector store is empty. Run `python -m rag.ingest` first.", file=sys.stderr)
        return 1

    results = retriever.search(args.question, top_k=args.top_k)
    print(f"\nQuestion: {args.question}\n")
    for rank, chunk in enumerate(results, start=1):
        flag = "" if chunk.score >= config.MIN_RELEVANCE else "  [below relevance floor]"
        print(f"[{rank}] {chunk.score:.3f}  {chunk.source} -- {chunk.heading}{flag}")
        print(f"     {chunk.snippet(200)}\n")

    best = results[0].score if results else 0.0
    if best < config.MIN_RELEVANCE:
        print(
            f"Best score {best:.3f} is below MIN_RELEVANCE={config.MIN_RELEVANCE}; "
            "the assistant would abstain on this question."
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
