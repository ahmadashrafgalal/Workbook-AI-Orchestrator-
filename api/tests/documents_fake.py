"""A pretend scanner for tests: draws forms as images and "reads" them back without any model.

`FakeOcr` knows only the images drawn here (by content hash), so tests exercise the real pipeline
with known text, positions and confidences. It is never available in the running application.
"""

import hashlib
import io
import math

from PIL import Image, ImageDraw

W, H = 1000, 640
PAGES: dict[str, dict] = {}

FORMS = {
    "birth_certificate": ["جمهورية", "مصر", "العربية", "شهادة", "ميلاد", "الاسم", "الجنسية", "المحافظة"],
    "national_id": ["بطاقة", "تحقيق", "الشخصية", "وزارة", "الداخلية", "العنوان", "المهنة", "الرقم"],
    "invoice": ["Invoice", "Customer", "Address", "Quantity", "Total", "Amount", "Signature", "Delivered"],
}


def _box(cx: float, cy: float, w: float, h: float, move) -> list[float]:
    corners = [(cx - w / 2, cy - h / 2), (cx + w / 2, cy - h / 2), (cx + w / 2, cy + h / 2), (cx - w / 2, cy + h / 2)]
    return [v for x, y in corners for v in move(x, y)]


def draw(
    form: str,
    values: list[tuple[str, float, float]],
    *,
    seed: int = 0,
    shift: tuple[float, float] = (0, 0),
    degrees: float = 0,
    ink: list[tuple[float, float]] = (),  # filled squares (ticks, signatures)
    confidence: float | None = 0.97,
) -> bytes:
    """A PNG of a printed form with values at the given positions (pixels on the unmoved form)."""
    angle = math.radians(degrees)

    def move(x: float, y: float) -> tuple[float, float]:
        dx, dy = x - W / 2, y - H / 2
        return (
            W / 2 + dx * math.cos(angle) - dy * math.sin(angle) + shift[0],
            H / 2 + dx * math.sin(angle) + dy * math.cos(angle) + shift[1],
        )

    printed = [(text, 120 + 250 * (i % 4), 60 + 480 * (i // 4)) for i, text in enumerate(FORMS.get(form, []))]
    words = [
        {"content": text, "polygon": _box(x, y, 90, 24, move), "confidence": confidence}
        for text, x, y in [*printed, *values]
    ]
    image = Image.new("RGB", (W, H), "white")
    canvas = ImageDraw.Draw(image)
    canvas.point((seed % W, seed // W), "gray")  # makes every file different
    for word in words:
        canvas.polygon(list(map(tuple, zip(word["polygon"][::2], word["polygon"][1::2], strict=True))), outline="black")
    for x, y in ink:
        canvas.polygon([move(x + a, y + b) for a, b in ((-12, -12), (12, -12), (12, 12), (-12, 12))], fill="black")
    out = io.BytesIO()
    image.save(out, "PNG")
    data = out.getvalue()
    PAGES[hashlib.sha256(data).hexdigest()] = {"width": W, "height": H, "angle": 0, "words": words, "lines": []}
    return data


def polygon(x: float, y: float, w: float = 100, h: float = 30) -> list[float]:
    """A label box in 0..1 of the page around a point of the form."""
    left, top, right, bottom = (x - w / 2) / W, (y - h / 2) / H, (x + w / 2) / W, (y + h / 2) / H
    return [left, top, right, top, right, bottom, left, bottom]


class FakeOcr:
    calls = 0

    def __init__(self, *_: object) -> None:
        pass

    async def read_page(self, model: str, image: bytes, content_type: str):
        from workbook.infrastructure.ocr import OcrError, PageRead

        FakeOcr.calls += 1
        page = PAGES.get(hashlib.sha256(image).hexdigest())
        if page is None:
            raise OcrError("The reading model returned HTTP 500")
        return PageRead.model_validate(page)
