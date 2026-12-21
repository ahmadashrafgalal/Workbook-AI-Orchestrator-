"""Verify eval/retrieval/gold.jsonl against the corpus.

Text extraction rules (whitespace is normalised to single spaces before matching):
  .md / .html / .json / .csv  read as UTF-8
      html -> tags stripped (script/style removed), entities unescaped
      json -> concatenated *string values* of the document (keys and numbers ignored)
      csv  -> every evidence string must lie within ONE cell value
  .docx  python-docx paragraphs + table cell texts (evidence must lie within one paragraph/cell)
  .pdf   pypdf page.extract_text(); evidence must lie within ONE extracted line

Checks:
  * schema (ids unique, known category, lang, answer_keywords 1-3 for answerable items, history for follow_up)
  * every evidence string (evidence_any + evidence_all) is 12-60 chars and is found in its source file(s)
  * answer_keywords occur in expected_answer
  * unanswerable items have no evidence
  * distractor items: no evidence string occurs in any corpus file outside their source(s)

Usage:
    python tools/verify_gold.py [--gold gold.jsonl] [--corpus corpus]
Exit code 0 when everything passes, 1 otherwise.
"""

from __future__ import annotations

import argparse
import csv
import html
import io
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CATEGORIES = {
    "fact_ar", "fact_en", "dialect_eg", "cross_lingual", "code_lookup", "article_lookup",
    "json_rule_semantic", "penalty_ladder", "distractor", "multi_hop", "table_csv",
    "follow_up", "repealed_amended", "unanswerable",
}
EVIDENCE_MIN, EVIDENCE_MAX = 12, 60
_WS = re.compile(r"\s+")


def norm(text: str) -> str:
    return _WS.sub(" ", text).strip()


# --------------------------------------------------------------------------- extraction
def _json_strings(node: object, out: list[str]) -> None:
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, dict):
        for value in node.values():
            _json_strings(value, out)
    elif isinstance(node, list):
        for value in node:
            _json_strings(value, out)


def extract_units(path: Path) -> list[str]:
    """Return the list of normalised text units an evidence string must fit inside."""
    suffix = path.suffix.lower()
    if suffix == ".md":
        return [norm(path.read_text(encoding="utf-8"))]
    if suffix == ".html":
        raw = path.read_text(encoding="utf-8")
        raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw)
        raw = re.sub(r"(?s)<[^>]+>", " ", raw)
        return [norm(html.unescape(raw))]
    if suffix == ".json":
        strings: list[str] = []
        _json_strings(json.loads(path.read_text(encoding="utf-8")), strings)
        return [norm("\n".join(strings))]
    if suffix == ".csv":
        reader = csv.reader(io.StringIO(path.read_text(encoding="utf-8")))
        return [norm(cell) for row in reader for cell in row if cell.strip()]
    if suffix == ".docx":
        import docx  # python-docx

        document = docx.Document(str(path))
        units = [norm(p.text) for p in document.paragraphs if p.text.strip()]
        for table in document.tables:
            for row in table.rows:
                for cell in row.cells:
                    if cell.text.strip():
                        units.append(norm(cell.text))
        return units
    if suffix == ".pdf":
        from pypdf import PdfReader

        units = []
        for page in PdfReader(str(path)).pages:
            for line in (page.extract_text() or "").splitlines():
                if line.strip():
                    units.append(norm(line))
        return units
    raise ValueError(f"unsupported corpus file type: {path.name}")


def found_in(evidence: str, units: list[str]) -> bool:
    needle = norm(evidence)
    return any(needle in unit for unit in units)


# --------------------------------------------------------------------------- verification
def as_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return list(value)  # type: ignore[arg-type]


def verify(gold_path: Path, corpus_dir: Path) -> int:
    corpus = {p.name: extract_units(p) for p in sorted(corpus_dir.iterdir()) if p.is_file()}
    items = [json.loads(line) for line in gold_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    errors: list[str] = []
    seen_ids: set[str] = set()
    per_cat: Counter[str] = Counter()
    per_lang: Counter[str] = Counter()
    per_source: Counter[str] = Counter()
    evidence_checked = 0
    ambiguous: list[str] = []

    for item in items:
        qid = item.get("id", "<no id>")

        def err(msg: str) -> None:
            errors.append(f"{qid}: {msg}")

        for field in ("id", "category", "lang", "question", "answerable", "expected_answer", "answer_keywords", "evidence_any", "source"):
            if field not in item:
                err(f"missing field '{field}'")
        if qid in seen_ids:
            err("duplicate id")
        seen_ids.add(qid)

        cat = item.get("category")
        if cat not in CATEGORIES:
            err(f"unknown category {cat!r}")
        per_cat[cat] += 1
        if item.get("lang") not in ("ar", "en"):
            err(f"bad lang {item.get('lang')!r}")
        per_lang[item.get("lang")] += 1

        history = item.get("history")
        if history is not None:
            if not isinstance(history, list) or not all(
                isinstance(t, dict) and t.get("role") in ("user", "assistant") and isinstance(t.get("content"), str) and t["content"].strip()
                for t in history
            ):
                err("malformed history")
        if cat == "follow_up" and not history:
            err("follow_up item without history")

        answerable = item.get("answerable")
        keywords = item.get("answer_keywords") or []
        ev_any = as_list(item.get("evidence_any"))
        ev_all = as_list(item.get("evidence_all"))
        sources = as_list(item.get("source"))

        if answerable is False:
            if cat != "unanswerable":
                err("answerable=false outside the 'unanswerable' category")
            if ev_any or ev_all:
                err("unanswerable item must have empty evidence")
            continue
        if answerable is not True:
            err("answerable must be a boolean")
            continue

        if not 1 <= len(keywords) <= 3:
            err(f"answer_keywords must have 1-3 entries (got {len(keywords)})")
        answer = item.get("expected_answer", "")
        for kw in keywords:
            if kw not in answer:
                err(f"answer keyword {kw!r} not contained in expected_answer")
        if not ev_any:
            err("answerable item without evidence_any")
        if cat == "multi_hop" and len(ev_all) < 2:
            err("multi_hop item needs >= 2 evidence_all strings")
        if not sources:
            err("no source")
        for src in sources:
            if src not in corpus:
                err(f"unknown source file {src!r}")
            per_source[src] += 1

        for ev in dict.fromkeys(ev_any + ev_all):
            evidence_checked += 1
            if not EVIDENCE_MIN <= len(norm(ev)) <= EVIDENCE_MAX:
                err(f"evidence length {len(norm(ev))} outside {EVIDENCE_MIN}-{EVIDENCE_MAX}: {ev!r}")
            if not any(found_in(ev, corpus[s]) for s in sources if s in corpus):
                err(f"evidence not found in {sources}: {ev!r}")
            elsewhere = [name for name, units in corpus.items() if name not in sources and found_in(ev, units)]
            if elsewhere:
                if cat == "distractor":
                    err(f"distractor evidence also appears in wrong file(s) {elsewhere}: {ev!r}")
                else:
                    ambiguous.append(f"{qid}: {ev!r} also in {elsewhere}")

    # ------------------------------------------------------------------ report
    print(f"gold file : {gold_path}")
    print(f"corpus    : {corpus_dir} ({len(corpus)} files)")
    print(f"questions : {len(items)} | answerable: {sum(1 for i in items if i.get('answerable') is True)} "
          f"| unanswerable: {sum(1 for i in items if i.get('answerable') is False)}")
    print(f"evidence strings checked: {evidence_checked}")
    print("\nper category:")
    for cat in sorted(CATEGORIES):
        print(f"  {cat:<20} {per_cat.get(cat, 0):>3}")
    print("\nper lang: " + ", ".join(f"{k}={v}" for k, v in sorted(per_lang.items())))
    print("per source file:")
    for src, n in sorted(per_source.items()):
        print(f"  {src:<30} {n:>3}")
    missing_cats = sorted(CATEGORIES - set(per_cat))
    if missing_cats:
        errors.append(f"categories with no questions: {missing_cats}")
    if ambiguous:
        print(f"\nnote: {len(ambiguous)} non-distractor evidence string(s) also occur outside their source:")
        for line in ambiguous:
            print(f"  {line}")
    if errors:
        print(f"\nFAILED: {len(errors)} error(s)")
        for line in errors:
            print(f"  - {line}")
        return 1
    print(f"\nPASSED: all {evidence_checked} evidence strings found in their source files; 0 errors.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--gold", type=Path, default=ROOT / "gold.jsonl")
    parser.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    return verify(args.gold, args.corpus)


if __name__ == "__main__":
    sys.exit(main())
