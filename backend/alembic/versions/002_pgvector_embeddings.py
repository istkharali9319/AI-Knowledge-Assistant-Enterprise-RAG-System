"""Add pgvector embedding column, replacing external Pinecone vector store

Revision ID: 002
Revises: 001
Create Date: 2026-07-05

"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None

EMBEDDING_DIMENSION = 384


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column(
        "embedding_metadata",
        sa.Column("embedding", Vector(EMBEDDING_DIMENSION), nullable=True),
    )
    op.add_column(
        "embedding_metadata",
        sa.Column("namespace", sa.String(100), nullable=True),
    )
    op.create_index(
        "ix_embedding_metadata_namespace", "embedding_metadata", ["namespace"]
    )
    op.execute(
        "CREATE INDEX ix_embedding_metadata_embedding_hnsw "
        "ON embedding_metadata USING hnsw (embedding vector_cosine_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_embedding_metadata_embedding_hnsw")
    op.drop_index("ix_embedding_metadata_namespace", table_name="embedding_metadata")
    op.drop_column("embedding_metadata", "namespace")
    op.drop_column("embedding_metadata", "embedding")
