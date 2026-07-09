from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_non_admin_forbidden_from_user_list(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/admin/users", headers=auth_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_admin_can_list_users(client: AsyncClient, admin_headers, auth_headers):
    resp = await client.get("/api/v1/admin/users", headers=admin_headers)
    assert resp.status_code == 200
    emails = [u["email"] for u in resp.json()]
    assert "admin@example.com" in emails
    assert "user@example.com" in emails


@pytest.mark.asyncio
async def test_admin_can_toggle_user_status(client: AsyncClient, admin_headers, auth_headers, db):
    from sqlalchemy import select
    from models.user import User

    user = (await db.execute(select(User).where(User.email == "user@example.com"))).scalar_one()
    assert user.is_active is True

    resp = await client.patch(f"/api/v1/admin/users/{user.id}/toggle-status", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["is_active"] is False


@pytest.mark.asyncio
async def test_toggle_status_404_for_missing_user(client: AsyncClient, admin_headers):
    resp = await client.patch(
        "/api/v1/admin/users/does-not-exist/toggle-status", headers=admin_headers
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_vector_store_stats_requires_admin(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/admin/vector-store/stats", headers=auth_headers)
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_vector_store_stats_as_admin(client: AsyncClient, admin_headers, monkeypatch):
    async def _fake_stats():
        return {"total_vector_count": 7}

    monkeypatch.setattr(
        "utils.vector_store.get_vector_store",
        lambda: type("S", (), {"describe_index_stats": staticmethod(_fake_stats)})(),
    )

    resp = await client.get("/api/v1/admin/vector-store/stats", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["total_vector_count"] == 7
