from __future__ import annotations

import json

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_chat_non_streaming_returns_answer(client: AsyncClient, auth_headers, mock_rag_agent):
    resp = await client.post(
        "/api/v1/chat",
        headers=auth_headers,
        json={"message": "What is Python?", "stream": False},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["answer"] == "This is a test answer."
    assert "chat_id" in data


@pytest.mark.asyncio
async def test_chat_requires_auth(client: AsyncClient):
    resp = await client.post("/api/v1/chat", json={"message": "hi", "stream": False})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_chat_accepts_metadata_filters(client: AsyncClient, auth_headers, mock_rag_agent):
    resp = await client.post(
        "/api/v1/chat",
        headers=auth_headers,
        json={
            "message": "What's in the uploaded charts?",
            "stream": False,
            "filters": {"content_types": ["image", "table"], "file_types": ["pdf"]},
        },
    )
    assert resp.status_code == 200
    assert resp.json()["answer"] == "This is a test answer."


@pytest.mark.asyncio
async def test_chat_rejects_unknown_content_type_filter(client: AsyncClient, auth_headers):
    resp = await client.post(
        "/api/v1/chat",
        headers=auth_headers,
        json={
            "message": "hi",
            "stream": False,
            "filters": {"content_types": ["video"]},
        },
    )
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_new_chat_is_immediately_gettable(client: AsyncClient, auth_headers, mock_rag_agent):
    """The chat_id returned must be usable right away, not just after some delay."""
    resp = await client.post(
        "/api/v1/chat",
        headers=auth_headers,
        json={"message": "What is Python?", "stream": False},
    )
    chat_id = resp.json()["chat_id"]

    detail = await client.get(f"/api/v1/chat/{chat_id}", headers=auth_headers)
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 2


@pytest.mark.asyncio
async def test_chat_history_lists_own_chats_only(
    client: AsyncClient, auth_headers, other_auth_headers, mock_rag_agent
):
    await client.post(
        "/api/v1/chat", headers=auth_headers, json={"message": "hi", "stream": False}
    )

    mine = await client.get("/api/v1/chat/history", headers=auth_headers)
    theirs = await client.get("/api/v1/chat/history", headers=other_auth_headers)

    assert mine.json()["total"] == 1
    assert theirs.json()["total"] == 0


@pytest.mark.asyncio
async def test_get_chat_404_for_other_users_chat(
    client: AsyncClient, auth_headers, other_auth_headers, mock_rag_agent
):
    created = await client.post(
        "/api/v1/chat", headers=auth_headers, json={"message": "hi", "stream": False}
    )
    chat_id = created.json()["chat_id"]

    resp = await client.get(f"/api/v1/chat/{chat_id}", headers=other_auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_get_chat_404_for_nonexistent(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/chat/does-not-exist", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_chat(client: AsyncClient, auth_headers, mock_rag_agent):
    created = await client.post(
        "/api/v1/chat", headers=auth_headers, json={"message": "hi", "stream": False}
    )
    chat_id = created.json()["chat_id"]

    resp = await client.delete(f"/api/v1/chat/{chat_id}", headers=auth_headers)
    assert resp.status_code == 204

    get_resp = await client.get(f"/api/v1/chat/{chat_id}", headers=auth_headers)
    assert get_resp.status_code == 404


@pytest.mark.asyncio
async def test_streaming_chat_emits_chat_id_then_tokens_then_done(
    client: AsyncClient, auth_headers, mock_streaming_chat
):
    events = []
    async with client.stream(
        "POST",
        "/api/v1/chat",
        headers=auth_headers,
        json={"message": "hello", "stream": True},
    ) as resp:
        assert resp.status_code == 200
        async for line in resp.aiter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[len("data: "):]))

    event_types = [e["type"] for e in events]
    assert event_types[0] == "chat_id"
    assert "token" in event_types
    assert event_types[-1] == "done"

    full_answer = "".join(e["content"] for e in events if e["type"] == "token")
    assert full_answer == "Hello world"


@pytest.mark.asyncio
async def test_streaming_chat_is_gettable_after_stream_completes(
    client: AsyncClient, auth_headers, mock_streaming_chat
):
    chat_id = None
    async with client.stream(
        "POST",
        "/api/v1/chat",
        headers=auth_headers,
        json={"message": "hello", "stream": True},
    ) as resp:
        async for line in resp.aiter_lines():
            if line.startswith("data: "):
                data = json.loads(line[len("data: "):])
                if data["type"] == "chat_id":
                    chat_id = data["chat_id"]

    detail = await client.get(f"/api/v1/chat/{chat_id}", headers=auth_headers)
    assert detail.status_code == 200
