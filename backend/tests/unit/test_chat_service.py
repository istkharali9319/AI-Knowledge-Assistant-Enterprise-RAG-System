from __future__ import annotations

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from models.chat import Chat
from schemas.chat import ChatFilters, ChatRequest
from services.chat_service import ChatService


@pytest.mark.asyncio
async def test_get_or_create_chat_creates_new_when_no_id(db):
    svc = ChatService(db)
    chat = await svc.get_or_create_chat(None, user_id="user-1")
    assert chat.id is not None
    assert chat.user_id == "user-1"


@pytest.mark.asyncio
async def test_get_or_create_chat_returns_existing(db):
    svc = ChatService(db)
    created = await svc.get_or_create_chat(None, user_id="user-1")
    fetched = await svc.get_or_create_chat(created.id, user_id="user-1")
    assert fetched.id == created.id


@pytest.mark.asyncio
async def test_get_or_create_chat_404_for_missing_id(db):
    svc = ChatService(db)
    with pytest.raises(HTTPException) as exc_info:
        await svc.get_or_create_chat("does-not-exist", user_id="user-1")
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_get_or_create_chat_404_for_other_users_chat(db):
    svc = ChatService(db)
    chat = await svc.get_or_create_chat(None, user_id="user-1")
    with pytest.raises(HTTPException) as exc_info:
        await svc.get_or_create_chat(chat.id, user_id="user-2")
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_new_chat_is_committed_not_just_flushed(db):
    """Regression test for the streaming 404 race.

    stream_chat() emits the new chat's id over SSE the moment it's created, and
    the client immediately opens a *separate* request to fetch it. That only
    works if the row is durably committed at creation time — flush() alone is
    only visible within this same still-open transaction, which a concurrent
    request can't see. Rolling back here must NOT erase the chat: that's what
    proves it was actually committed, not merely flushed.
    """
    svc = ChatService(db)
    chat = await svc.get_or_create_chat(None, user_id="user-1")
    chat_id = chat.id

    await db.rollback()

    result = await db.execute(select(Chat).where(Chat.id == chat_id))
    assert result.scalar_one_or_none() is not None


@pytest.mark.asyncio
async def test_chat_persists_user_and_assistant_messages(db, mock_rag_agent):
    svc = ChatService(db)
    result = await svc.chat(ChatRequest(message="What is Python?", stream=False), user_id="user-1")

    assert result["answer"] == "This is a test answer."
    assert result["tokens_used"] == 42

    chat = await svc.get_chat(result["chat_id"], user_id="user-1")
    roles = [m.role for m in chat.messages]
    assert roles == ["user", "assistant"]


@pytest.mark.asyncio
async def test_chat_auto_generates_title_from_first_message(db, mock_rag_agent):
    svc = ChatService(db)
    result = await svc.chat(ChatRequest(message="Hello", stream=False), user_id="user-1")
    chat = await svc.get_chat(result["chat_id"], user_id="user-1")
    assert chat.title == "Test Chat"  # from FakeLLMClient's canned title


@pytest.mark.asyncio
async def test_delete_chat_removes_it(db, mock_rag_agent):
    svc = ChatService(db)
    result = await svc.chat(ChatRequest(message="Hello", stream=False), user_id="user-1")
    await svc.delete_chat(result["chat_id"], user_id="user-1")

    with pytest.raises(HTTPException) as exc_info:
        await svc.get_chat(result["chat_id"], user_id="user-1")
    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_chat_translates_request_filters_for_the_agent(db, monkeypatch):
    """ChatRequest.filters must reach run_rag_agent as the Pinecone-style dict
    the retriever/vector-store layer expects, not the raw ChatFilters model."""
    captured = {}

    async def _fake_run_rag_agent(**kwargs):
        captured.update(kwargs)
        return {"answer": "ok", "sources": [], "tokens_used": 1}

    monkeypatch.setattr("services.chat_service.run_rag_agent", _fake_run_rag_agent)
    monkeypatch.setattr("services.chat_service.load_memory", lambda chat_id: _empty_history())
    monkeypatch.setattr("services.chat_service.save_memory", _noop)
    monkeypatch.setattr("services.chat_service.get_cached_answer", _no_cached_answer)
    monkeypatch.setattr("services.chat_service.set_cached_answer", _noop)

    svc = ChatService(db)
    request = ChatRequest(
        message="What's in the images?",
        stream=False,
        filters=ChatFilters(content_types=["image"]),
    )
    await svc.chat(request, user_id="user-1")

    assert captured["filters"] == {"type": {"$in": ["image"]}}


async def _empty_history():
    return []


async def _noop(*args, **kwargs):
    return None


async def _no_cached_answer(*args, **kwargs):
    return None
