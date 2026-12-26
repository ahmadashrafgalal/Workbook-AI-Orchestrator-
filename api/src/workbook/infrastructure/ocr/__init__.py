"""Reading engines: page image in, words with positions out.

Classification and extraction only depend on `OcrEngine`, so the model behind it can be replaced
from the Models page. `HttpOcrEngine` talks to any server that implements the small contract in
docs/DOCUMENTS.md. Page images are sent only to the server an admin configured there.
"""

from typing import Protocol

import httpx
from pydantic import BaseModel, Field, ValidationError, field_validator

from workbook.core.config import get_settings
from workbook.infrastructure.llm.http import get_http_client


class OcrError(Exception):
    """The reading engine failed. The message never contains document text."""


Polygon = list[float]  # x1, y1, … x4, y4 clockwise from the text's top-left corner, in image pixels


class _Shape(BaseModel):
    content: str
    polygon: Polygon = Field(min_length=8, max_length=8)

    @field_validator("polygon")
    @classmethod
    def _finite(cls, value: Polygon) -> Polygon:
        if any(not -1e6 < v < 1e6 for v in value):
            raise ValueError("polygon is out of range")
        return value


class OcrWord(_Shape):
    # None = the engine does not report confidence. It is passed on as "unknown", never guessed.
    confidence: float | None = Field(default=None, ge=0, le=1)


class OcrLine(_Shape):
    pass


class PageRead(BaseModel):
    """Words must be in reading order, with each word's characters in logical order (as typed)."""

    width: float = Field(gt=0)
    height: float = Field(gt=0)
    angle: float = 0
    words: list[OcrWord] = Field(max_length=20_000)
    lines: list[OcrLine] = Field(default_factory=list, max_length=5_000)


class OcrEngine(Protocol):
    async def read_page(self, model: str, image: bytes, content_type: str) -> PageRead: ...


class HttpOcrEngine:
    def __init__(self, base_url: str, api_key: str | None = None) -> None:
        self.url = base_url.rstrip("/") + "/read"
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    async def read_page(self, model: str, image: bytes, content_type: str) -> PageRead:
        try:
            resp = await get_http_client().post(
                self.url,
                headers=self.headers,
                data={"model": model},
                files={"image": ("page", image, content_type)},
                timeout=get_settings().ocr_timeout_seconds,
            )
        except httpx.HTTPError as exc:
            raise OcrError(f"The reading model could not be reached ({type(exc).__name__})") from exc
        if resp.status_code != 200:
            raise OcrError(f"The reading model returned HTTP {resp.status_code}")
        try:
            return PageRead.model_validate_json(resp.content)
        except ValidationError as exc:
            where = ".".join(str(p) for p in exc.errors()[0]["loc"]) or "body"
            raise OcrError(f"The reading model returned an unexpected response (at {where})") from exc


def make_ocr_engine(kind: str, base_url: str, api_key: str | None) -> OcrEngine:
    # Branch on `kind` here when an engine with another protocol is added.
    return HttpOcrEngine(base_url, api_key)
