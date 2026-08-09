"""Split markdown documents into overlapping, heading-aware chunks.

Deliberately stdlib-only. Chunking is where most RAG systems quietly go wrong --
chunks that straddle two unrelated topics retrieve badly, and chunks that lose
their heading lose the context that makes them interpretable. Keeping this module
dependency-free means its behaviour is unit-testable without an API key, an
embedding model, or a vector store.
"""
import re
from dataclasses import dataclass, field

# A markdown ATX heading: one to six hashes, a space, then the text.
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")

# Sentence-ish boundary: terminator followed by whitespace. Good enough to avoid
# guillotining a sentence in half, without pulling in an NLP dependency.
_SENTENCE_END = re.compile(r"(?<=[.!?:])\s+")


@dataclass
class Chunk:
    """One retrievable unit of text plus the metadata needed to cite it."""

    text: str
    source: str
    doc_title: str
    heading: str
    chunk_index: int
    char_start: int

    def metadata(self) -> dict[str, str | int]:
        """Chroma metadata values must be scalars, so flatten to a plain dict."""
        return {
            "source": self.source,
            "doc_title": self.doc_title,
            "heading": self.heading,
            "chunk_index": self.chunk_index,
            "char_start": self.char_start,
        }


@dataclass
class _Section:
    """A run of body text under a single heading."""

    heading: str
    char_start: int
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines).strip()


def extract_title(text: str) -> str:
    """Return the document's first level-1 heading, or the first heading of any level."""
    fallback = ""
    for line in text.splitlines():
        match = _HEADING.match(line)
        if not match:
            continue
        level, heading_text = len(match.group(1)), match.group(2).strip()
        if level == 1:
            return heading_text
        fallback = fallback or heading_text
    return fallback


def split_into_sections(text: str) -> list[_Section]:
    """Group the document into sections keyed by their nearest preceding heading.

    Level-1 headings are treated as the document title rather than a section
    heading, so a section's heading is the level-2-or-deeper one above it.
    """
    sections: list[_Section] = []
    current = _Section(heading="", char_start=0)
    offset = 0

    for line in text.splitlines(keepends=True):
        match = _HEADING.match(line.rstrip("\n"))
        if match and len(match.group(1)) >= 2:
            if current.text:
                sections.append(current)
            current = _Section(heading=match.group(2).strip(), char_start=offset)
        elif match:
            # Level-1 heading -- the title. Starts a section with no heading of
            # its own so any preamble before the first real heading is kept.
            if current.text:
                sections.append(current)
            current = _Section(heading="", char_start=offset)
        else:
            current.lines.append(line.rstrip("\n"))
        offset += len(line)

    if current.text:
        sections.append(current)
    return sections


def _pack(text: str, size: int, overlap: int) -> list[tuple[str, int]]:
    """Pack text into <=size windows with `overlap` characters of tail carried over.

    Returns (chunk_text, offset_within_text) pairs. Splits on sentence boundaries
    where one falls inside the window; falls back to a hard cut for text with no
    sentence breaks (tables, long code blocks) so a pathological input can never
    produce an oversized chunk.
    """
    text = text.strip()
    if not text:
        return []
    if len(text) <= size:
        return [(text, 0)]

    pieces: list[tuple[str, int]] = []
    start = 0
    while start < len(text):
        end = start + size
        if end >= len(text):
            pieces.append((text[start:].strip(), start))
            break

        # Prefer the last sentence boundary inside the window, but only if it
        # leaves a chunk worth having -- otherwise take the hard cut.
        window = text[start:end]
        boundaries = [m.end() for m in _SENTENCE_END.finditer(window)]
        cut = boundaries[-1] if boundaries and boundaries[-1] > size // 2 else len(window)

        pieces.append((text[start : start + cut].strip(), start))
        advance = max(cut - overlap, 1)
        start += advance

    return [(chunk, offset) for chunk, offset in pieces if chunk]


def chunk_document(
    text: str,
    source: str,
    size: int,
    overlap: int,
) -> list[Chunk]:
    """Split one document into retrievable chunks.

    Sections are split on headings first, so a chunk rarely spans two topics, then
    each section is packed into `size`-character windows overlapping by `overlap`.
    The overlap keeps a fact that straddles a boundary findable from either side.
    """
    if overlap >= size:
        raise ValueError(f"overlap ({overlap}) must be smaller than size ({size})")

    title = extract_title(text)
    chunks: list[Chunk] = []

    for section in split_into_sections(text):
        for piece, offset in _pack(section.text, size, overlap):
            # Prefix the heading so an embedded chunk carries its own context --
            # "22 days per year" means little without "Annual paid time off".
            body = f"{section.heading}\n\n{piece}" if section.heading else piece
            chunks.append(
                Chunk(
                    text=body,
                    source=source,
                    doc_title=title,
                    heading=section.heading,
                    chunk_index=len(chunks),
                    char_start=section.char_start + offset,
                )
            )

    return chunks
