"""Tests for document chunking.

Chunking is the quietest failure mode in a RAG system: nothing errors, retrieval
just gets worse. These assert the properties that make chunks retrievable -- they
stay within the size budget, they overlap, they carry their heading, and no text
is silently dropped.
"""
import pytest

from rag.chunking import chunk_document, extract_title, split_into_sections

DOCUMENT = """# Employee Handbook

Some preamble before the first real heading.

## Paid Time Off

Full-time employees accrue 22 days of PTO per year. Up to 5 unused days may be
carried into the following calendar year. Carried days expire on 31 March.

## Security

Passwords must be at least 14 characters. SMS is not an accepted second factor
at this company and was disabled in 2023.
"""


class TestExtractTitle:
    def test_returns_level_one_heading(self):
        assert extract_title(DOCUMENT) == "Employee Handbook"

    def test_falls_back_to_first_heading_of_any_level(self):
        assert extract_title("## Only A Subheading\n\nBody text.") == "Only A Subheading"

    def test_returns_empty_string_when_no_headings(self):
        assert extract_title("Just a paragraph with no headings.") == ""


class TestSplitIntoSections:
    def test_splits_on_level_two_headings(self):
        headings = [section.heading for section in split_into_sections(DOCUMENT)]
        assert "Paid Time Off" in headings
        assert "Security" in headings

    def test_preamble_before_first_subheading_is_kept(self):
        sections = split_into_sections(DOCUMENT)
        assert any("preamble" in section.text for section in sections)

    def test_level_one_heading_is_not_treated_as_a_section_heading(self):
        # The document title belongs to the doc, not to a section -- otherwise
        # every chunk in the file would be prefixed with it.
        assert "Employee Handbook" not in [s.heading for s in split_into_sections(DOCUMENT)]


class TestChunkDocument:
    def test_produces_chunks(self):
        assert chunk_document(DOCUMENT, source="handbook.md", size=200, overlap=40)

    def test_every_chunk_carries_citation_metadata(self):
        for chunk in chunk_document(DOCUMENT, source="handbook.md", size=200, overlap=40):
            assert chunk.source == "handbook.md"
            assert chunk.doc_title == "Employee Handbook"
            assert chunk.text.strip()
            assert chunk.char_start >= 0

    def test_chunk_indices_are_sequential(self):
        chunks = chunk_document(DOCUMENT, source="handbook.md", size=200, overlap=40)
        assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))

    def test_chunks_stay_near_the_size_budget(self):
        size = 200
        for chunk in chunk_document(DOCUMENT, source="handbook.md", size=size, overlap=40):
            body = chunk.text.split("\n\n", 1)[-1] if chunk.heading else chunk.text
            # The heading prefix is added on top of the budget, so measure the body.
            assert len(body) <= size + 50, f"chunk overshot the budget: {len(body)}"

    def test_no_content_is_lost(self):
        # Every distinctive fact in the source must survive into some chunk.
        chunks = chunk_document(DOCUMENT, source="handbook.md", size=200, overlap=40)
        combined = " ".join(chunk.text for chunk in chunks)
        for fact in ["22 days", "31 March", "14 characters", "2023"]:
            assert fact in combined, f"chunking dropped {fact!r}"

    def test_heading_is_prefixed_to_the_chunk_body(self):
        # Without this a chunk reading "22 days per year" is unretrievable, because
        # nothing in its text says what the 22 days are.
        chunks = chunk_document(DOCUMENT, source="handbook.md", size=200, overlap=40)
        pto = [c for c in chunks if "22 days" in c.text][0]
        assert pto.heading == "Paid Time Off"
        assert pto.text.startswith("Paid Time Off")

    def test_long_section_splits_with_overlap(self):
        # Sentences numbered so the overlap is observable.
        body = " ".join(f"Sentence number {n} of the section." for n in range(1, 40))
        chunks = chunk_document(f"# T\n\n## S\n\n{body}", source="s.md", size=200, overlap=80)
        assert len(chunks) > 1

        bodies = [chunk.text.split("\n\n", 1)[1] for chunk in chunks]
        # Consecutive chunks must share text, or a fact on a boundary is findable
        # from neither side.
        assert any(
            set(bodies[i].split()) & set(bodies[i + 1].split()) for i in range(len(bodies) - 1)
        )

    def test_text_with_no_sentence_boundaries_still_respects_the_budget(self):
        # A markdown table or a long code block has no sentence breaks to cut on.
        # The hard-cut fallback has to keep it inside the budget anyway.
        body = "|" + "col|" * 400
        chunks = chunk_document(f"# T\n\n## S\n\n{body}", source="t.md", size=200, overlap=40)
        assert len(chunks) > 1
        for chunk in chunks:
            assert len(chunk.text.split("\n\n", 1)[1]) <= 250


class TestEdgeCases:
    def test_empty_document_produces_no_chunks(self):
        assert chunk_document("", source="empty.md", size=200, overlap=40) == []

    def test_whitespace_only_document_produces_no_chunks(self):
        assert chunk_document("   \n\n  \t \n", source="blank.md", size=200, overlap=40) == []

    def test_document_shorter_than_one_chunk_produces_one_chunk(self):
        chunks = chunk_document("# Title\n\n## S\n\nShort body.", "s.md", size=800, overlap=150)
        assert len(chunks) == 1
        assert "Short body." in chunks[0].text

    def test_document_with_no_headings_still_chunks(self):
        chunks = chunk_document("Plain text with no headings at all.", "p.md", 200, 40)
        assert len(chunks) == 1
        assert chunks[0].heading == ""

    def test_overlap_not_smaller_than_size_is_rejected(self):
        # Left unguarded this loops forever rather than failing, so it has to raise.
        with pytest.raises(ValueError, match="overlap"):
            chunk_document(DOCUMENT, source="handbook.md", size=100, overlap=100)
