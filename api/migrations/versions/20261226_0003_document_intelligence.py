"""document intelligence: classification and extraction projects

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26 21:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "doc_projects",
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("reading_model_id", sa.UUID(), nullable=True),
        sa.Column("min_confidence", sa.Float(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["reading_model_id"],
            ["ai_models.id"],
            name=op.f("fk_doc_projects_reading_model_id_ai_models"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_projects")),
        sa.UniqueConstraint("slug", name=op.f("uq_doc_projects_slug")),
    )
    op.create_table(
        "doc_api_keys",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("prefix", sa.String(length=20), nullable=False),
        sa.Column("key_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_doc_api_keys_created_by_users"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["doc_projects.id"],
            name=op.f("fk_doc_api_keys_project_id_doc_projects"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_api_keys")),
        sa.UniqueConstraint("key_hash", name=op.f("uq_doc_api_keys_key_hash")),
    )
    op.create_index(op.f("ix_doc_api_keys_project_id"), "doc_api_keys", ["project_id"], unique=False)
    op.create_table(
        "doc_fields",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("value_type", sa.String(length=20), nullable=False),
        sa.Column("columns", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("color", sa.String(length=9), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], ["doc_projects.id"], name=op.f("fk_doc_fields_project_id_doc_projects"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_fields")),
        sa.UniqueConstraint("project_id", "name", name=op.f("uq_doc_fields_project_id_name")),
    )
    op.create_index(op.f("ix_doc_fields_project_id"), "doc_fields", ["project_id"], unique=False)
    op.create_table(
        "doc_models",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("reading_model_id", sa.UUID(), nullable=True),
        sa.Column("dataset", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("artifact", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("metrics", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("pages_done", sa.Integer(), nullable=False),
        sa.Column("pages_total", sa.Integer(), nullable=False),
        sa.Column("trained_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["project_id"], ["doc_projects.id"], name=op.f("fk_doc_models_project_id_doc_projects"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["reading_model_id"],
            ["ai_models.id"],
            name=op.f("fk_doc_models_reading_model_id_ai_models"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_models")),
        sa.UniqueConstraint("name", "version", name=op.f("uq_doc_models_name_version")),
    )
    op.create_index(op.f("ix_doc_models_project_id"), "doc_models", ["project_id"], unique=False)
    op.create_index(
        "uq_doc_models_active", "doc_models", ["project_id"], unique=True, postgresql_where=sa.text("is_active")
    )
    op.create_table(
        "doc_types",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("min_confidence", sa.Float(), nullable=True),
        sa.Column("extraction_project_id", sa.UUID(), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["extraction_project_id"],
            ["doc_projects.id"],
            name=op.f("fk_doc_types_extraction_project_id_doc_projects"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["doc_projects.id"], name=op.f("fk_doc_types_project_id_doc_projects"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_types")),
        sa.UniqueConstraint("project_id", "name", name=op.f("uq_doc_types_project_id_name")),
    )
    op.create_index(op.f("ix_doc_types_project_id"), "doc_types", ["project_id"], unique=False)
    op.create_table(
        "doc_files",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("purpose", sa.String(length=10), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=60), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("pages", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("doc_type_id", sa.UUID(), nullable=True),
        sa.Column("held_out", sa.Boolean(), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["doc_type_id"], ["doc_types.id"], name=op.f("fk_doc_files_doc_type_id_doc_types"), ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["doc_projects.id"], name=op.f("fk_doc_files_project_id_doc_projects"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_files")),
    )
    op.create_index(op.f("ix_doc_files_doc_type_id"), "doc_files", ["doc_type_id"], unique=False)
    op.create_index("ix_doc_files_project_id_purpose", "doc_files", ["project_id", "purpose"], unique=False)
    op.create_table(
        "doc_labels",
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("field_id", sa.UUID(), nullable=False),
        sa.Column("row", sa.Integer(), nullable=True),
        sa.Column("column", sa.String(length=64), nullable=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("regions", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["field_id"], ["doc_fields.id"], name=op.f("fk_doc_labels_field_id_doc_fields"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["file_id"], ["doc_files.id"], name=op.f("fk_doc_labels_file_id_doc_files"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_labels")),
    )
    op.create_index(op.f("ix_doc_labels_field_id"), "doc_labels", ["field_id"], unique=False)
    op.create_index(op.f("ix_doc_labels_file_id"), "doc_labels", ["file_id"], unique=False)
    op.create_table(
        "doc_reads",
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("reading_model_id", sa.UUID(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["file_id"], ["doc_files.id"], name=op.f("fk_doc_reads_file_id_doc_files"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["reading_model_id"],
            ["ai_models.id"],
            name=op.f("fk_doc_reads_reading_model_id_ai_models"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_reads")),
        sa.UniqueConstraint(
            "file_id", "page", "reading_model_id", name=op.f("uq_doc_reads_file_id_page_reading_model_id")
        ),
    )
    op.create_index(op.f("ix_doc_reads_reading_model_id"), "doc_reads", ["reading_model_id"], unique=False)
    op.create_table(
        "doc_runs",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=10), nullable=False),
        sa.Column("model_id", sa.UUID(), nullable=False),
        sa.Column("extraction_model_id", sa.UUID(), nullable=True),
        sa.Column("page_numbers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("split", sa.String(length=10), nullable=False),
        sa.Column("expected_type", sa.String(length=64), nullable=True),
        sa.Column("detected_type", sa.String(length=64), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reason", sa.String(length=60), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reviewed_by", sa.UUID(), nullable=True),
        sa.Column("reviewed_type", sa.String(length=64), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["extraction_model_id"],
            ["doc_models.id"],
            name=op.f("fk_doc_runs_extraction_model_id_doc_models"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["file_id"], ["doc_files.id"], name=op.f("fk_doc_runs_file_id_doc_files"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["model_id"], ["doc_models.id"], name=op.f("fk_doc_runs_model_id_doc_models"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["project_id"], ["doc_projects.id"], name=op.f("fk_doc_runs_project_id_doc_projects"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"], ["users.id"], name=op.f("fk_doc_runs_reviewed_by_users"), ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doc_runs")),
    )
    op.create_index(op.f("ix_doc_runs_extraction_model_id"), "doc_runs", ["extraction_model_id"], unique=False)
    op.create_index(op.f("ix_doc_runs_file_id"), "doc_runs", ["file_id"], unique=False)
    op.create_index(op.f("ix_doc_runs_model_id"), "doc_runs", ["model_id"], unique=False)
    op.create_index("ix_doc_runs_project_id_created_at", "doc_runs", ["project_id", "created_at"], unique=False)
    op.create_index(op.f("ix_doc_runs_status"), "doc_runs", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_doc_runs_status"), table_name="doc_runs")
    op.drop_index("ix_doc_runs_project_id_created_at", table_name="doc_runs")
    op.drop_index(op.f("ix_doc_runs_model_id"), table_name="doc_runs")
    op.drop_index(op.f("ix_doc_runs_file_id"), table_name="doc_runs")
    op.drop_index(op.f("ix_doc_runs_extraction_model_id"), table_name="doc_runs")
    op.drop_table("doc_runs")
    op.drop_index(op.f("ix_doc_reads_reading_model_id"), table_name="doc_reads")
    op.drop_table("doc_reads")
    op.drop_index(op.f("ix_doc_labels_file_id"), table_name="doc_labels")
    op.drop_index(op.f("ix_doc_labels_field_id"), table_name="doc_labels")
    op.drop_table("doc_labels")
    op.drop_index("ix_doc_files_project_id_purpose", table_name="doc_files")
    op.drop_index(op.f("ix_doc_files_doc_type_id"), table_name="doc_files")
    op.drop_table("doc_files")
    op.drop_index(op.f("ix_doc_types_project_id"), table_name="doc_types")
    op.drop_table("doc_types")
    op.drop_index("uq_doc_models_active", table_name="doc_models", postgresql_where=sa.text("is_active"))
    op.drop_index(op.f("ix_doc_models_project_id"), table_name="doc_models")
    op.drop_table("doc_models")
    op.drop_index(op.f("ix_doc_fields_project_id"), table_name="doc_fields")
    op.drop_table("doc_fields")
    op.drop_index(op.f("ix_doc_api_keys_project_id"), table_name="doc_api_keys")
    op.drop_table("doc_api_keys")
    op.drop_table("doc_projects")
