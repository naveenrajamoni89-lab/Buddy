"""Bounded text extraction from explicitly uploaded documents."""
from io import BytesIO
from pathlib import PureWindowsPath
from zipfile import BadZipFile, ZipFile

MAX_FILE = 8 * 1024 * 1024
MAX_TEXT = 120_000
TEXT_TYPES = {".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".cs"}


class KnowledgeError(ValueError):
    """A user-facing knowledge or memory error."""


def filename(value: str) -> str:
    if (not value or len(value) > 180 or PureWindowsPath(value).name != value
            or any(ord(char) < 32 for char in value) or ":" in value or "/" in value or "\\" in value):
        raise KnowledgeError("Provide a document filename without a path.")
    if PureWindowsPath(value).suffix.lower() not in TEXT_TYPES | {".pdf", ".docx"}:
        raise KnowledgeError("Choose a supported text, PDF, or DOCX file.")
    return value


def pdf_sections(data):
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(BytesIO(data), strict=False)
        if reader.is_encrypted:
            raise KnowledgeError("Encrypted PDFs must be unlocked before indexing.")
        if len(reader.pages) > 80:
            raise KnowledgeError("Choose a PDF with at most 80 pages.")
        for page_number, page in enumerate(reader.pages, start=1):
            yield f"page {page_number}", page.extract_text() or ""
    except (PdfReadError, ValueError, OSError) as error:
        if isinstance(error, KnowledgeError):
            raise
        raise KnowledgeError("The PDF could not be read.") from error


def docx_text(data):
    from docx import Document
    from docx.opc.exceptions import PackageNotFoundError
    from lxml.etree import XMLSyntaxError

    try:
        with ZipFile(BytesIO(data)) as archive:
            members = archive.infolist()
            if len(members) > 500 or sum(entry.file_size for entry in members) > 32 * 1024 * 1024:
                raise KnowledgeError("The DOCX expands beyond the indexing limit.")
        document = Document(BytesIO(data))
        paragraphs = [paragraph.text for paragraph in document.paragraphs]
        for table in document.tables:
            paragraphs.extend(" | ".join(cell.text for cell in row.cells) for row in table.rows)
        return "\n".join(paragraphs)
    except (BadZipFile, PackageNotFoundError, XMLSyntaxError, KeyError, OSError) as error:
        raise KnowledgeError("The DOCX could not be read.") from error


def chunks(name, data):
    extension = PureWindowsPath(filename(name)).suffix.lower()
    if not data or len(data) > MAX_FILE:
        raise KnowledgeError("Choose a nonempty file no larger than 8 MiB.")
    if extension == ".pdf":
        sections = pdf_sections(data)
    elif extension == ".docx":
        sections = [("", docx_text(data))]
    else:
        encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        try:
            sections = [("", data.decode(encoding))]
        except UnicodeError as error:
            raise KnowledgeError("Text files must use UTF-8 or UTF-16 with a BOM.") from error
    results = []
    total = 0
    for label, text in sections:
        if "\x00" in text:
            raise KnowledgeError("The document contains binary text.")
        text = " ".join(text.split())
        total += len(text)
        if total > MAX_TEXT:
            raise KnowledgeError("The extracted text exceeds 120,000 characters.")
        part = 1
        start = 0
        while start < len(text):
            end = min(start + 600, len(text))
            if end < len(text):
                space = text.rfind(" ", start + 300, end)
                if space > start:
                    end = space
            results.append((f"{label}, part {part}" if label else f"part {part}", text[start:end].strip()))
            if end == len(text):
                break
            start = max(start + 1, end - 65)
            part += 1
    if not results:
        raise KnowledgeError("This file has no extractable text. Scanned pages require OCR.")
    return results

