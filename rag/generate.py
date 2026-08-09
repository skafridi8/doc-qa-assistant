"""Grounded answer generation: retrieved context in, cited answer out.

This module is where hallucination is actually prevented. The relevance floor in
guardrails.py catches questions the corpus is nowhere near; this catches the harder
case -- a question phrased in company vocabulary that retrieves plausible-looking
chunks which do not in fact contain the answer.
"""
import re
from dataclasses import dataclass, field

from rag import config
from rag.llm import LLMError, LLMProvider, LLMResult
from rag.retriever import RetrievedChunk

SYSTEM_PROMPT = f"""You are the Meridian Logistics document assistant. You answer \
employee and support questions using ONLY the numbered context blocks supplied with \
each question.

Rules, in priority order:

1. Answer only from the context blocks. Never use general knowledge, never infer a \
fact that is not stated, and never fill a gap with something plausible.
2. If the context blocks do not contain the answer, reply with exactly this sentence \
and nothing else: "{config.ABSTAIN_ANSWER}"
3. Cite the block number for every fact you state, like [1] or [2][3]. A sentence \
carrying a fact with no citation is not acceptable.
4. If the context only partially answers the question, give the part that is \
supported, cite it, and say plainly which part you cannot answer from the documents.
5. If two blocks disagree, say so and cite both rather than silently choosing one.
6. Be concise and direct. Do not restate the question or add a preamble.

Answering from general knowledge is a failure even when the answer is correct. \
"{config.ABSTAIN_ANSWER}" is always a better answer than a guess."""

_CITATION = re.compile(r"\[(\d+)\]")


@dataclass
class Answer:
    """A generated answer with everything needed to verify and audit it."""

    text: str
    chunks: list[RetrievedChunk]
    citations: list[int] = field(default_factory=list)
    abstained: bool = False
    provider: str = ""
    model: str = ""
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def cited_chunks(self) -> list[RetrievedChunk]:
        """The subset of retrieved chunks the answer actually cited.

        Retrieval returns the top k regardless; only some get used. Showing the
        cited ones first is what makes an answer checkable in one glance.
        """
        return [self.chunks[i - 1] for i in self.citations if 1 <= i <= len(self.chunks)]

    def as_dict(self) -> dict:
        return {
            "answer": self.text,
            "abstained": self.abstained,
            "citations": self.citations,
            "sources": [chunk.as_dict() for chunk in self.chunks],
            "provider": self.provider,
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
        }


def build_context(chunks: list[RetrievedChunk]) -> str:
    """Render retrieved chunks as numbered blocks the model can cite by number."""
    blocks = []
    for number, chunk in enumerate(chunks, start=1):
        label = f"{chunk.source}" + (f" > {chunk.heading}" if chunk.heading else "")
        blocks.append(f"[{number}] Source: {label}\n{chunk.text}")
    return "\n\n---\n\n".join(blocks)


def build_prompt(question: str, chunks: list[RetrievedChunk]) -> str:
    """Assemble the user-turn prompt: context blocks, then the question."""
    return (
        "Context blocks:\n\n"
        f"{build_context(chunks)}\n\n"
        "---\n\n"
        f"Question: {question}\n\n"
        "Answer using only the context blocks above, citing block numbers."
    )


def parse_citations(text: str, max_block: int) -> list[int]:
    """Extract cited block numbers, in order of first appearance, deduplicated.

    Bounded by `max_block` so a model that invents a [9] against five blocks does
    not produce a citation the UI cannot resolve.
    """
    seen: list[int] = []
    for match in _CITATION.finditer(text):
        number = int(match.group(1))
        if 1 <= number <= max_block and number not in seen:
            seen.append(number)
    return seen


def is_abstention(text: str) -> bool:
    """Whether the model declined to answer.

    Compared loosely: the instruction asks for an exact sentence, but models
    occasionally add a full stop, wrap it in quotes, or prepend nothing else. A
    strict equality check would misclassify those as real answers, which is the
    dangerous direction to be wrong in.
    """
    normalised = text.strip().strip('"').rstrip(".").lower()
    target = config.ABSTAIN_ANSWER.rstrip(".").lower()
    return normalised == target or normalised.startswith(target)


def generate_answer(
    question: str,
    chunks: list[RetrievedChunk],
    provider: LLMProvider,
) -> Answer:
    """Ask the model to answer `question` from `chunks` and parse the result."""
    if not chunks:
        return Answer(
            text=config.ABSTAIN_ANSWER,
            chunks=[],
            abstained=True,
            provider=getattr(provider, "name", ""),
            model=getattr(provider, "model", ""),
        )

    result: LLMResult = provider.generate(SYSTEM_PROMPT, build_prompt(question, chunks))
    text = result.text.strip()

    if not text:
        raise LLMError("The model returned an empty response.")

    abstained = is_abstention(text)
    return Answer(
        text=text,
        chunks=chunks,
        citations=[] if abstained else parse_citations(text, len(chunks)),
        abstained=abstained,
        provider=result.provider,
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
    )
