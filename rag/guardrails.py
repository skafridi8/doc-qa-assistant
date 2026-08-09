"""Input validation and the low-relevance abstain check.

Two of the three hallucination guards live here. The third -- the grounding
instruction that stops the model answering from general knowledge -- lives in the
system prompt in generate.py, because it has to be enforced by the model itself.

Division of labour, measured against this corpus:

  guardrails.py  rejects malformed input, and abstains on questions the corpus is
                 nowhere near (off-domain queries score 0.07-0.11 at top-1)
  generate.py    abstains on questions phrased in company vocabulary that the
                 documents nevertheless do not answer (these score ~0.47, so no
                 threshold can separate them from real questions)
"""
import re
import unicodedata

from rag import config
from rag.retriever import RetrievedChunk


class ValidationError(ValueError):
    """The question was rejected before any retrieval or generation happened."""


# Strip control characters but keep newlines and tabs -- a question pasted from a
# document legitimately contains those.
_CONTROL_CHARS = re.compile(r"[^\S\n\t]|[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def validate_question(question: str) -> str:
    """Validate and normalise a question, or raise ValidationError.

    Returns the cleaned question, which is what should be embedded and logged --
    normalising once here means the retriever, the log, and the eval harness all
    see the same string.
    """
    if question is None or not isinstance(question, str):
        raise ValidationError("A question is required.")

    # NFKC folds lookalike Unicode forms so that visually identical questions
    # embed identically rather than producing two different vectors.
    cleaned = unicodedata.normalize("NFKC", question)
    cleaned = "".join(
        char for char in cleaned if char in "\n\t" or unicodedata.category(char)[0] != "C"
    )
    cleaned = re.sub(r"[ \t]+", " ", cleaned).strip()

    if not cleaned:
        raise ValidationError("A question is required.")
    if len(cleaned) < config.MIN_QUESTION_CHARS:
        raise ValidationError(
            f"That question is too short -- please use at least "
            f"{config.MIN_QUESTION_CHARS} characters."
        )
    if len(cleaned) > config.MAX_QUESTION_CHARS:
        raise ValidationError(
            f"That question is too long ({len(cleaned)} characters). "
            f"Please keep it under {config.MAX_QUESTION_CHARS}."
        )
    return cleaned


def clamp_top_k(top_k: int | None) -> int:
    """Bound top_k to a sane range, defaulting when absent."""
    if top_k is None:
        return config.TOP_K
    return max(config.MIN_TOP_K, min(config.MAX_TOP_K, int(top_k)))


def should_abstain(chunks: list[RetrievedChunk]) -> bool:
    """Whether retrieval was too weak to be worth asking the model about.

    Returning True here skips the LLM call entirely. That is the point: it is both
    the cheapest possible answer to an unanswerable question and the strongest
    possible hallucination guard, since a model that is never called cannot invent
    anything.
    """
    if not chunks:
        return True
    return max(chunk.score for chunk in chunks) < config.MIN_RELEVANCE
