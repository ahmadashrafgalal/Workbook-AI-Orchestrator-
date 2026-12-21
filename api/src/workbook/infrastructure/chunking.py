"""Recursive text splitter: prefers paragraph, then line, then sentence boundaries."""

import re

_SEPARATORS = ["\n\n", "\n", ". ", "。", "؟ ", "? ", "! ", "، ", ", ", " "]


def normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split(text: str, size: int, separators: list[str]) -> list[str]:
    if len(text) <= size:
        return [text]
    for i, sep in enumerate(separators):
        if sep in text:
            pieces: list[str] = []
            for part in text.split(sep):
                part = part + sep if sep.strip() else part
                if len(part) > size:
                    pieces.extend(_split(part, size, separators[i + 1 :]))
                elif part:
                    pieces.append(part)
            return pieces
    return [text[j : j + size] for j in range(0, len(text), size)]


def chunk_text(text: str, chunk_size: int = 1000, overlap: int = 150) -> list[str]:
    """Split into chunks of at most `chunk_size` characters, carrying `overlap` characters of context."""
    text = normalize(text)
    if not text:
        return []
    overlap = max(0, min(overlap, chunk_size // 2))
    chunks: list[str] = []
    current = ""
    for piece in _split(text, chunk_size, _SEPARATORS):
        sep = "" if not current or current.endswith((" ", "\n")) else " "
        if len(current) + len(sep) + len(piece) <= chunk_size:
            current += sep + piece
            continue
        if current.strip():
            chunks.append(current.strip())
        tail = current[-overlap:] if overlap else ""
        if tail and " " in tail:
            tail = tail[tail.index(" ") + 1 :]  # start the overlap on a word boundary
        current = f"{tail} {piece}" if tail else piece
        if len(current) > chunk_size:
            current = piece
    if current.strip():
        chunks.append(current.strip())
    return chunks
