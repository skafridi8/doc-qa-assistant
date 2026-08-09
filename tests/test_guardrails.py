"""Tests for input validation, the relevance floor, and citation parsing.

The load-bearing assertion in this file is that the relevance floor prevents the
LLM from being called at all. Checking only the returned text would pass even if
the model ran and was ignored -- which would mean paying for tokens on every
unanswerable question and leaving a hallucination path open. Hence the spy.
"""
import pytest

from rag import config
from rag.generate import build_context, is_abstention, parse_citations
from rag.guardrails import ValidationError, clamp_top_k, should_abstain, validate_question
from rag.pipeline import RagPipeline
from rag.retriever import RetrievedChunk


def chunk(score: float, source: str = "doc.md") -> RetrievedChunk:
    return RetrievedChunk(
        text="Some retrieved text.", source=source, doc_title="Doc", heading="H", score=score
    )


class TestValidateQuestion:
    def test_accepts_a_normal_question(self):
        assert validate_question("How many PTO days do I get?") == "How many PTO days do I get?"

    def test_strips_surrounding_whitespace(self):
        assert validate_question("  How many days?  ") == "How many days?"

    def test_collapses_internal_whitespace(self):
        # Two spellings of the same question should embed identically.
        assert validate_question("How    many   days?") == "How many days?"

    def test_rejects_empty(self):
        with pytest.raises(ValidationError):
            validate_question("")

    def test_rejects_whitespace_only(self):
        with pytest.raises(ValidationError):
            validate_question("      ")

    def test_rejects_none(self):
        with pytest.raises(ValidationError):
            validate_question(None)

    def test_rejects_non_string(self):
        with pytest.raises(ValidationError):
            validate_question(12345)

    def test_rejects_too_short(self):
        with pytest.raises(ValidationError, match="too short"):
            validate_question("hi")

    def test_rejects_too_long(self):
        with pytest.raises(ValidationError, match="too long"):
            validate_question("a" * (config.MAX_QUESTION_CHARS + 1))

    def test_accepts_exactly_the_maximum_length(self):
        assert len(validate_question("a" * config.MAX_QUESTION_CHARS)) == config.MAX_QUESTION_CHARS

    def test_strips_control_characters(self):
        cleaned = validate_question("How many\x00 days\x07 do I get?")
        assert "\x00" not in cleaned and "\x07" not in cleaned

    def test_keeps_newlines_and_tabs(self):
        # A question pasted out of a document legitimately contains these.
        assert "\n" in validate_question("First line\nSecond line of the question")

    def test_normalises_unicode_lookalikes(self):
        # Full-width characters fold to ASCII, so visually identical questions
        # produce one embedding rather than two.
        assert validate_question("ＰＴＯ days") == "PTO days"


class TestClampTopK:
    def test_none_gives_the_default(self):
        assert clamp_top_k(None) == config.TOP_K

    def test_within_range_is_unchanged(self):
        assert clamp_top_k(3) == 3

    def test_above_maximum_is_clamped(self):
        assert clamp_top_k(10_000) == config.MAX_TOP_K

    def test_below_minimum_is_clamped(self):
        assert clamp_top_k(0) == config.MIN_TOP_K
        assert clamp_top_k(-7) == config.MIN_TOP_K


class TestShouldAbstain:
    def test_abstains_on_no_chunks(self):
        assert should_abstain([]) is True

    def test_abstains_when_every_chunk_is_below_the_floor(self):
        low = config.MIN_RELEVANCE - 0.05
        assert should_abstain([chunk(low), chunk(low - 0.1)]) is True

    def test_answers_when_any_chunk_clears_the_floor(self):
        # Judged on the best chunk, not the average -- one strong match is enough,
        # and averaging would let weak neighbours veto a good hit.
        assert should_abstain([chunk(config.MIN_RELEVANCE + 0.2), chunk(0.01)]) is False

    def test_score_exactly_at_the_floor_is_answerable(self):
        assert should_abstain([chunk(config.MIN_RELEVANCE)]) is False


class TestFloorSkipsTheModel:
    """The relevance floor must short-circuit before generation."""

    def test_low_relevance_never_calls_the_model(self, retriever, spy_provider, monkeypatch):
        monkeypatch.setattr(
            "rag.guardrails.config.MIN_RELEVANCE", 0.99
        )  # force every retrieval below the floor
        pipeline = RagPipeline(retriever=retriever, provider=spy_provider, log=False)

        result = pipeline.ask("Some question the corpus does not cover")

        assert result.abstained is True
        assert result.answer == config.ABSTAIN_ANSWER
        assert spy_provider.called is False, "the model was called despite the relevance floor"
        # No call means no spend, which is half the point of the guard.
        assert result.input_tokens == 0
        assert result.output_tokens == 0

    def test_sufficient_relevance_does_call_the_model(self, retriever, spy_provider, monkeypatch):
        monkeypatch.setattr("rag.guardrails.config.MIN_RELEVANCE", 0.0)
        pipeline = RagPipeline(retriever=retriever, provider=spy_provider, log=False)

        result = pipeline.ask("What is the PTO policy?")

        assert spy_provider.called is True
        assert result.abstained is False
        assert result.input_tokens == 100

    def test_invalid_input_is_rejected_before_retrieval(self, retriever, spy_provider):
        pipeline = RagPipeline(retriever=retriever, provider=spy_provider, log=False)
        with pytest.raises(ValidationError):
            pipeline.ask("x")
        assert spy_provider.called is False


class TestParseCitations:
    def test_extracts_cited_block_numbers(self):
        assert parse_citations("Per [1] and [3], yes.", max_block=5) == [1, 3]

    def test_deduplicates_while_preserving_order(self):
        assert parse_citations("[2] then [1] then [2] again.", max_block=5) == [2, 1]

    def test_drops_out_of_range_citations(self):
        # A model inventing [9] against 5 blocks must not produce a citation the
        # UI cannot resolve.
        assert parse_citations("See [9] and [2].", max_block=5) == [2]

    def test_no_citations_gives_an_empty_list(self):
        assert parse_citations("An answer with no citations at all.", max_block=5) == []

    def test_handles_adjacent_citations(self):
        assert parse_citations("Both apply [1][2].", max_block=5) == [1, 2]


class TestIsAbstention:
    def test_matches_the_exact_sentence(self):
        assert is_abstention(config.ABSTAIN_ANSWER) is True

    def test_tolerates_surrounding_whitespace_and_quotes(self):
        assert is_abstention(f'  "{config.ABSTAIN_ANSWER}"  ') is True

    def test_is_case_insensitive(self):
        assert is_abstention(config.ABSTAIN_ANSWER.upper()) is True

    def test_tolerates_a_trailing_elaboration(self):
        # Erring toward detecting a refusal: reading a decline as a real answer is
        # the dangerous direction to be wrong in.
        assert is_abstention(config.ABSTAIN_ANSWER + " The documents cover PTO only.") is True

    def test_a_real_answer_is_not_an_abstention(self):
        assert is_abstention("Employees get 22 days of PTO per year [1].") is False


class TestBuildContext:
    def test_numbers_blocks_from_one(self):
        context = build_context([chunk(0.9, "a.md"), chunk(0.8, "b.md")])
        assert "[1]" in context and "[2]" in context

    def test_labels_each_block_with_its_source(self):
        context = build_context([chunk(0.9, "pto.md")])
        assert "pto.md" in context

    def test_empty_input_gives_empty_context(self):
        assert build_context([]) == ""
