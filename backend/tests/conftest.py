from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from core.database import Base, get_db
from core.redis import close_redis_pool, create_redis_pool
from main import create_app
from models.role import Role

TEST_DB_URL = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(TEST_DB_URL, echo=False)
TestSessionFactory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture(scope="function")
async def db() -> AsyncGenerator[AsyncSession, None]:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    async with TestSessionFactory() as session:
        yield session
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture
async def client(db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    # ASGITransport doesn't run the app's lifespan, so the Redis pool (used by
    # rate limiting and response caching) needs to be created/torn down here.
    create_redis_pool()
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac
    finally:
        await close_redis_pool()


@pytest_asyncio.fixture
async def fake_embeddings(monkeypatch, db: AsyncSession):
    """Replace the real BGE/sentence-transformers provider with a deterministic stub,
    and make document ingestion run inline instead of dispatching to Celery.

    Keeps document/retriever tests fast and hermetic — no model download, no
    real broker/worker, and processing happens against the same in-memory
    test session so results are visible immediately after the upload call
    returns (matching the tests' synchronous assertions).
    """

    class FakeEmbeddingProvider:
        dimension = 384

        async def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return [[0.1] * self.dimension for _ in texts]

        async def embed_query(self, text: str) -> list[float]:
            return [0.1] * self.dimension

    provider = FakeEmbeddingProvider()
    monkeypatch.setattr("rag.embeddings.get_embedding_provider", lambda: provider)
    monkeypatch.setattr("services.document_processing.get_embedding_provider", lambda: provider)
    monkeypatch.setattr("rag.retrievers.similarity.get_embedding_provider", lambda: provider)
    monkeypatch.setattr("rag.retrievers.mmr.get_embedding_provider", lambda: provider)
    monkeypatch.setattr("rag.retrievers.multi_query.get_embedding_provider", lambda: provider)

    async def _inline_enqueue(doc_id: str, content: bytes) -> None:
        from services.document_processing import process_document
        await process_document(doc_id, content, db)

    monkeypatch.setattr("services.document_service.enqueue_document_processing", _inline_enqueue)
    return provider


async def _register_and_login(client: AsyncClient, email: str, username: str) -> dict:
    await client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "password": "SecurePass1"},
    )
    resp = await client.post(
        "/api/v1/auth/login", json={"email": email, "password": "SecurePass1"}
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture
async def auth_headers(client: AsyncClient) -> dict:
    """Bearer headers for a freshly registered, non-admin user."""
    return await _register_and_login(client, "user@example.com", "regularuser")


@pytest_asyncio.fixture
async def other_auth_headers(client: AsyncClient) -> dict:
    """Bearer headers for a second, distinct user — for ownership-isolation tests."""
    return await _register_and_login(client, "other@example.com", "otheruser")


@pytest_asyncio.fixture
async def admin_headers(client: AsyncClient, db: AsyncSession) -> dict:
    """Bearer headers for a user promoted to the admin role directly in the DB.

    The test DB isn't seeded via Alembic, so the 'admin' role doesn't exist yet
    unless we create it here.
    """
    role = (await db.execute(select(Role).where(Role.name == "admin"))).scalar_one_or_none()
    if role is None:
        role = Role(name="admin", description="Admin")
        db.add(role)
        await db.flush()

    await client.post(
        "/api/v1/auth/register",
        json={"email": "admin@example.com", "username": "adminuser", "password": "SecurePass1"},
    )
    from models.user import User

    user = (
        await db.execute(select(User).where(User.email == "admin@example.com"))
    ).scalar_one()
    user.role_id = role.id
    await db.commit()

    resp = await client.post(
        "/api/v1/auth/login", json={"email": "admin@example.com", "password": "SecurePass1"}
    )
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


class _FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class _FakeCompletionChoice:
    def __init__(self, content: str) -> None:
        self.message = _FakeMessage(content)


class _FakeCompletion:
    def __init__(self, content: str) -> None:
        self.choices = [_FakeCompletionChoice(content)]


class _FakeDelta:
    def __init__(self, content: str | None) -> None:
        self.content = content


class _FakeStreamChoice:
    def __init__(self, content: str | None) -> None:
        self.delta = _FakeDelta(content)


class _FakeChunk:
    def __init__(self, content: str | None) -> None:
        self.choices = [_FakeStreamChoice(content)]


class _FakeCompletions:
    def __init__(self, answer_tokens: list[str], title: str) -> None:
        self._answer_tokens = answer_tokens
        self._title = title

    async def create(self, *, stream: bool = False, **kwargs):
        if stream:
            async def _gen():
                for tok in self._answer_tokens:
                    yield _FakeChunk(tok)
            return _gen()
        return _FakeCompletion(self._title)


class FakeLLMClient:
    """Stand-in for AsyncOpenAI: supports both plain and streaming chat.completions.create."""

    def __init__(self, answer_tokens: list[str] | None = None, title: str = "Test Chat") -> None:
        self.chat = type("Chat", (), {})()
        self.chat.completions = _FakeCompletions(answer_tokens or ["Hi", " there"], title)


@pytest_asyncio.fixture
async def mock_rag_agent(monkeypatch):
    """Stub run_rag_agent (used by the non-streaming /chat endpoint) with a canned answer."""

    async def _fake_run_rag_agent(**kwargs):
        return {
            "answer": "This is a test answer.",
            "sources": [],
            "tokens_used": 42,
        }

    monkeypatch.setattr("services.chat_service.run_rag_agent", _fake_run_rag_agent)
    monkeypatch.setattr("services.chat_service.load_memory", lambda chat_id: _empty_history())
    monkeypatch.setattr("services.chat_service.save_memory", _noop_save_memory)
    monkeypatch.setattr("services.chat_service.get_llm_client", lambda: FakeLLMClient())
    # These tests call ChatService directly (no app/lifespan), so the Redis
    # pool backing the response cache is never initialised — bypass it here,
    # same as the "client" fixture does for full API-level tests.
    monkeypatch.setattr("services.chat_service.get_cached_answer", _no_cached_answer)
    monkeypatch.setattr("services.chat_service.set_cached_answer", _noop_save_memory)


@pytest_asyncio.fixture
async def mock_streaming_chat(monkeypatch):
    """Stub the streaming /chat pipeline: skip retrieval, stream back canned tokens."""

    async def _fake_classify(state):
        return {**state, "question_type": "GENERAL_CONVERSATION"}

    monkeypatch.setattr("agents.nodes.classifier.classify_question", _fake_classify)
    monkeypatch.setattr("services.chat_service.load_memory", lambda chat_id: _empty_history())
    monkeypatch.setattr("services.chat_service.save_memory", _noop_save_memory)
    monkeypatch.setattr(
        "services.chat_service.get_llm_client",
        lambda: FakeLLMClient(answer_tokens=["Hello", " world"]),
    )


async def _empty_history():
    return []


async def _noop_save_memory(*args, **kwargs):
    return None


async def _no_cached_answer(*args, **kwargs):
    return None
