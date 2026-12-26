"""Page images from PDF, PNG, JPEG and TIFF files. File types are detected from content, not names.

These functions are CPU-bound; call them with `asyncio.to_thread`.
"""

import io
import threading
import warnings
from dataclasses import dataclass

import pypdfium2 as pdfium
from PIL import Image, ImageOps, UnidentifiedImageError
from PIL.Image import DecompressionBombError, DecompressionBombWarning

PDF_DPI = 200
MAX_SIDE = 4000  # longest side of a rendered page, in pixels

_IMAGE_TYPES = {"PNG": "image/png", "JPEG": "image/jpeg", "TIFF": "image/tiff"}
_pdf_lock = threading.Lock()  # PDFium is not thread-safe


class PageError(Exception):
    pass


@dataclass(frozen=True)
class DocumentInfo:
    content_type: str
    pages: list[dict]  # [{"width", "height", "unit"}]: pixels for images, inches for PDFs


@dataclass(frozen=True)
class PageImage:
    data: bytes
    content_type: str


def _open_image(data: bytes, max_pixels: int) -> Image.Image:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DecompressionBombWarning)  # the size is checked below, before decoding
        try:
            image = Image.open(io.BytesIO(data), formats=tuple(_IMAGE_TYPES))
        except (UnidentifiedImageError, DecompressionBombError, OSError, ValueError, SyntaxError) as exc:
            raise PageError("is not a readable PDF, PNG, JPEG or TIFF file") from exc
    _check_pixels(image, max_pixels)
    return image


def _check_pixels(image: Image.Image, max_pixels: int) -> None:
    if image.width * image.height > max_pixels:
        raise PageError(f"has a page larger than {max_pixels // 1_000_000} megapixels")


def _upright_size(image: Image.Image) -> tuple[int, int]:
    swapped = image.getexif().get(0x0112) in (5, 6, 7, 8)  # EXIF orientation turned by 90°
    return (image.height, image.width) if swapped else image.size


def _open_pdf(data: bytes) -> pdfium.PdfDocument:
    try:
        return pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise PageError("is not a readable PDF (it may be damaged or password-protected)") from exc


def inspect(data: bytes, *, max_pages: int, max_pixels: int) -> DocumentInfo:
    """Validate a file and measure its pages."""
    if not data:
        raise PageError("is empty")
    too_many = PageError(f"has more than {max_pages} pages")
    if data[:1024].lstrip().startswith(b"%PDF-"):
        with _pdf_lock:
            pdf = _open_pdf(data)
            try:
                if len(pdf) == 0:
                    raise PageError("has no pages")
                if len(pdf) > max_pages:
                    raise too_many
                sizes = [pdf.get_page_size(i) for i in range(len(pdf))]
            finally:
                pdf.close()
        if any(w <= 0 or h <= 0 for w, h in sizes):
            raise PageError("has an empty page")
        return DocumentInfo(
            "application/pdf",
            [{"width": round(w / 72, 4), "height": round(h / 72, 4), "unit": "inch"} for w, h in sizes],
        )
    image = _open_image(data, max_pixels)
    try:
        count = getattr(image, "n_frames", 1) if image.format == "TIFF" else 1
        if count > max_pages:
            raise too_many
        pages = []
        for i in range(count):
            image.seek(i)
            _check_pixels(image, max_pixels)
            width, height = _upright_size(image)
            pages.append({"width": width, "height": height, "unit": "pixel"})
        image.seek(0)
        image.load()  # a truncated or corrupt file fails here, at upload, not later in the worker
    except (OSError, ValueError, SyntaxError, EOFError) as exc:
        raise PageError("is damaged") from exc
    return DocumentInfo(_IMAGE_TYPES[str(image.format)], pages)


def render(data: bytes, content_type: str, page: int, *, max_pixels: int) -> PageImage:
    """One page (1-based) as an upright PNG or JPEG that browsers and reading models accept."""
    if content_type == "application/pdf":
        with _pdf_lock:
            pdf = _open_pdf(data)
            try:
                width, height = pdf.get_page_size(page - 1)
                scale = min(PDF_DPI / 72, MAX_SIDE / max(width, height))
                image = pdf[page - 1].render(scale=scale).to_pil()
            except pdfium.PdfiumError as exc:
                raise PageError(f"page {page} could not be rendered") from exc
            finally:
                pdf.close()
        return _png(image)
    image = _open_image(data, max_pixels)
    upright = image.getexif().get(0x0112, 1) == 1
    if upright and content_type != "image/tiff" and max(image.size) <= MAX_SIDE:
        return PageImage(data, content_type)
    try:
        image.seek(page - 1)
        _check_pixels(image, max_pixels)
        fixed = ImageOps.exif_transpose(image)
        fixed.thumbnail((MAX_SIDE, MAX_SIDE))
        return _png(fixed.convert("L" if fixed.mode in ("1", "L", "I;16") else "RGB"))
    except (OSError, ValueError, SyntaxError, EOFError) as exc:
        raise PageError(f"page {page} could not be read") from exc


def _png(image: Image.Image) -> PageImage:
    out = io.BytesIO()
    image.save(out, "PNG")
    return PageImage(out.getvalue(), "image/png")


def thumbnail(page: PageImage, side: int) -> PageImage:
    with Image.open(io.BytesIO(page.data)) as image:
        image.draft("RGB", (side, side))  # lets JPEG decode at a reduced size
        small = image.convert("RGB")
    small.thumbnail((side, side))
    out = io.BytesIO()
    small.save(out, "JPEG", quality=80)
    return PageImage(out.getvalue(), "image/jpeg")


def ink_ratio(image_data: bytes, box: tuple[float, float, float, float]) -> float:
    """Share of dark pixels inside a box given in 0..1 of the page. Used for checkboxes and signatures."""
    with Image.open(io.BytesIO(image_data)) as image:
        w, h = image.size
        left, top = max(0, int(box[0] * w)), max(0, int(box[1] * h))
        right, bottom = min(w, int(box[2] * w) + 1), min(h, int(box[3] * h) + 1)
        if right <= left or bottom <= top:
            return 0.0
        grey = image.convert("L").crop((left, top, right, bottom))
    histogram = grey.histogram()
    # Dark compared with this area's own paper (its 90th percentile), so shading and scans do not count as ink.
    total, seen, paper = sum(histogram), 0, 255
    for level, n in enumerate(histogram):
        seen += n
        if seen >= 0.9 * total:
            paper = level
            break
    return sum(histogram[: int(paper * 0.65)]) / total
