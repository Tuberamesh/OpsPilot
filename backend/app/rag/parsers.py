import re
from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader


class DocumentParseError(ValueError):
    pass


@dataclass(frozen=True)
class ExtractedSection:
    text: str
    page_number: int | None = None
    section: str | None = None


def extract_document(content: bytes, extension: str) -> list[ExtractedSection]:
    if extension == ".pdf":
        sections = _extract_pdf(content)
    elif extension in {".txt", ".md"}:
        text = _decode_text(content)
        sections = _extract_markdown_sections(text) if extension == ".md" else [
            ExtractedSection(text=text)
        ]
    else:
        raise DocumentParseError("Unsupported document extension.")

    if not any(section.text.strip() for section in sections):
        raise DocumentParseError(
            "No extractable text was found. Scanned PDFs require OCR, which is not enabled."
        )
    return sections


def _decode_text(content: bytes) -> str:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise DocumentParseError("Text documents must use UTF-8 encoding.") from error
    if "\x00" in text:
        raise DocumentParseError("Text document contains binary data.")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _extract_pdf(content: bytes) -> list[ExtractedSection]:
    try:
        reader = PdfReader(BytesIO(content), strict=False)
        if reader.is_encrypted:
            raise DocumentParseError("Encrypted PDFs are not supported.")
        return [
            ExtractedSection(text=page.extract_text() or "", page_number=index)
            for index, page in enumerate(reader.pages, start=1)
        ]
    except DocumentParseError:
        raise
    except Exception as error:
        raise DocumentParseError("PDF could not be parsed.") from error


def _extract_markdown_sections(text: str) -> list[ExtractedSection]:
    sections: list[ExtractedSection] = []
    current_heading: str | None = None
    current_lines: list[str] = []

    def flush() -> None:
        section_text = "\n".join(current_lines).strip()
        if section_text:
            sections.append(ExtractedSection(text=section_text, section=current_heading))

    for line in text.splitlines():
        heading = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        if heading:
            flush()
            current_heading = heading.group(1).strip()
            current_lines = [line]
        else:
            current_lines.append(line)
    flush()
    return sections
