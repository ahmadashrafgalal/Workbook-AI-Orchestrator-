"""retrieval v2: sections (parent-child), lexical index, chunk metadata, agent retrieval settings

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14 20:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEARCH_TSV_SQL = (
    "setweight(to_tsvector('simple'::regconfig, search_text), 'A') || "
    "to_tsvector('arabic'::regconfig, search_text) || to_tsvector('english'::regconfig, search_text)"
)


def upgrade() -> None:
    op.create_table(
        "sections",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("document_id", sa.UUID(), nullable=False),
        sa.Column("knowledge_base_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("heading", sa.Text(), nullable=False, server_default=""),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("meta", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.ForeignKeyConstraint(
            ["document_id"], ["documents.id"], name=op.f("fk_sections_document_id_documents"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["knowledge_base_id"],
            ["knowledge_bases.id"],
            name=op.f("fk_sections_knowledge_base_id_knowledge_bases"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sections")),
    )
    op.create_index(op.f("ix_sections_document_id"), "sections", ["document_id"], unique=False)
    op.create_index(op.f("ix_sections_knowledge_base_id"), "sections", ["knowledge_base_id"], unique=False)

    op.add_column("chunks", sa.Column("section_id", sa.UUID(), nullable=True))
    op.add_column("chunks", sa.Column("kind", sa.String(length=20), nullable=False, server_default="chunk"))
    op.add_column(
        "chunks", sa.Column("meta", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}")
    )
    op.add_column("chunks", sa.Column("search_text", sa.Text(), nullable=False, server_default=""))
    # Existing chunks stay keyword-searchable until their documents are re-indexed.
    op.execute("UPDATE chunks SET search_text = lower(content)")
    op.execute(f"ALTER TABLE chunks ADD COLUMN search_tsv tsvector GENERATED ALWAYS AS ({SEARCH_TSV_SQL}) STORED")
    op.create_foreign_key(
        op.f("fk_chunks_section_id_sections"), "chunks", "sections", ["section_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index(op.f("ix_chunks_section_id"), "chunks", ["section_id"], unique=False)
    op.create_index("ix_chunks_search_tsv", "chunks", ["search_tsv"], unique=False, postgresql_using="gin")
    op.execute("CREATE INDEX ix_chunks_meta_number ON chunks (knowledge_base_id, (meta->>'number'))")

    op.add_column("agents", sa.Column("retrieval_mode", sa.String(length=20), nullable=False, server_default="hybrid"))
    op.add_column("agents", sa.Column("score_threshold", sa.Float(), nullable=True))
    op.add_column("agents", sa.Column("rerank_model_id", sa.UUID(), nullable=True))
    op.add_column("agents", sa.Column("query_rewrite", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_foreign_key(
        op.f("fk_agents_rerank_model_id_ai_models"),
        "agents",
        "ai_models",
        ["rerank_model_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_agents_rerank_model_id_ai_models"), "agents", type_="foreignkey")
    op.drop_column("agents", "query_rewrite")
    op.drop_column("agents", "rerank_model_id")
    op.drop_column("agents", "score_threshold")
    op.drop_column("agents", "retrieval_mode")

    op.execute("DROP INDEX IF EXISTS ix_chunks_meta_number")
    op.drop_index("ix_chunks_search_tsv", table_name="chunks")
    op.drop_index(op.f("ix_chunks_section_id"), table_name="chunks")
    op.drop_constraint(op.f("fk_chunks_section_id_sections"), "chunks", type_="foreignkey")
    op.drop_column("chunks", "search_tsv")
    op.drop_column("chunks", "search_text")
    op.drop_column("chunks", "meta")
    op.drop_column("chunks", "kind")
    op.drop_column("chunks", "section_id")

    op.drop_index(op.f("ix_sections_knowledge_base_id"), table_name="sections")
    op.drop_index(op.f("ix_sections_document_id"), table_name="sections")
    op.drop_table("sections")
