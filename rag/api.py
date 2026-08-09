"""FastAPI backend exposing the document Q&A pipeline.

Run with: uvicorn rag.api:app --reload
Interactive docs at http://localhost:8000/docs
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from rag import config, observability
from rag.guardrails import ValidationError
from rag.pipeline import RagPipeline

_pipeline: RagPipeline | None = None


def get_pipeline() -> RagPipeline:
    """Lazily build one shared pipeline.

    Built once rather than per request so the embedding model is loaded a single
    time -- doing it per request would add seconds to every call.
    """
    global _pipeline
    if _pipeline is None:
        _pipeline = RagPipeline()
    return _pipeline


@asynccontextmanager
async def lifespan(app: FastAPI):
    observability.init_db()
    yield


app = FastAPI(
    title="Meridian Document Q&A Assistant",
    description=(
        "Ask natural-language questions about company documents and get answers "
        "grounded in those documents, with citations."
    ),
    version="1.0.0",
    lifespan=lifespan,
)


class AskRequest(BaseModel):
    """A question for the assistant."""

    question: str = Field(
        ...,
        min_length=config.MIN_QUESTION_CHARS,
        max_length=config.MAX_QUESTION_CHARS,
        description="The natural-language question to answer.",
        examples=["How many days of PTO do I get?"],
    )
    top_k: int | None = Field(
        default=None,
        ge=config.MIN_TOP_K,
        le=config.MAX_TOP_K,
        description=f"How many chunks to retrieve (default {config.TOP_K}).",
    )


class SourceModel(BaseModel):
    source: str
    doc_title: str
    heading: str
    score: float
    snippet: str


class AskResponse(BaseModel):
    question: str
    answer: str
    citations: list[int]
    sources: list[SourceModel]
    abstained: bool
    provider: str
    model: str
    latency_ms: int
    input_tokens: int
    output_tokens: int
    error: str | None = None


@app.get("/health", summary="Liveness and readiness")
def health() -> dict:
    """Report whether the service can actually answer questions.

    A green process with an empty vector store cannot, so `ready` reflects the
    indexed chunk count rather than just returning 200 unconditionally.
    """
    try:
        indexed = get_pipeline().retriever.count()
    except Exception as exc:  # noqa: BLE001
        return {"status": "degraded", "ready": False, "error": str(exc)}

    return {
        "status": "ok",
        "ready": indexed > 0,
        "indexed_chunks": indexed,
        "provider": config.LLM_PROVIDER,
        "hint": None if indexed else "Vector store is empty. Run `python -m rag.ingest`.",
    }


@app.post("/ask", response_model=AskResponse, summary="Ask a question")
def ask(request: AskRequest) -> AskResponse:
    """Answer a question from the document corpus, with citations."""
    try:
        result = get_pipeline().ask(request.question, top_k=request.top_k)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return AskResponse(**result.as_dict())


@app.get("/stats", summary="Observability summary and recent queries")
def stats(limit: int = 20) -> dict:
    """Aggregate usage stats plus the most recent queries.

    Exposed over HTTP so the audit trail is visible without opening the SQLite
    file -- observability nobody looks at is not observability.
    """
    limit = max(1, min(100, limit))
    return {
        "summary": observability.summary(),
        "recent": observability.recent_queries(limit=limit),
    }
