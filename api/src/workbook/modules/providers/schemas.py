import uuid
from typing import Literal

from pydantic import AnyHttpUrl, Field, TypeAdapter, ValidationError, field_validator

from workbook.core.schemas import Entity, Name, Schema
from workbook.infrastructure.llm.catalog import KINDS

KindName = Literal["ollama", "openai", "gemini", "openai_compatible", "ocr_server"]
ModelType = Literal["chat", "embedding", "rerank", "ocr"]


_HTTP_URL = TypeAdapter(AnyHttpUrl)


def _url(value: str | None) -> str | None:
    if not value:
        return None
    try:
        return str(_HTTP_URL.validate_python(value.strip())).rstrip("/")
    except ValidationError:
        raise ValueError("Enter a valid http(s) URL") from None


class ProviderIn(Schema):
    name: Name
    kind: KindName
    base_url: str | None = None
    api_key: str | None = Field(default=None, max_length=500)

    @field_validator("base_url")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        return _url(value)


class ProviderPatch(Schema):
    name: Name | None = None
    base_url: str | None = None
    api_key: str | None = Field(default=None, max_length=500)  # "" clears the key

    @field_validator("base_url")
    @classmethod
    def _check_url(cls, value: str | None) -> str | None:
        return _url(value)


class ProviderOut(Entity):
    name: str
    kind: str
    base_url: str
    has_api_key: bool
    model_count: int


class ProviderKindOut(Schema):
    key: str
    label: str
    default_base_url: str
    requires_api_key: bool
    can_manage_models: bool


def kinds_out() -> list[ProviderKindOut]:
    return [ProviderKindOut(**k.__dict__) for k in KINDS.values()]


class ModelIn(Schema):
    provider_id: uuid.UUID
    name: str = Field(min_length=1, max_length=200)
    label: str | None = Field(default=None, max_length=200)
    type: ModelType


class ModelPatch(Schema):
    label: str = Field(min_length=1, max_length=200)


class ModelOut(Entity):
    provider_id: uuid.UUID
    provider_name: str
    provider_kind: str
    name: str
    label: str
    type: str


class PullIn(Schema):
    name: str = Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9._:/-]+$")
    type: ModelType | None = None
    label: str | None = Field(default=None, max_length=200)


class TestResult(Schema):
    ok: bool
    message: str
