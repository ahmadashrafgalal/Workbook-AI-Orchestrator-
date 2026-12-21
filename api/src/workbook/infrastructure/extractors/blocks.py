"""Structure-aware extraction: files become a stream of typed blocks instead of one flat string.

Keeping headings, table rows and JSON records lets the indexer build retrieval units that follow the
document's own structure (sections, rows, articles) rather than arbitrary character windows.
"""

from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser

from workbook.infrastructure.extractors import ExtractionError, _decode, extension_of


@dataclass
class Block:
    kind: str  # title | heading | text | row | record
    text: str = ""
    level: int = 0  # heading level (1 = top)
    meta: dict = field(default_factory=dict)
    # records (structured JSON) only
    path: tuple[str, ...] = ()
    title: str = ""
    questions: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)
    # rows (CSV / tables) only
    table: str = ""


# ---------------------------------------------------------------- Markdown / plain text
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _markdown(text: str) -> list[Block]:
    blocks: list[Block] = []
    para: list[str] = []
    in_code = False

    def flush() -> None:
        if para and "".join(para).strip():
            blocks.append(Block("text", "\n".join(para).strip()))
        para.clear()

    for line in text.replace("\r\n", "\n").split("\n"):
        if line.strip().startswith("```"):
            in_code = not in_code
            para.append(line)
            continue
        m = None if in_code else _MD_HEADING.match(line)
        if m:
            flush()
            blocks.append(Block("heading", m.group(2).strip(), level=len(m.group(1))))
        elif not line.strip() and not in_code:
            flush()
        else:
            para.append(line)
    flush()
    return blocks


# ---------------------------------------------------------------- PDF
_PDF_NUMBERED = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+\S|^(?:chapter|section|appendix|part)\s+\S", re.I)


def _pdf_line_sizes(page) -> dict[str, float]:
    """Font size per text line, from the PDF drawing operators (largest size seen on the line)."""
    sizes: dict[str, float] = {}
    current: list[str] = []
    current_size = 0.0

    def visit(text: str, cm, tm, font_dict, font_size) -> None:
        nonlocal current_size
        scale = abs(tm[3]) if tm and tm[3] else 1.0
        scale *= abs(cm[3]) if cm and cm[3] else 1.0
        size = float(font_size or 0) * scale
        parts = text.split("\n")
        for i, part in enumerate(parts):
            if part:
                current.append(part)
                current_size = max(current_size, size)
            if i < len(parts) - 1:
                line = "".join(current).strip()
                if line:
                    sizes[line] = max(sizes.get(line, 0.0), current_size)
                current.clear()
                current_size = 0.0

    page.extract_text(visitor_text=visit)
    line = "".join(current).strip()
    if line:
        sizes[line] = max(sizes.get(line, 0.0), current_size)
    return sizes


def _heading_levels(lines: list[tuple[str, float]]) -> dict[float, int]:
    """Map font sizes clearly larger than the body text to heading levels (largest = 1)."""
    weight: dict[float, int] = {}
    for text, size in lines:
        if size:
            weight[round(size, 1)] = weight.get(round(size, 1), 0) + len(text)
    if not weight:
        return {}
    body = max(weight, key=lambda k: weight[k])
    bigger = sorted((s for s in weight if s >= body * 1.12), reverse=True)
    return {s: min(i + 1, 4) for i, s in enumerate(bigger)}


def _pdf(data: bytes) -> list[Block]:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise ExtractionError("Password-protected PDFs are not supported")
        pages = [page.extract_text() or "" for page in reader.pages]
        meta_title = str((reader.metadata or {}).get("/Title") or "").strip()
        try:
            sizes = [_pdf_line_sizes(page) for page in reader.pages]
        except Exception:
            sizes = [{} for _ in reader.pages]
    except PdfReadError as exc:
        raise ExtractionError(f"Could not read PDF: {exc}") from exc
    if not any(p.strip() for p in pages):
        raise ExtractionError("No text found in this PDF (scanned images need OCR, which is not enabled)")

    all_lines = [
        (ln.strip(), sz.get(ln.strip(), 0.0)) for page, sz in zip(pages, sizes, strict=True) for ln in page.split("\n")
    ]
    levels = _heading_levels([(t, s) for t, s in all_lines if t])

    def heading_level(line: str, size: float) -> int:
        s = line.strip()
        if not 2 <= len(s) <= 120 or s.endswith((".", ",", ";", ":", "،")):
            return 0
        if levels:  # the document uses larger fonts for headings: trust them
            return levels.get(round(size, 1), 0)
        m = _PDF_NUMBERED.match(s)  # no size signal: only numbered headings ("2.1 Install")
        if m and len(s.split()) <= 12:
            return min(m.group(1).count(".") + 1, 4) if m.group(1) else 1
        return 0

    blocks: list[Block] = [Block("title", meta_title)] if meta_title else []
    for page_no, (page, sz) in enumerate(zip(pages, sizes, strict=True), start=1):
        para: list[str] = []

        def flush(page_no: int = page_no, para: list[str] = para) -> None:
            if para and "".join(para).strip():
                blocks.append(Block("text", "\n".join(para).strip(), meta={"page": page_no}))
            para.clear()

        for line in page.split("\n"):
            if not line.strip():
                flush()
                continue
            level = heading_level(line, sz.get(line.strip(), 0.0))
            if level:
                flush()
                blocks.append(Block("heading", line.strip(), level=level, meta={"page": page_no}))
            else:
                para.append(line.rstrip())
        flush()
    return blocks


# ---------------------------------------------------------------- Word
def _docx(data: bytes) -> list[Block]:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    try:
        document = docx.Document(io.BytesIO(data))
    except (zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise ExtractionError("Could not read Word document") from exc

    title = (document.core_properties.title or "").strip()
    blocks: list[Block] = [Block("title", title)] if title else []
    tables = 0
    for child in document.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, document)
            text = p.text.strip()
            if not text:
                continue
            style = (p.style.name if p.style is not None else "") or ""
            m = re.match(r"(?i)heading\s*(\d)", style)
            if m or style.lower() == "title":
                blocks.append(Block("heading", text, level=int(m.group(1)) if m else 1))
            else:
                blocks.append(Block("text", text))
        elif tag == "tbl":
            tables += 1
            rows = [[c.text.strip() for c in r.cells] for r in Table(child, document).rows]
            blocks.extend(_rows(rows, f"table {tables}"))
    return _merge_text(blocks)


# ---------------------------------------------------------------- tables (CSV, Word tables)
def _rows(rows: list[list[str]], table: str) -> list[Block]:
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    header, body = rows[0], rows[1:]
    if not body:
        return [Block("text", " | ".join(header))]
    out = []
    for i, row in enumerate(body, start=1):
        pairs = enumerate(zip(header, row, strict=False))
        cells = [f"{h.strip() or f'col{j + 1}'}: {v.strip()}" for j, (h, v) in pairs if v.strip()]
        out.append(Block("row", " | ".join(cells), table=table, meta={"row": i, "header": " | ".join(header)}))
    return out


def _csv(data: bytes) -> list[Block]:
    return _rows(list(csv.reader(io.StringIO(_decode(data)))), "table")


# ---------------------------------------------------------------- HTML
class _HtmlBlocks(HTMLParser):
    _BLOCK = {"p", "li", "dd", "td", "th", "blockquote", "pre", "div", "section", "article", "tr", "br"}
    _QUESTION = {"dt", "summary"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[Block] = []
        self.buf: list[str] = []
        self.skip = 0
        self.heading: int | None = None

    def _flush(self) -> None:
        text = re.sub(r"[ \t]+", " ", "".join(self.buf)).strip()
        self.buf.clear()
        if not text:
            return
        if self.heading:
            self.blocks.append(Block("heading", text, level=self.heading))
        else:
            self.blocks.append(Block("text", text))

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in {"script", "style", "noscript", "template"}:
            self.skip += 1
        elif re.fullmatch(r"h[1-6]", tag):
            self._flush()
            self.heading = int(tag[1])
        elif tag in self._QUESTION:
            self._flush()
            self.heading = 5
        elif tag in self._BLOCK:
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "template"}:
            self.skip = max(0, self.skip - 1)
        elif re.fullmatch(r"h[1-6]", tag) or tag in self._QUESTION:
            self._flush()
            self.heading = None
        elif tag in self._BLOCK:
            self._flush()

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.buf.append(data)


def _html(data: bytes) -> list[Block]:
    parser = _HtmlBlocks()
    parser.feed(_decode(data))
    parser.close()
    parser._flush()
    return _merge_text(parser.blocks)


# ---------------------------------------------------------------- JSON (structured rules / records)
_TITLE_KEYS = ("title", "name", "heading", "label", "subject", "question")
_ID_KEYS = ("number", "no", "num", "article", "article_number", "article_no", "code", "id", "ref", "index")
_TEXT_KEYS = ("text", "body", "content", "description", "answer", "details", "rule", "value", "summary")
_LIST_KEYS = {
    "questions": "questions",
    "sample_questions": "questions",
    "faq": "questions",
    "keywords": "keywords",
    "tags": "keywords",
    "synonyms": "keywords",
    "aliases": "keywords",
}
_UNIT = {  # container key -> (English label, Arabic label)
    "articles": ("Article", "المادة"),
    "rules": ("Rule", "القاعدة"),
    "clauses": ("Clause", "البند"),
    "sections": ("Section", "القسم"),
    "chapters": ("Chapter", "الفصل"),
    "parts": ("Part", "الباب"),
    "items": ("Item", "البند"),
    "policies": ("Policy", "السياسة"),
    "faqs": ("Question", "سؤال"),
}
_ARABIC = re.compile(r"[؀-ۿ]")


def _first(d: dict, keys: tuple[str, ...]) -> tuple[str | None, object]:
    lower = {k.lower(): k for k in d}
    for k in keys:
        if k in lower and isinstance(d[lower[k]], str | int | float) and str(d[lower[k]]).strip():
            return lower[k], d[lower[k]]
    return None, None


def _render_value(value: object) -> str:
    if isinstance(value, dict):
        return " | ".join(f"{k}: {_render_value(v)}" for k, v in value.items() if v not in (None, "", []))
    if isinstance(value, list):
        if all(isinstance(v, str | int | float) for v in value):
            return ", ".join(str(v) for v in value)
        return "\n".join(f"- {_render_value(v)}" for v in value)
    return str(value)


def _json_walk(node: object, path: tuple[str, ...], unit: str, out: list[Block], lang: str) -> None:
    if isinstance(node, list):
        for item in node:
            _json_walk(item, path, unit, out, lang)
        return
    if not isinstance(node, dict):
        return
    title_key, title = _first(node, _TITLE_KEYS)
    id_key, ident = _first(node, _ID_KEYS)
    text_key, text = _first(node, _TEXT_KEYS)
    label_en, label_ar = _UNIT.get(unit, ("", ""))
    label = label_ar if lang == "ar" else label_en
    prefix = f"{label} {ident}".strip() if ident is not None else ""
    name = f"{prefix} — {title}" if prefix and title else (prefix or str(title or ""))

    if text_key is None:  # a container (regulation, chapter, …): descend with its name on the path
        sub_path = path + ((name,) if name else ())
        scalars = {k: v for k, v in node.items() if isinstance(v, str | int | float) and k not in (title_key, id_key)}
        if scalars and not any(isinstance(v, list | dict) for v in node.values()):
            out.append(Block("record", _render_value(scalars), path=path, title=name, meta={}))
            return
        for key, value in node.items():
            if isinstance(value, list | dict) and key.lower() not in _LIST_KEYS:
                _json_walk(value, sub_path, key.lower(), out, lang)
        return

    meta: dict = {"type": (label_en or unit or "record").lower()}
    if ident is not None:
        meta["number"] = str(ident)
    lines = [str(text).strip()]
    questions: list[str] = []
    keywords: list[str] = []
    for key, value in node.items():
        k = key.lower()
        if key in (title_key, id_key, text_key) or value in (None, "", [], {}):
            continue
        if _LIST_KEYS.get(k) == "questions":
            questions += [str(v) for v in (value if isinstance(value, list) else [value])]
        elif _LIST_KEYS.get(k) == "keywords":
            keywords += [str(v) for v in (value if isinstance(value, list) else [value])]
        elif k == "status":
            meta["status"] = str(value).lower()
            lines.append(f"status: {value}")
        elif k in {"amended_by", "replaced_by", "superseded_by", "repealed_by"}:
            meta["amended_by"] = str(value)
            lines.append(f"{k}: {label} {value}".strip() if label else f"{k}: {value}")
        elif k in {"references", "refs", "see_also", "related"}:
            refs = value if isinstance(value, list) else [value]
            meta["references"] = [str(r) for r in refs]
            lines.append(f"{k}: " + ", ".join(f"{label} {r}".strip() for r in refs))
        else:
            if k in {"effective_date", "date", "issued", "version"}:
                meta[k] = str(value)
            lines.append(f"{key}: {_render_value(value)}")
    out.append(
        Block("record", "\n".join(lines), path=path, title=name, meta=meta, questions=questions, keywords=keywords)
    )


def _json(data: bytes) -> list[Block]:
    raw = _decode(data)
    try:
        doc = json.loads(raw)
    except ValueError:
        return [Block("text", raw)]
    lang = "ar" if len(_ARABIC.findall(raw)) > len(re.findall(r"[A-Za-z]", raw)) / 3 else "en"
    out: list[Block] = []
    if isinstance(doc, dict):  # the title may sit on the root or in a header object ({"regulation": {...}})
        heads = [doc] + [v for v in doc.values() if isinstance(v, dict)][:1]
        root_title = next((t for t in (_first(h, _TITLE_KEYS)[1] for h in heads) if t), None)
        if root_title:
            out.append(Block("title", str(root_title)))
    _json_walk(doc, (), "", out, lang)
    return out or [Block("text", json.dumps(doc, ensure_ascii=False, indent=2))]


# ---------------------------------------------------------------- shared
def _merge_text(blocks: list[Block]) -> list[Block]:
    """Join consecutive text blocks into paragraphs-of-a-section to avoid thousands of tiny blocks."""
    out: list[Block] = []
    for b in blocks:
        if b.kind == "text" and out and out[-1].kind == "text" and len(out[-1].text) < 1500:
            out[-1].text += "\n" + b.text
        else:
            out.append(b)
    return out


def _text(data: bytes) -> list[Block]:
    return _markdown(_decode(data))


EXTRACTORS = {
    ".pdf": _pdf,
    ".docx": _docx,
    ".md": _text,
    ".txt": _text,
    ".csv": _csv,
    ".json": _json,
    ".html": _html,
    ".htm": _html,
}


def extract_blocks(filename: str, data: bytes) -> list[Block]:
    fn = EXTRACTORS.get(extension_of(filename))
    if fn is None:
        raise ExtractionError(f"Unsupported file type: {filename}")
    return fn(data)
