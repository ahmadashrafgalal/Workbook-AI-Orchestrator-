import io
from datetime import date

import httpx
import pytest
from PIL import Image

from tests.documents_fake import H, W, draw, polygon
from workbook.core.errors import ValidationFailed
from workbook.infrastructure import ocr, pages
from workbook.modules.documents import classifier, template
from workbook.modules.documents.analysis import _Layout, merge_spans, parse_pages
from workbook.modules.documents.models import DocFile
from workbook.modules.documents.values import national_id_problem, parse_date, parse_number, typed_value

LIMITS = {"max_pages": 3, "max_pixels": 2_000_000}


def _image(fmt: str, size=(40, 20), **save) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, "white").save(out, fmt, **save)
    return out.getvalue()


# ---------- files ----------


def test_file_type_comes_from_the_content() -> None:
    assert pages.inspect(_image("JPEG"), **LIMITS).content_type == "image/jpeg"
    pdf = pages.inspect(_image("PDF", (144, 72), resolution=72), **LIMITS)
    assert pdf.content_type == "application/pdf"
    assert pdf.pages == [{"width": 2.0, "height": 1.0, "unit": "inch"}]


@pytest.mark.parametrize("data", [b"", b"MZ\x90\x00", b"%PDF-1.7 broken", _image("PNG")[:60], _image("GIF")])
def test_unreadable_files_are_refused(data: bytes) -> None:
    with pytest.raises(pages.PageError):
        pages.inspect(data, **LIMITS)


def test_page_and_pixel_limits() -> None:
    frames = [Image.new("L", (10, 10)) for _ in range(4)]
    out = io.BytesIO()
    frames[0].save(out, "TIFF", save_all=True, append_images=frames[1:])
    with pytest.raises(pages.PageError, match="more than 3 pages"):
        pages.inspect(out.getvalue(), **LIMITS)
    with pytest.raises(pages.PageError, match="megapixels"):
        pages.inspect(_image("PNG", (2000, 1500)), **LIMITS)


def test_rotated_photo_is_turned_upright() -> None:
    exif = Image.Exif()
    exif[0x0112] = 6
    data = _image("JPEG", exif=exif)
    assert pages.inspect(data, **LIMITS).pages[0] == {"width": 20, "height": 40, "unit": "pixel"}
    page = pages.render(data, "image/jpeg", 1, max_pixels=2_000_000)
    assert Image.open(io.BytesIO(page.data)).size == (20, 40)


def test_pdf_and_tiff_pages_become_png() -> None:
    for fmt, content_type in (("PDF", "application/pdf"), ("TIFF", "image/tiff")):
        page = pages.render(_image(fmt), content_type, 1, max_pixels=2_000_000)
        assert page.content_type == "image/png" and page.data.startswith(b"\x89PNG")


# ---------- values ----------


def test_values_keep_the_original_and_add_a_typed_one() -> None:
    assert parse_number("١٬٢٣٤٫٥") == 1234.5
    assert parse_number("12 شارع") is None
    assert parse_date("٠٥/٠٣/١٩٩٠") == date(1990, 3, 5)
    assert parse_date("5 مارس 1990") == date(1990, 3, 5)
    assert parse_date("1990-03-05") == date(1990, 3, 5)
    assert parse_date("31/02/1990") is None
    assert parse_date("05/03/90") is None  # the century is not guessed
    assert typed_value("integer", "2.5")[0] == {"type": "integer"}


def test_national_id_structure() -> None:
    assert national_id_problem("٢ ٩٠٠٣٠٥ ٠١ ٠١٢٣ ٤") is None
    assert national_id_problem("2900305010123") is not None
    assert national_id_problem("59003050101234") is not None
    assert national_id_problem("29013050101234") is not None
    value, problem = typed_value("nationalId", "٢٩٠١٣٠٥٠١٠١٢٣٤")
    assert value["valueString"] == "29013050101234" and problem  # reported, never corrected


# ---------- classifier ----------

TEXTS = {
    "birth": "جمهورية مصر العربية شهادة ميلاد اسم المولود تاريخ الميلاد محل الميلاد السجل المدني",
    "id": "بطاقة تحقيق الشخصية جمهورية مصر العربية الرقم القومي العنوان محافظة وزارة الداخلية",
    "school": "شهادة اتمام الدراسة الثانوية العامة وزارة التربية والتعليم مجموع الدرجات رقم الجلوس",
}


def test_classifier_learns_measures_and_recognises_strangers() -> None:
    samples = [(f"{text} {n}{n}{n} شخص{n}", t) for t, text in TEXTS.items() for n in range(5)]
    artifact, metrics = classifier.train(samples)
    assert metrics["samples"] == 15 and metrics["accuracy"] == 1.0

    # A few wrongly read letters do not matter.
    seen = classifier.predict(
        artifact, "بطاقه تحقيق الشخصيه جمهوريه مصر العربيه الرقم القومى العنوان وزاره الداخليه 777"
    )
    assert seen and seen.type == "id" and seen.known and seen.confidence > 0.6
    assert sum(seen.scores.values()) == pytest.approx(1)

    stranger = classifier.predict(artifact, "Rental agreement between the landlord and the tenant شهادة")
    assert stranger is None or not stranger.known
    assert classifier.predict(artifact, "") is None


def test_folds_spread_every_type() -> None:
    fold = classifier.folds(["a"] * 30 + ["b"] * 30)
    assert set(fold[:30]) == set(range(10)) == set(fold[30:])


# ---------- template extraction ----------

FIELDS = [
    {"name": "name", "kind": "field", "value_type": "string", "columns": []},
    {"name": "born", "kind": "field", "value_type": "date", "columns": []},
    {"name": "married", "kind": "selectionMark", "value_type": "string", "columns": []},
    {
        "name": "items",
        "kind": "table",
        "value_type": "string",
        "columns": [{"name": "item", "value_type": "string"}, {"name": "count", "value_type": "integer"}],
    },
]


def _form(seed: int, name: str, born: str, married: bool, rows: list[tuple[str, str]], **scan) -> bytes:
    cells = [c for i, (item, n) in enumerate(rows) for c in ((item, 300, 300 + 40 * i), (n, 600, 300 + 40 * i))]
    values = [(w, 400 + 95 * i, 150) for i, w in enumerate(name.split())] + [(born, 400, 210), *cells]
    return draw("national_id", values, seed=seed, ink=[(800, 210)] if married else [], **scan)


def _sample(data: bytes, labels: list[dict]) -> template.Sample:
    import hashlib

    from tests.documents_fake import PAGES

    return template.Sample(
        {1: PAGES[hashlib.sha256(data).hexdigest()]}, labels, lambda _, box: pages.ink_ratio(data, box)
    )


def _label(field: str, value: str, x: float, y: float, w: float = 100, row=None, column=None) -> dict:
    regions = [{"page": 1, "polygon": polygon(x, y, w)}]
    return {"field": field, "row": row, "column": column, "value": value, "regions": regions}


def _labelled(seed: int) -> template.Sample:
    names = ["محمد علي", "سارة حسن", "محمد سمير", "منى فؤاد", "محمد رضا", "هدى كامل"]
    name, born, married = names[seed], f"0{seed + 1}/03/1990", seed % 2 == 0
    rows = [("قلم", "3"), ("كتاب", "12")]
    labels = [
        _label("name", name, 447, 150, 200),
        _label("born", born, 400, 210),
        _label("married", "selected" if married else "unselected", 800, 210, 40),
        *(
            _label("items", v, x, 300 + 40 * i, row=i, column=c)
            for i, row in enumerate(rows)
            for v, x, c in ((row[0], 300, "item"), (row[1], 600, "count"))
        ),
    ]
    return _sample(_form(seed, name, born, married, rows), labels)


def test_template_reads_a_shifted_and_rotated_scan() -> None:
    artifact, warnings = template.train(FIELDS, [_labelled(i) for i in range(6)])
    assert warnings == []
    # A name shared by half of the samples is a value, not part of the printed form.
    assert "محمد" not in artifact["pages"]["1"]["anchors"]

    scan = _sample(
        _form(50, "محمد فتحي", "٠٩/١١/١٩٨٥", True, [("ورق", "٧"), ("حبر", "كثير")], shift=(18, -12), degrees=3), []
    )
    found = template.extract(artifact, scan.pages, scan.ink)
    assert found.fields["name"]["valueString"] == found.fields["name"]["content"] == "محمد فتحي"
    assert found.fields["name"]["confidence"] == 0.97
    assert found.fields["born"]["content"] == "٠٩/١١/١٩٨٥" and found.fields["born"]["valueDate"] == "1985-11-09"
    assert found.fields["married"]["valueSelectionMark"] == "selected"
    assert found.fields["married"]["confidence"] is None
    rows = [r["valueObject"] for r in found.fields["items"]["valueArray"]]
    assert [r["item"]["valueString"] for r in rows] == ["ورق", "حبر"]
    assert rows[0]["count"]["valueInteger"] == 7
    assert "valueInteger" not in rows[1]["count"] and rows[1]["count"]["content"] == "كثير"
    assert [w["code"] for w in found.warnings] == ["invalid_value"]


def test_template_measures_itself_on_unseen_samples() -> None:
    samples = [_labelled(i) for i in range(6)]
    artifact, _ = template.train(FIELDS, samples[:5])
    score = template.evaluate(artifact, samples[5:])
    assert score == {"name": [1, 1], "born": [1, 1], "married": [1, 1], "items": [4, 4]}


def test_template_does_not_guess() -> None:
    samples = [_labelled(i) for i in range(6)]
    artifact, _ = template.train(FIELDS, samples)
    other = _sample(draw("invoice", [("محمد", 400, 150)], seed=60), [])
    found = template.extract(artifact, other.pages, other.ink)
    assert found.fields["name"] == {"type": "string"} and found.warnings == [{"code": "form_not_recognised", "page": 1}]

    unknown = _sample(_form(61, "محمد", "01/01/2000", False, [], confidence=None), [])
    assert template.extract(artifact, unknown.pages, unknown.ink).fields["name"]["confidence"] is None

    only_ticked = [s for i, s in enumerate(samples) if i % 2 == 0]
    artifact, warnings = template.train(FIELDS, only_ticked)
    assert {"code": "mark_needs_both_states", "field": "married"} in warnings
    assert template.extract(artifact, samples[0].pages, samples[0].ink).fields["married"] == {"type": "selectionMark"}


# ---------- results ----------


def test_page_ranges() -> None:
    assert parse_pages(None, 2) == [1, 2]
    assert parse_pages("1-3, 5,2", 6) == [1, 2, 3, 5]
    for bad in ("0", "3-1", "7", "a", "1,,2", "1-9999999"):
        with pytest.raises(ValidationFailed):
            parse_pages(bad, 6)


def test_result_spans_and_units() -> None:
    word = {"confidence": 0.9, "polygon": [0, 0, 100, 0, 100, 50, 0, 50]}
    below = {"confidence": None, "polygon": [0, 100, 100, 100, 100, 150, 0, 150]}
    read = {
        "width": 200,
        "height": 400,
        "angle": 0,
        "words": [{**word, "content": "الاسم"}, {**word, "content": "علي"}, {**below, "content": "x"}],
        "lines": [
            {"content": "الاسم علي", "polygon": word["polygon"]},
            {"content": "x", "polygon": below["polygon"]},
        ],
    }
    layout = _Layout(DocFile(pages=[{"width": 1, "height": 2, "unit": "inch"}]), {1: read})
    assert layout.content == "الاسم علي\nx"
    page = layout.pages[0]
    assert page["words"][1]["span"] == {"offset": 6, "length": 3}
    assert page["words"][0]["polygon"] == [0, 0, 0.5, 0, 0.5, 0.25, 0, 0.25]
    assert page["lines"][0]["spans"] == [{"offset": 0, "length": 9}]
    assert page["words"][2]["confidence"] is None
    assert merge_spans([{"offset": 0, "length": 2}, {"offset": 9, "length": 1}]) == [
        {"offset": 0, "length": 2},
        {"offset": 9, "length": 1},
    ]


# ---------- reading engine over HTTP ----------


async def _read(handler) -> ocr.PageRead:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    original, ocr.get_http_client = ocr.get_http_client, lambda: client
    try:
        return await ocr.HttpOcrEngine("http://ocr.local/v1/", "k").read_page("m", b"img", "image/png")
    finally:
        ocr.get_http_client = original
        await client.aclose()


async def test_http_engine_contract() -> None:
    def ok(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "http://ocr.local/v1/read" and request.headers["authorization"] == "Bearer k"
        assert b'name="model"' in request.read() and b'name="image"' in request.content
        return httpx.Response(200, json={"width": W, "height": H, "words": [{"content": "نص", "polygon": [0] * 8}]})

    page = await _read(ok)
    assert page.words[0].content == "نص" and page.words[0].confidence is None

    with pytest.raises(ocr.OcrError, match="HTTP 503"):
        await _read(lambda _: httpx.Response(503, text="secret page text"))
    bad = {"width": 1, "height": 1, "words": [{"content": "سري", "polygon": [0] * 8, "confidence": 7}]}
    with pytest.raises(ocr.OcrError) as error:
        await _read(lambda _: httpx.Response(200, json=bad))
    assert "سري" not in str(error.value)
