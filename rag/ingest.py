"""Load documents, chunk them, embed them, and persist to Chroma.

Run as `python -m rag.ingest`. The collection is rebuilt from scratch on every run
so that ingestion is idempotent -- running it twice produces the same store, not a
duplicated one.
"""
import argparse
import sys
from pathlib import Path

from rag import config
from rag.chunking import Chunk, chunk_document
from rag.embeddings import Embedder, get_embedder
from rag.vectorstore import get_client, get_collection

SUPPORTED_SUFFIXES = {".md", ".markdown", ".txt"}


def load_documents(documents_dir: Path) -> list[tuple[str, str]]:
    """Read every supported document under `documents_dir` as (filename, text)."""
    if not documents_dir.exists():
        raise FileNotFoundError(f"Documents directory not found: {documents_dir}")

    documents = []
    for path in sorted(documents_dir.rglob("*")):
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES:
            text = path.read_text(encoding="utf-8")
            if text.strip():
                documents.append((path.relative_to(documents_dir).as_posix(), text))

    if not documents:
        raise ValueError(f"No documents found in {documents_dir}")
    return documents


def build_chunks(
    documents: list[tuple[str, str]],
    size: int = config.CHUNK_SIZE,
    overlap: int = config.CHUNK_OVERLAP,
) -> list[Chunk]:
    """Chunk every document, renumbering chunk_index globally for stable IDs."""
    chunks: list[Chunk] = []
    for source, text in documents:
        for chunk in chunk_document(text, source=source, size=size, overlap=overlap):
            chunk.chunk_index = len(chunks)
            chunks.append(chunk)
    return chunks


def index_chunks(collection, chunks: list[Chunk], embedder: Embedder) -> None:
    """Embed chunks and write them to the collection in batches."""
    batch_size = 64
    for start in range(0, len(chunks), batch_size):
        batch = chunks[start : start + batch_size]
        collection.add(
            ids=[f"chunk-{chunk.chunk_index}" for chunk in batch],
            documents=[chunk.text for chunk in batch],
            embeddings=embedder.embed_documents([chunk.text for chunk in batch]),
            metadatas=[chunk.metadata() for chunk in batch],
        )


def ingest(
    documents_dir: Path | None = None,
    size: int = config.CHUNK_SIZE,
    overlap: int = config.CHUNK_OVERLAP,
    embedder: Embedder | None = None,
) -> int:
    """Rebuild the vector store from the document corpus. Returns the chunk count."""
    documents_dir = documents_dir or config.DOCUMENTS_DIR
    embedder = embedder or get_embedder()

    documents = load_documents(documents_dir)
    print(f"Loaded {len(documents)} documents from {documents_dir}")

    chunks = build_chunks(documents, size=size, overlap=overlap)
    print(f"Split into {len(chunks)} chunks (size={size}, overlap={overlap})")

    client = get_client()
    # Drop and recreate so re-running never leaves stale chunks from a document
    # that was edited or deleted.
    try:
        client.delete_collection(config.COLLECTION_NAME)
    except Exception:
        pass
    collection = get_collection(client)

    print(f"Embedding with {config.EMBEDDING_MODEL} ...")
    index_chunks(collection, chunks, embedder)

    total = collection.count()
    print(f"Indexed {total} chunks into '{config.COLLECTION_NAME}' at {config.CHROMA_DIR}")
    return total


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest documents into the vector store.")
    parser.add_argument("--documents-dir", type=Path, default=config.DOCUMENTS_DIR)
    parser.add_argument("--chunk-size", type=int, default=config.CHUNK_SIZE)
    parser.add_argument("--chunk-overlap", type=int, default=config.CHUNK_OVERLAP)
    args = parser.parse_args()

    ingest(
        documents_dir=args.documents_dir,
        size=args.chunk_size,
        overlap=args.chunk_overlap,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
