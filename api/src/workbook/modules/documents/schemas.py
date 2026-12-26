import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, StringConstraints, field_validator, model_validator

from workbook.core.schemas import Entity, Name, Out, Schema

ProjectKind = Literal["classification", "extraction"]
FieldKind = Literal["field", "selectionMark", "signature", "table"]
ValueType = Literal["string", "number", "integer", "date", "nationalId"]
Split = Literal["none", "auto", "perPage"]

# Used in API paths and JSON keys, so: Latin letters, digits and . _ -
Identifier = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$", max_length=64)
]
Confidence = Annotated[float, Field(ge=0, le=1)]
Unit = Annotated[float, Field(ge=0, le=1)]


class ProjectIn(Schema):
    kind: ProjectKind
    name: Name
    slug: Identifier
    description: str = Field(default="", max_length=2000)
    reading_model_id: uuid.UUID | None = None


class ProjectPatch(Schema):
    name: Name | None = None
    description: str | None = Field(default=None, max_length=2000)
    reading_model_id: uuid.UUID | None = None
    min_confidence: Confidence | None = None


class ProjectOut(Entity):
    kind: str
    name: str
    slug: str
    description: str
    reading_model_id: uuid.UUID | None
    reading_model_label: str | None
    min_confidence: float
    file_count: int
    active_model: str | None  # "name v2"
    review_count: int


class TypeIn(Schema):
    name: Identifier
    description: str = Field(default="", max_length=2000)


class TypePatch(Schema):
    name: Identifier | None = None
    description: str | None = Field(default=None, max_length=2000)
    min_confidence: Confidence | None = None
    extraction_project_id: uuid.UUID | None = None


class TypeOut(Entity):
    name: str
    description: str
    min_confidence: float | None
    extraction_project_id: uuid.UUID | None


class TableColumn(Schema):
    name: Identifier
    value_type: ValueType = "string"


class FieldIn(Schema):
    name: Identifier
    kind: FieldKind = "field"
    value_type: ValueType = "string"
    columns: list[TableColumn] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def _columns(self) -> "FieldIn":
        if (self.kind == "table") != bool(self.columns):
            raise ValueError("A table needs at least one column, and only tables have columns")
        if len({c.name for c in self.columns}) != len(self.columns):
            raise ValueError("Column names must be different")
        return self


class FieldPatch(Schema):
    name: Identifier | None = None
    value_type: ValueType | None = None
    position: int | None = Field(default=None, ge=0, le=1000)


class FieldOut(Entity):
    name: str
    kind: str
    value_type: str
    columns: list[TableColumn]
    color: str
    position: int


class FileOut(Entity):
    filename: str
    content_type: str
    size_bytes: int
    pages: list[dict]
    doc_type_id: uuid.UUID | None
    held_out: bool
    label_count: int = 0


class FilesPatch(Schema):
    """Assign several files at once. Only the values that are sent change."""

    file_ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    doc_type_id: uuid.UUID | None = None
    held_out: bool | None = None


class Region(Schema):
    page: int = Field(ge=1)
    polygon: list[Unit] = Field(min_length=8, max_length=8)


class Label(Schema):
    field_id: uuid.UUID
    row: int | None = Field(default=None, ge=0, le=999)
    column: str | None = Field(default=None, max_length=64)
    value: str = Field(default="", max_length=5000)
    regions: list[Region] = Field(min_length=1, max_length=20)


class LabelsIn(Schema):
    labels: list[Label] = Field(max_length=5000)


class LabelOut(Out):
    field_id: uuid.UUID
    row: int | None
    column: str | None
    value: str
    regions: list[Region]


class TrainIn(Schema):
    name: Identifier
    description: str = Field(default="", max_length=2000)


class ModelOut(Entity):
    project_id: uuid.UUID
    project_name: str
    kind: str
    name: str
    version: int
    description: str
    status: str
    error: str | None
    is_active: bool
    metrics: dict | None
    pages_done: int
    pages_total: int
    trained_at: datetime | None


class ReadinessItem(Out):
    name: str
    samples: int
    held_out: int


class ReadinessOut(Out):
    """What is still missing before training can start. `problems` are stable codes for the UI."""

    reading_model: bool
    minimum: int
    items: list[ReadinessItem]
    problems: list[str]


class RunOut(Entity):
    project_id: uuid.UUID
    file_id: uuid.UUID
    filename: str
    pages: list[dict]
    kind: str
    source: str
    model: str
    status: str
    reason: str | None
    error: str | None
    expected_type: str | None
    detected_type: str | None
    confidence: float | None
    split: str


class RunDetailOut(RunOut):
    response: dict  # exactly what the public API returns


class ReviewIn(Schema):
    # The type a person decided on, or null to reject the document.
    doc_type: str | None = Field(max_length=64)


class RunOptions(Schema):
    expected_type: str | None = Field(default=None, max_length=64)
    pages: str | None = Field(default=None, max_length=200)  # e.g. "1-3,5"
    split: Split = "none"

    @field_validator("expected_type", "pages")
    @classmethod
    def _blank_is_none(cls, value: str | None) -> str | None:
        return value.strip() or None if value else None
