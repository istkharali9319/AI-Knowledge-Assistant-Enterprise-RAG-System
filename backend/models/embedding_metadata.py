from __future__ import annotations

from typing import TYPE_CHECKING, Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from models.base import BaseModel

if TYPE_CHECKING:
    from models.document import Document

# Must match the configured embedding provider's output size (BGE bge-small-en-v1.5 = 384,
# OpenAI text-embedding-3-small = 1536). Changing RAG_EMBEDDING_PROVIDER requires a migration.
EMBEDDING_DIMENSION = 384


class EmbeddingMetadata(BaseModel):
    __tablename__ = "embedding_metadata"

    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("documents.id"), nullable=False, index=True
    )
    pinecone_id: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIMENSION), nullable=True)
    namespace: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    document: Mapped["Document"] = relationship("Document", back_populates="embeddings")
