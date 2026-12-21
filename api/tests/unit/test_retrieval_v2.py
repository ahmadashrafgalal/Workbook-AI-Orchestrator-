import json

import pytest

from workbook.infrastructure.extractors.blocks import extract_blocks
from workbook.infrastructure.llm.embedding_profiles import profile_for
from workbook.infrastructure.sectioning import SEP, build_sections, document_title
from workbook.infrastructure.textnorm import index_text, normalize, query_terms
from workbook.modules.knowledge.retrieval import _REFERENCE, RetrievalOptions, _Candidate, _passes


# ---------------------------------------------------------------- normalisation
def test_arabic_variants_meet_in_one_form() -> None:
    assert normalize("الإجازة السنويّة") == normalize("الاجازه السنويه")
    assert normalize("مستشفى") == normalize("مستشفي")
    assert normalize("٢١ يوماً") == "21 يوما"


def test_codes_and_clitics_get_searchable_twins() -> None:
    text = index_text("Error E-1042 and policy EXP-07", "والموظفين بالشركة")
    assert "e1042" in text and "1042" in text and "exp07" in text
    assert "الموظفين" in text and "الشركه" in text


def test_query_terms_drop_question_words_in_both_languages() -> None:
    assert query_terms("هو إيه عدد أيام الإجازة السنوية؟") == "عدد ايام الاجازه السنويه"
    assert query_terms("What is the error E-1042?") == "error e-1042 e1042 1042"
    assert query_terms("ايه ده؟") == ""


def test_article_references_are_recognised() -> None:
    def refs(q: str) -> list[str]:
        return _REFERENCE.findall(normalize(q))

    assert refs("إيه اللي في المادة 12؟") == ["12"]
    assert refs("ماده رقم (٣٤) بتقول ايه") == ["34"]
    assert refs("what does Article 7 say, and art. 9?") == ["7", "9"]
    assert refs("كام يوم إجازة؟") == []


# ---------------------------------------------------------------- embedding conventions
def test_embedding_profiles_follow_model_conventions() -> None:
    assert profile_for("qwen3-embedding:0.6b").query("x").startswith("Instruct: ")
    assert profile_for("qwen3-embedding:0.6b").document("x") == "x"
    e5 = profile_for("intfloat/multilingual-e5-large")
    assert e5.query("x") == "query: x" and e5.document("x") == "passage: x"
    assert profile_for("nomic-embed-text").document("x") == "search_document: x"
    assert profile_for("text-embedding-3-large").query("x") == "x"


# ---------------------------------------------------------------- structure-aware sections
def _sections(name: str, data: bytes, child: int = 400):
    blocks = extract_blocks(name, data)
    return build_sections(blocks, doc_title=document_title(blocks, name), child_size=child, overlap=50)


def test_markdown_sections_follow_headings_and_carry_context() -> None:
    body = "Employees are entitled to 21 working days of paid annual leave every calendar year. " * 3
    md = f"# HR policy\n\n## Leave\n\n### Annual leave\n\n{body}\n\n### Sick leave\n\n{body}".encode()
    secs = _sections("hr.md", md)
    assert [s.heading for s in secs] == [f"HR policy{SEP}Leave{SEP}Annual leave", f"HR policy{SEP}Leave{SEP}Sick leave"]
    child = secs[0].children[0]
    assert child.embed_text.startswith(f"HR policy{SEP}Leave{SEP}Annual leave\n")  # contextual header
    assert "annual leave" in child.search_text


def test_short_preamble_is_folded_forward_but_short_siblings_stay() -> None:
    body = "Twenty one days of leave per year. " * 6
    md = f"# Policy\n\nVersion 4.2, owner HR.\n\n## Scope\n\nApplies to all staff.\n\n## Leave\n\n{body}".encode()
    secs = _sections("p.md", md)
    assert [s.heading for s in secs] == [f"Policy{SEP}Scope", f"Policy{SEP}Leave"]
    assert "Version 4.2" in secs[0].content and "Applies to all staff." in secs[0].content  # nothing lost
    assert "Applies to all staff." not in secs[1].content  # the sibling is not polluted


def test_long_sections_are_split_into_overlapping_children_under_one_parent() -> None:
    md = ("# Manual\n\n## Install\n\n" + "Run the installer and follow the steps shown on screen. " * 40).encode()
    secs = _sections("m.md", md, child=600)  # parent limit 2400 > text
    assert len(secs) == 1 and len(secs[0].children) > 3
    assert all(len(c.text) <= 600 for c in secs[0].children)


def test_csv_rows_become_self_describing_children() -> None:
    csv = b"category,limit_egp,code\nHotel,1200,EXP-01\nTaxi,600,EXP-02\n"
    secs = _sections("limits.csv", csv)
    rows = [c for s in secs for c in s.children]
    assert [c.kind for c in rows] == ["row", "row"]
    assert rows[1].text == "category: Taxi | limit_egp: 600 | code: EXP-02"
    assert secs[0].content.startswith("category,limit_egp,code".replace(",", " | "))


def test_json_rules_become_one_unit_per_article_with_metadata() -> None:
    rules = {
        "regulation": {"id": "R-1", "title": "لائحة العمل", "issued": "2024-01-01"},
        "chapters": [
            {
                "number": 2,
                "title": "الجزاءات",
                "articles": [
                    {
                        "number": 14,
                        "title": "التأخير المتكرر",
                        "text": "يخصم يوم من الأجر عند التأخير ثلاث مرات في الشهر.",
                        "keywords": ["تأخير", "خصم"],
                        "questions": ["لو اتأخرت كتير هيتخصم مني قد ايه؟"],
                        "penalties": [{"occurrence": 1, "penalty": "إنذار كتابي"}],
                        "references": [15],
                        "status": "amended",
                        "amended_by": 30,
                    }
                ],
            }
        ],
    }
    blocks = extract_blocks("rules.json", json.dumps(rules, ensure_ascii=False).encode())
    assert document_title(blocks, "rules.json") == "لائحة العمل"
    secs = [s for s in _sections("rules.json", json.dumps(rules, ensure_ascii=False).encode()) if s.meta.get("number")]
    assert len(secs) == 1
    art = secs[0]
    assert art.heading == f"الفصل 2 — الجزاءات{SEP}المادة 14 — التأخير المتكرر"
    assert art.meta["number"] == "14" and art.meta["status"] == "amended" and art.meta["amended_by"] == "30"
    assert art.meta["references"] == ["15"]
    assert "penalties:" in art.content and "إنذار كتابي" in art.content
    assert "amended_by: المادة 30" in art.content
    kinds = [c.kind for c in art.children]
    assert kinds == ["chunk", "question"]
    assert "خصم" in art.children[0].search_text  # keywords are searchable
    assert art.children[1].text == "لو اتأخرت كتير هيتخصم مني قد ايه؟"


def test_html_faq_questions_become_headings() -> None:
    html = (
        b"<h1>FAQ</h1><h2>Benefits</h2><dl><dt>When does medical insurance start?</dt>"
        b"<dd>Medical insurance starts on the first day of employment and the card arrives within ten days.</dd>"
        b"<dt>Can parents be added?</dt><dd>Yes, parents can be added at the employee's cost of 9,600 EGP per year "
        b"during the annual enrolment window in January.</dd></dl><script>alert(1)</script>"
    )
    secs = _sections("faq.html", html)
    assert [s.heading.rsplit(SEP, 1)[-1] for s in secs] == [
        "When does medical insurance start?",
        "Can parents be added?",
    ]
    assert all("alert" not in s.content for s in secs)


# ---------------------------------------------------------------- filtering rules
@pytest.mark.parametrize(
    ("candidate", "opts", "kept"),
    [
        (_Candidate(chunk_id=None, sources={"semantic": 1}, similarity=0.55), RetrievalOptions(), True),  # type: ignore[arg-type]
        (_Candidate(chunk_id=None, sources={"semantic": 1}, similarity=0.12), RetrievalOptions(), False),  # type: ignore[arg-type]
        # a strong keyword hit survives low similarity (exact codes, names)
        (_Candidate(chunk_id=None, sources={"keyword": 1}, similarity=0.12), RetrievalOptions(), True),  # type: ignore[arg-type]
        (_Candidate(chunk_id=None, sources={"keyword": 9}, similarity=0.12), RetrievalOptions(), False),  # type: ignore[arg-type]
        # an explicit article reference always survives
        (_Candidate(chunk_id=None, sources={"reference": 1}, similarity=0.0), RetrievalOptions(), True),  # type: ignore[arg-type]
        # an explicit threshold is strict
        (
            _Candidate(chunk_id=None, sources={"keyword": 1}, similarity=0.4),  # type: ignore[arg-type]
            RetrievalOptions(score_threshold=0.5),
            False,
        ),
        # with a reranker, its score decides
        (_Candidate(chunk_id=None, sources={"semantic": 1}, similarity=0.9, rerank=0.001), RetrievalOptions(), False),  # type: ignore[arg-type]
    ],
)
def test_weak_matches_are_filtered(candidate: _Candidate, opts: RetrievalOptions, kept: bool) -> None:
    assert _passes(candidate, opts) is kept


def test_similarity_leads_and_keywords_break_ties() -> None:
    opts = RetrievalOptions()
    cross_lingual = _Candidate(chunk_id=None, sources={"semantic": 1}, similarity=0.66)  # type: ignore[arg-type]
    same_language = _Candidate(chunk_id=None, sources={"semantic": 4, "keyword": 1}, similarity=0.52, keyword=1.0)  # type: ignore[arg-type]
    assert cross_lingual.fused(opts) > same_language.fused(opts)  # a clearly better meaning match wins
    exact_code = _Candidate(chunk_id=None, sources={"semantic": 2, "keyword": 1}, similarity=0.47, keyword=1.0)  # type: ignore[arg-type]
    near_miss = _Candidate(chunk_id=None, sources={"semantic": 1}, similarity=0.50)  # type: ignore[arg-type]
    assert exact_code.fused(opts) > near_miss.fused(opts)  # a close call goes to the exact keyword match
    article = _Candidate(chunk_id=None, sources={"reference": 1}, similarity=0.2)  # type: ignore[arg-type]
    assert article.fused(opts) > cross_lingual.fused(opts)
    assert exact_code.fused(RetrievalOptions(mode="keyword")) == 1.0


def test_pdf_headings_come_from_font_size_not_capitalisation() -> None:
    from workbook.infrastructure.extractors.blocks import _heading_levels

    lines = [("Body text line " * 5, 10.0)] * 20 + [("2. System Requirements", 14.0), ("2.1 Disk", 12.0)]
    lines += [("Memory (RAM) 8 GB 16 GB", 10.0)]
    levels = _heading_levels(lines)
    assert levels == {14.0: 1, 12.0: 2}  # the Title-Case table row stays body text
