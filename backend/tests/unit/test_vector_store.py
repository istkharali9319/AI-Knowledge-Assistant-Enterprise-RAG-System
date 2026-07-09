from __future__ import annotations

import pytest
from sqlalchemy import select

from models.embedding_metadata import EmbeddingMetadata
from utils.vector_store import _apply_filter


async def _seed(db, document_id: str, pinecone_id: str) -> None:
    db.add(
        EmbeddingMetadata(
            document_id=document_id,
            pinecone_id=pinecone_id,
            chunk_index=0,
            chunk_text="text",
            namespace="user-1",
        )
    )
    await db.flush()


@pytest.mark.asyncio
async def test_apply_filter_with_no_filter_is_noop(db):
    await _seed(db, "doc-a", "doc-a_0")
    await _seed(db, "doc-b", "doc-b_0")

    stmt = _apply_filter(select(EmbeddingMetadata), None)
    rows = (await db.execute(stmt)).scalars().all()
    assert {r.document_id for r in rows} == {"doc-a", "doc-b"}


@pytest.mark.asyncio
async def test_apply_filter_restricts_to_document_ids(db):
    await _seed(db, "doc-a", "doc-a_0")
    await _seed(db, "doc-b", "doc-b_0")
    await _seed(db, "doc-c", "doc-c_0")

    stmt = _apply_filter(
        select(EmbeddingMetadata), {"document_id": {"$in": ["doc-a", "doc-c"]}}
    )
    rows = (await db.execute(stmt)).scalars().all()
    assert {r.document_id for r in rows} == {"doc-a", "doc-c"}


@pytest.mark.asyncio
async def test_apply_filter_ignores_unrecognized_shape(db):
    await _seed(db, "doc-a", "doc-a_0")

    # A filter dict that doesn't match the only shape this app emits should be a no-op.
    stmt = _apply_filter(select(EmbeddingMetadata), {"unrelated_field": {"$eq": "x"}})
    rows = (await db.execute(stmt)).scalars().all()
    assert len(rows) == 1
