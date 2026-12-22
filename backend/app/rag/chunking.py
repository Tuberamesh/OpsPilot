import re
from dataclasses import dataclass

from app.rag.parsers import ExtractedSection


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    text: str
    page_number: int | None
    section: str | None
    source_start: int
    source_end: int


def chunk_sections(
    sections: list[ExtractedSection],
    *,
    chunk_size: int,
    overlap: int,
) -> list[TextChunk]:
    if chunk_size < 1:
        raise ValueError("chunk_size must be greater than zero.")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be at least zero and smaller than chunk_size.")

    chunks: list[TextChunk] = []
    for section in sections:
        text = section.text.strip()
        if not text:
            continue
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            if end < len(text):
                boundary = _preferred_boundary(text, start, end)
                if boundary > start:
                    end = boundary

            visible_start = start
            while visible_start < end and text[visible_start].isspace():
                visible_start += 1
            visible_end = end
            while visible_end > visible_start and text[visible_end - 1].isspace():
                visible_end -= 1
            if visible_start < visible_end:
                chunks.append(
                    TextChunk(
                        chunk_index=len(chunks),
                        text=text[visible_start:visible_end],
                        page_number=section.page_number,
                        section=section.section,
                        source_start=visible_start,
                        source_end=visible_end,
                    )
                )

            if end >= len(text):
                break
            next_start = max(start + 1, end - overlap)
            next_start = _next_boundary(text, next_start, end)
            start = next_start
    return chunks


def _preferred_boundary(text: str, start: int, end: int) -> int:
    minimum = start + (end - start) // 2
    candidates = [
        text.rfind("\n\n", start, end),
        text.rfind("\n", start, end),
        text.rfind(". ", start, end),
        text.rfind("? ", start, end),
        text.rfind("! ", start, end),
        text.rfind("; ", start, end),
        text.rfind(" ", start, end),
    ]
    valid = [candidate + 1 for candidate in candidates if candidate >= minimum]
    return max(valid) if valid else end


def _next_boundary(text: str, start: int, end: int) -> int:
    search_end = min(end, start + 80)
    paragraph = text.find("\n\n", start, search_end)
    if paragraph >= 0:
        return paragraph + 2
    whitespace = re.search(r"\s", text[start:search_end])
    if whitespace:
        return start + whitespace.end()
    return start
