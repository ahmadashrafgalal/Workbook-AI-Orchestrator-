"""Text extraction from uploaded files, with content sniffing (the extension alone is not trusted)."""

import csv
import html
import io
import json
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import PurePath


class ExtractionError(Exception):
    pass


def _decode(data: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-16", "cp1256", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _looks_binary(data: bytes) -> bool:
    sample = data[:4096]
    return b"\x00" in sample and not sample.startswith((b"\xff\xfe", b"\xfe\xff"))


def _pdf(data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("Password-protected PDFs are not supported")
        text = "\n\n".join((page.extract_text() or "") for page in reader.pages)
    except PdfReadError as exc:
        raise ExtractionError(f"Could not read PDF: {exc}") from exc
    if not text.strip():
        raise ExtractionError("No text found in this PDF (scanned images need OCR, which is not enabled)")
    return text


def _docx(data: bytes) -> str:
    import docx

    try:
        document = docx.Document(io.BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise ExtractionError("Could not read Word document") from exc
    parts = [p.text for p in document.paragraphs]
    for table in document.tables:
        for row in table.rows:
            parts.append(" | ".join(cell.text.strip() for cell in row.cells))
    return "\n".join(parts)


def _csv(data: bytes) -> str:
    rows = csv.reader(io.StringIO(_decode(data)))
    return "\n".join(", ".join(cell.strip() for cell in row) for row in rows)


def _json(data: bytes) -> str:
    raw = _decode(data)
    try:
        return json.dumps(json.loads(raw), ensure_ascii=False, indent=2)
    except ValueError:
        return raw


def _html(data: bytes) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", _decode(data))
    return html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))


def _text(data: bytes) -> str:
    return _decode(data)


@dataclass(frozen=True)
class Format:
    extractor: Callable[[bytes], str]
    sniff: Callable[[bytes], bool]
    content_type: str


FORMATS: dict[str, Format] = {
    ".pdf": Format(_pdf, lambda d: d[:1024].lstrip().startswith(b"%PDF-"), "application/pdf"),
    ".docx": Format(
        _docx,
        lambda d: d.startswith(b"PK\x03\x04"),
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ),
    ".txt": Format(_text, lambda d: not _looks_binary(d), "text/plain"),
    ".md": Format(_text, lambda d: not _looks_binary(d), "text/markdown"),
    ".csv": Format(_csv, lambda d: not _looks_binary(d), "text/csv"),
    ".json": Format(_json, lambda d: not _looks_binary(d), "application/json"),
    ".html": Format(_html, lambda d: not _looks_binary(d), "text/html"),
    ".htm": Format(_html, lambda d: not _looks_binary(d), "text/html"),
}
SUPPORTED_EXTENSIONS = frozenset(FORMATS)


def extension_of(filename: str) -> str:
    return PurePath(filename).suffix.lower()


def check_content(filename: str, data: bytes) -> str:
    """Validate that the bytes match the declared type. Returns the content type."""
    fmt = FORMATS.get(extension_of(filename))
    if fmt is None:
        raise ExtractionError(f"Unsupported file type: {filename}")
    if not data:
        raise ExtractionError(f"{filename} is empty")
    if not fmt.sniff(data):
        raise ExtractionError(f"{filename} does not look like a valid {extension_of(filename)} file")
    return fmt.content_type


def extract_text(filename: str, data: bytes) -> str:
    fmt = FORMATS.get(extension_of(filename))
    if fmt is None:
        raise ExtractionError(f"Unsupported file type: {filename}")
    return fmt.extractor(data)
