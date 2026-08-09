"""The end-to-end ask pipeline: validate, retrieve, guard, generate, log.

One entry point shared by the API, the CLI, and the eval harness. Having a single
implementation is what makes the eval numbers mean anything -- if the harness
reproduced the pipeline instead of calling it, it would be measuring a copy.
"""
import time
from dataclasses import dataclass, field

from rag import config, observability
from rag.generate import Answer, generate_answer
from rag.guardrails import ValidationError, clamp_top_k, should_abstain, validate_question
from rag.llm import LLMError, LLMProvider, get_provider
from rag.retriever import Retriever


@dataclass
class AskResult:
    """The answer plus the diagnostics that make it auditable."""

    question: str
    answer: str
    citations: list[int] = field(default_factory=list)
    sources: list[dict] = field(default_factory=list)
    abstained: bool = False
    provider: str = ""
    model: str = ""
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    error: str | None = None

    def as_dict(self) -> dict:
        return {
            "question": self.question,
            "answer": self.answer,
            "citations": self.citations,
            "sources": self.sources,
            "abstained": self.abstained,
            "provider": self.provider,
            "model": self.model,
            "latency_ms": self.latency_ms,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "error": self.error,
        }


class RagPipeline:
    """Wires retrieval, guardrails, generation, and logging into one call."""

    def __init__(
        self,
        retriever: Retriever | None = None,
        provider: LLMProvider | None = None,
        log: bool = True,
    ) -> None:
        self._retriever = retriever
        self._provider = provider
        self.log = log
        if self.log:
            observability.init_db()

    @property
    def retriever(self) -> Retriever:
        if self._retriever is None:
            self._retriever = Retriever()
        return self._retriever

    @property
    def provider(self) -> LLMProvider:
        if self._provider is None:
            self._provider = get_provider()
        return self._provider

    def ask(self, question: str, top_k: int | None = None) -> AskResult:
        """Answer a question from the document corpus.

        Raises ValidationError for bad input -- that is the caller's bug to fix and
        should surface as a 4xx. Every other failure is caught and returned as a
        result carrying an error message, because a retrieval or provider problem
        should degrade to a readable message rather than a stack trace.
        """
        question = validate_question(question)
        top_k = clamp_top_k(top_k)
        started = time.perf_counter()

        result = AskResult(question=question, answer="", provider="", model="")
        chunks = []

        try:
            chunks = self.retriever.search(question, top_k=top_k)
            result.sources = [chunk.as_dict() for chunk in chunks]

            if should_abstain(chunks):
                # Below the relevance floor: abstain without calling the model. No
                # LLM call means no tokens spent and nothing that could be invented.
                result.answer = config.ABSTAIN_ANSWER
                result.abstained = True
                result.provider = getattr(self.provider, "name", "")
                result.model = getattr(self.provider, "model", "")
            else:
                answer: Answer = generate_answer(question, chunks, self.provider)
                result.answer = answer.text
                result.citations = answer.citations
                result.abstained = answer.abstained
                result.provider = answer.provider
                result.model = answer.model
                result.input_tokens = answer.input_tokens
                result.output_tokens = answer.output_tokens

        except LLMError as exc:
            result.error = str(exc)
            result.answer = (
                "The assistant could not generate an answer. " + str(exc)
            )
        except Exception as exc:  # noqa: BLE001 - surface, don't crash the request
            result.error = f"{type(exc).__name__}: {exc}"
            result.answer = "The assistant hit an unexpected error. See the logs for detail."

        result.latency_ms = int((time.perf_counter() - started) * 1000)

        if self.log:
            observability.log_query(
                question=question,
                provider=result.provider,
                model=result.model,
                top_k=top_k,
                retrieved=[
                    {"source": c.source, "heading": c.heading, "score": round(c.score, 4)}
                    for c in chunks
                ],
                answer=result.answer,
                citations=result.citations,
                abstained=result.abstained,
                latency_ms=result.latency_ms,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
                error=result.error,
            )

        return result


__all__ = ["AskResult", "RagPipeline", "ValidationError"]
