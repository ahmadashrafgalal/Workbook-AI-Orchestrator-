"""Turn extracted blocks into parent sections and child retrieval units.

* **Sections** (parents) follow the document's structure: a heading and its text, one JSON record, or a group
  of table rows. They are what the language model reads.
* **Children** are small, precise units that get embedded and keyword-indexed: overlapping windows of a
  section, single table rows, and the sample questions of a JSON record. A child match returns its section.

Every child is embedded with a *contextual header* (document title › heading path) so a passage such as
"30 days" still knows it belongs to "Leave › Annual leave".
"""

from __future__ import annotations

from dataclasses import dataclass, field

from workbook.infrastructure.chunking import chunk_text, normalize
from workbook.infrastructure.extractors.blocks import Block
from workbook.infrastructure.textnorm import index_text

SEP = " › "
MIN_SECTION_CHARS = 120  # shorter sections are folded into the next one


@dataclass
class Child:
    text: str  # what is shown as the matched snippet
    embed_text: str  # what is embedded (contextual header + text)
    search_text: str  # what is keyword-indexed (normalised)
    kind: str = "chunk"  # chunk | row | question


@dataclass
class Section:
    heading: str
    content: str
    meta: dict = field(default_factory=dict)
    children: list[Child] = field(default_factory=list)


def parent_limit(child_size: int) -> int:
    return max(1500, min(child_size * 4, 6000))


def _header(doc_title: str, heading: str) -> str:
    if heading and doc_title and heading.split(SEP, 1)[0].strip() == doc_title.strip():
        return heading  # the heading path already starts with the document title (its H1)
    return SEP.join(x for x in (doc_title, heading) if x)


def _windows(section: Section, doc_title: str, child_size: int, overlap: int) -> None:
    header = _header(doc_title, section.heading)
    for piece in chunk_text(section.content, child_size, overlap):
        section.children.append(Child(piece, f"{header}\n{piece}", index_text(section.heading, piece)))


def build_sections(blocks: list[Block], *, doc_title: str, child_size: int, overlap: int) -> list[Section]:
    limit = parent_limit(child_size)
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    buf: list[str] = []
    buf_meta: dict = {}
    carry = ""  # a too-short section waiting to be folded into the next one
    carry_heading = ""

    def heading_path() -> str:
        return SEP.join(t for _, t in stack)

    def emit_text(heading: str, text: str, meta: dict, fold: bool = False) -> None:
        nonlocal carry, carry_heading
        text = normalize(f"{carry}\n{text}" if carry else text)
        carry = ""
        if not text:
            return
        if fold and len(text) < MIN_SECTION_CHARS:
            # Fold into the next section; its heading travels inside the text so nothing is lost.
            carry_heading = heading
            carry = f"{heading.rsplit(SEP, 1)[-1]}\n{text}" if heading else text
            return
        parts = [text] if len(text) <= limit else chunk_text(text, limit, 0)
        for i, part in enumerate(parts):
            s = Section(heading, part, dict(meta, part=i + 1) if len(parts) > 1 else dict(meta))
            _windows(s, doc_title, child_size, overlap)
            sections.append(s)

    def flush(next_level: int | None = None) -> None:
        nonlocal buf_meta
        if buf:
            # A short text is folded forward only when it introduces deeper subsections (a preamble);
            # a short sibling section (an FAQ answer, a one-line rule) stays on its own.
            fold = next_level is not None and next_level > (stack[-1][0] if stack else 0)
            emit_text(heading_path(), "\n\n".join(buf), buf_meta, fold)
        buf.clear()
        buf_meta = {}

    rows: list[Block] = []

    def flush_rows() -> None:
        if not rows:
            return
        header = rows[0].meta.get("header", "")
        heading = SEP.join(x for x in (heading_path(), rows[0].table if rows[0].table != "table" else "") if x)
        group: list[Block] = []
        groups: list[list[Block]] = []
        size = len(header)
        table_limit = min(limit, 1400)  # a matched row brings its neighbours, not the whole table
        for r in rows:
            if group and size + len(r.text) > table_limit:
                groups.append(group)
                group, size = [], len(header)
            group.append(r)
            size += len(r.text) + 1
        groups.append(group)
        for g in groups:
            content = "\n".join(([header] if header else []) + [r.text for r in g])
            s = Section(heading, content, {"rows": [g[0].meta.get("row"), g[-1].meta.get("row")]})
            hdr = _header(doc_title, heading)
            s.children = [Child(r.text, f"{hdr}\n{r.text}", index_text(heading, r.text), "row") for r in g]
            sections.append(s)
        rows.clear()

    for b in blocks:
        if b.kind == "title":
            continue
        if b.kind != "row":
            flush_rows()
        if b.kind == "heading":
            flush(b.level)
            while stack and stack[-1][0] >= b.level:
                stack.pop()
            stack.append((b.level, b.text.strip()))
        elif b.kind == "text":
            if not buf:
                buf_meta = dict(b.meta)
            buf.append(b.text)
        elif b.kind == "row":
            flush()
            rows.append(b)
        elif b.kind == "record":
            flush()
            _record(b, sections, doc_title, child_size, overlap, limit)
    flush_rows()
    flush()
    if carry:  # trailing short text: keep it as its own section, under its own heading
        text = normalize(carry)
        if carry_heading and text.startswith(carry_heading.rsplit(SEP, 1)[-1]):
            text = text.split("\n", 1)[-1].strip() if "\n" in text else text
        s = Section(carry_heading, text)
        _windows(s, doc_title, child_size, overlap)
        sections.append(s)
    return sections


def _record(b: Block, sections: list[Section], doc_title: str, child_size: int, overlap: int, limit: int) -> None:
    heading = SEP.join([*b.path, b.title] if b.title else list(b.path))
    content = normalize(f"{b.title}\n{b.text}" if b.title else b.text)
    meta = dict(b.meta)
    if b.keywords:
        meta["keywords"] = b.keywords
    s = Section(heading, content if len(content) <= limit * 2 else content[: limit * 2], meta)
    hdr = _header(doc_title, heading)
    pieces = [content] if len(content) <= child_size * 1.5 else chunk_text(content, child_size, overlap)
    extra = " ".join(b.keywords)
    s.children = [Child(p, f"{hdr}\n{p}", index_text(heading, p, extra)) for p in pieces]
    for q in b.questions:  # multi-vector: a user question that matches one of these lands on the record
        s.children.append(Child(q, f"{hdr}\n{q}", index_text(heading, q, extra), "question"))
    sections.append(s)


def document_title(blocks: list[Block], filename: str) -> str:
    for b in blocks[:3]:
        if b.kind == "title" and b.text.strip():
            return b.text.strip()[:200]
    for b in blocks[:5]:
        if b.kind == "heading" and b.level == 1:
            return b.text.strip()[:200]
    stem = filename.rsplit(".", 1)[0]
    return stem.replace("_", " ").replace("-", " ").strip()[:200]
