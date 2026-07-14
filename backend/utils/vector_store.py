from __future__ import annotations

from typing import Any

from sqlalchemy import func, select

from core.database import AsyncSessionFactory
from core.logging import get_logger
from models.embedding_metadata import EmbeddingMetadata

logger = get_logger(__name__)


def _apply_filter(stmt, filter: dict[str, Any] | None):
    """Translate the small subset of Pinecone-style filters this app actually emits.

    `type` and `file_type` filter on the `chunk_metadata` JSON column (set at
    ingestion time — see services/document_processing.py), `document_id` and
    `created_at` filter on their own EmbeddingMetadata columns.
    """
    if not filter:
        return stmt

    document_ids = filter.get("document_id", {}).get("$in")
    if document_ids:
        stmt = stmt.where(EmbeddingMetadata.document_id.in_(document_ids))

    content_types = filter.get("type", {}).get("$in")
    if content_types:
        stmt = stmt.where(EmbeddingMetadata.chunk_metadata["type"].as_string().in_(content_types))

    file_types = filter.get("file_type", {}).get("$in")
    if file_types:
        stmt = stmt.where(EmbeddingMetadata.chunk_metadata["file_type"].as_string().in_(file_types))

    date_range = filter.get("created_at")
    if date_range:
        gte = date_range.get("$gte")
        if gte:
            stmt = stmt.where(EmbeddingMetadata.created_at >= gte)
        lte = date_range.get("$lte")
        if lte:
            stmt = stmt.where(EmbeddingMetadata.created_at <= lte)

    return stmt


class PgVectorClient:
    """Vector similarity search backed by Postgres + pgvector.

    Unlike Pinecone, embeddings live in the same table as their chunk metadata
    (models.embedding_metadata), so there is no separate upsert/delete step —
    document_service writes the embedding column directly and deletion cascades
    from the parent Document row.
    """

    async def query(
        self,
        vector: list[float],
        top_k: int = 5,
        namespace: str = "",
        filter: dict[str, Any] | None = None,
        include_metadata: bool = True,
    ) -> list[dict[str, Any]]:
        distance = EmbeddingMetadata.embedding.cosine_distance(vector).label("distance")
        stmt = select(
            EmbeddingMetadata.pinecone_id,
            EmbeddingMetadata.chunk_text,
            EmbeddingMetadata.chunk_metadata,
            EmbeddingMetadata.embedding,
            distance,
        ).where(EmbeddingMetadata.embedding.isnot(None))

        if namespace:
            stmt = stmt.where(EmbeddingMetadata.namespace == namespace)
        stmt = _apply_filter(stmt, filter)
        stmt = stmt.order_by(distance).limit(top_k)

        async with AsyncSessionFactory() as session:
            rows = (await session.execute(stmt)).all()

        return [
            {
                "id": row.pinecone_id,
                "score": 1 - row.distance,
                "metadata": {**(row.chunk_metadata or {}), "text": row.chunk_text[:1000]},
                "values": list(row.embedding) if row.embedding is not None else [],
            }
            for row in rows
        ]

    async def describe_index_stats(self) -> dict[str, Any]:
        async with AsyncSessionFactory() as session:
            total = (
                await session.execute(select(func.count()).select_from(EmbeddingMetadata))
            ).scalar_one()
        return {"total_vector_count": total}


_client: PgVectorClient | None = None


def get_vector_store() -> PgVectorClient:
    global _client
    if _client is None:
        _client = PgVectorClient()
    return _client
