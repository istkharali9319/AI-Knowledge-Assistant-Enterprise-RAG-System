from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from models.embedding_metadata import EmbeddingMetadata
from utils.vector_store import _apply_filter


async def _seed(
    db,
    document_id: str,
    pinecone_id: str,
    chunk_metadata: dict | None = None,
    created_at: datetime | None = None,
) -> None:
    kwargs = {}
    if created_at is not None:
        kwargs["created_at"] = created_at
    db.add(
        EmbeddingMetadata(
            document_id=document_id,
            pinecone_id=pinecone_id,
            chunk_index=0,
            chunk_text="text",
            namespace="user-1",
            chunk_metadata=chunk_metadata,
            **kwargs,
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


@pytest.mark.asyncio
async def test_apply_filter_restricts_to_content_type(db):
    await _seed(db, "doc-a", "doc-a_0", chunk_metadata={"type": "text"})
    await _seed(db, "doc-a", "doc-a_1", chunk_metadata={"type": "image", "page": 2})
    await _seed(db, "doc-a", "doc-a_2", chunk_metadata={"type": "table", "page": 3})

    stmt = _apply_filter(select(EmbeddingMetadata), {"type": {"$in": ["image", "table"]}})
    rows = (await db.execute(stmt)).scalars().all()
    assert {r.pinecone_id for r in rows} == {"doc-a_1", "doc-a_2"}


@pytest.mark.asyncio
async def test_apply_filter_restricts_to_file_type(db):
    await _seed(db, "doc-a", "doc-a_0", chunk_metadata={"file_type": "pdf"})
    await _seed(db, "doc-b", "doc-b_0", chunk_metadata={"file_type": "docx"})

    stmt = _apply_filter(select(EmbeddingMetadata), {"file_type": {"$in": ["pdf"]}})
    rows = (await db.execute(stmt)).scalars().all()
    assert {r.pinecone_id for r in rows} == {"doc-a_0"}


@pytest.mark.asyncio
async def test_apply_filter_restricts_to_created_at_range(db):
    now = datetime.now()
    await _seed(db, "doc-a", "doc-a_0", created_at=now - timedelta(days=10))
    await _seed(db, "doc-b", "doc-b_0", created_at=now - timedelta(days=1))

    stmt = _apply_filter(
        select(EmbeddingMetadata),
        {"created_at": {"$gte": now - timedelta(days=2)}},
    )
    rows = (await db.execute(stmt)).scalars().all()
    assert {r.pinecone_id for r in rows} == {"doc-b_0"}


@pytest.mark.asyncio
async def test_apply_filter_combines_document_id_and_type(db):
    await _seed(db, "doc-a", "doc-a_0", chunk_metadata={"type": "text"})
    await _seed(db, "doc-a", "doc-a_1", chunk_metadata={"type": "image"})
    await _seed(db, "doc-b", "doc-b_0", chunk_metadata={"type": "image"})

    stmt = _apply_filter(
        select(EmbeddingMetadata),
        {"document_id": {"$in": ["doc-a"]}, "type": {"$in": ["image"]}},
    )
    rows = (await db.execute(stmt)).scalars().all()
    assert {r.pinecone_id for r in rows} == {"doc-a_1"}
