"""
Integration tests that hit the real Postgres + pgvector instance (the same one
docker-compose brings up for local dev), not the SQLite stand-in used by the
rest of the suite. SQLite can't execute pgvector's cosine_distance operator, so
this is the only place that verifies the actual HNSW/cosine-similarity query
path added when Pinecone was replaced with pgvector.

Skips automatically if that Postgres instance isn't reachable (e.g. plain CI
without `docker compose up postgres`).
"""
from __future__ import annotations

import uuid

import pytest
import pytest_asyncio
from sqlalchemy import delete

from core.database import AsyncSessionFactory, engine
from models.document import Document
from models.embedding_metadata import EmbeddingMetadata
from models.user import User
from utils.vector_store import get_vector_store


@pytest_asyncio.fixture
async def real_db_or_skip():
    try:
        async with engine.connect() as conn:
            await conn.execute(__import__("sqlalchemy").text("SELECT 1"))
    except Exception as exc:
        pytest.skip(f"Real Postgres/pgvector instance not reachable: {exc}")


@pytest_asyncio.fixture
async def seeded_document(real_db_or_skip):
    """Create a real user + document, and clean everything up afterward."""
    user_id = f"test-{uuid.uuid4()}"
    doc_id = f"test-{uuid.uuid4()}"

    async with AsyncSessionFactory() as session:
        user = User(
            id=user_id,
            email=f"{user_id}@example.com",
            username=user_id[:30],
            password_hash="x",
        )
        session.add(user)
        document = Document(
            id=doc_id,
            user_id=user_id,
            title="Integration Test Doc",
            filename="integration.txt",
            file_type="txt",
            file_size=10,
            status="indexed",
            namespace=user_id,
        )
        session.add(document)
        await session.commit()

    yield {"user_id": user_id, "doc_id": doc_id}

    async with AsyncSessionFactory() as session:
        await session.execute(delete(EmbeddingMetadata).where(EmbeddingMetadata.document_id == doc_id))
        await session.execute(delete(Document).where(Document.id == doc_id))
        await session.execute(delete(User).where(User.id == user_id))
        await session.commit()


def _vector(base: float) -> list[float]:
    v = [0.0] * 384
    v[0] = base
    v[1] = 1.0 - base
    return v


@pytest.mark.asyncio
async def test_query_ranks_by_cosine_similarity(seeded_document):
    user_id, doc_id = seeded_document["user_id"], seeded_document["doc_id"]

    async with AsyncSessionFactory() as session:
        session.add(
            EmbeddingMetadata(
                document_id=doc_id,
                pinecone_id=f"{doc_id}_0",
                chunk_index=0,
                chunk_text="close match",
                namespace=user_id,
                embedding=_vector(0.9),
            )
        )
        session.add(
            EmbeddingMetadata(
                document_id=doc_id,
                pinecone_id=f"{doc_id}_1",
                chunk_index=1,
                chunk_text="far match",
                namespace=user_id,
                embedding=_vector(0.1),
            )
        )
        await session.commit()

    store = get_vector_store()
    results = await store.query(vector=_vector(0.95), top_k=5, namespace=user_id)

    assert len(results) == 2
    assert results[0]["metadata"]["text"] == "close match"  # nearest vector ranked first
    assert results[0]["score"] > results[1]["score"]
    assert len(results[0]["values"]) == 384


@pytest.mark.asyncio
async def test_query_respects_namespace_isolation(seeded_document):
    user_id, doc_id = seeded_document["user_id"], seeded_document["doc_id"]

    async with AsyncSessionFactory() as session:
        session.add(
            EmbeddingMetadata(
                document_id=doc_id,
                pinecone_id=f"{doc_id}_0",
                chunk_index=0,
                chunk_text="mine",
                namespace=user_id,
                embedding=_vector(0.5),
            )
        )
        await session.commit()

    store = get_vector_store()
    results = await store.query(vector=_vector(0.5), top_k=5, namespace="a-different-user")
    assert results == []


@pytest.mark.asyncio
async def test_query_filters_by_document_id(seeded_document):
    user_id, doc_id = seeded_document["user_id"], seeded_document["doc_id"]
    other_doc_id = f"test-{uuid.uuid4()}"

    async with AsyncSessionFactory() as session:
        session.add(
            EmbeddingMetadata(
                document_id=doc_id,
                pinecone_id=f"{doc_id}_0",
                chunk_index=0,
                chunk_text="wanted",
                namespace=user_id,
                embedding=_vector(0.5),
            )
        )
        await session.commit()

    store = get_vector_store()
    results = await store.query(
        vector=_vector(0.5),
        top_k=5,
        namespace=user_id,
        filter={"document_id": {"$in": [other_doc_id]}},
    )
    assert results == []


@pytest.mark.asyncio
async def test_query_filters_by_content_type(seeded_document):
    user_id, doc_id = seeded_document["user_id"], seeded_document["doc_id"]

    async with AsyncSessionFactory() as session:
        session.add(
            EmbeddingMetadata(
                document_id=doc_id,
                pinecone_id=f"{doc_id}_0",
                chunk_index=0,
                chunk_text="paragraph",
                namespace=user_id,
                embedding=_vector(0.5),
                chunk_metadata={"type": "text"},
            )
        )
        session.add(
            EmbeddingMetadata(
                document_id=doc_id,
                pinecone_id=f"{doc_id}_1",
                chunk_index=1,
                chunk_text="a caption of a chart",
                namespace=user_id,
                embedding=_vector(0.5),
                chunk_metadata={"type": "image", "page": 3},
            )
        )
        await session.commit()

    store = get_vector_store()
    results = await store.query(
        vector=_vector(0.5),
        top_k=5,
        namespace=user_id,
        filter={"type": {"$in": ["image"]}},
    )
    assert len(results) == 1
    assert results[0]["metadata"]["type"] == "image"


@pytest.mark.asyncio
async def test_describe_index_stats_counts_rows(seeded_document):
    user_id, doc_id = seeded_document["user_id"], seeded_document["doc_id"]

    store = get_vector_store()
    before = (await store.describe_index_stats())["total_vector_count"]

    async with AsyncSessionFactory() as session:
        session.add(
            EmbeddingMetadata(
                document_id=doc_id,
                pinecone_id=f"{doc_id}_0",
                chunk_index=0,
                chunk_text="counted",
                namespace=user_id,
                embedding=_vector(0.5),
            )
        )
        await session.commit()

    after = (await store.describe_index_stats())["total_vector_count"]
    assert after == before + 1
