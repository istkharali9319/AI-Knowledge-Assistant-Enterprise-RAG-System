from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.user import User
from schemas.auth import UserResponse
from services.auth_service import require_admin

router = APIRouter(prefix="/admin", tags=["Admin"])


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    page: int = 1,
    page_size: int = 50,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """List all users (admin only)."""
    from repositories.user_repo import UserRepository
    repo = UserRepository(db)
    users = await repo.get_all_with_role(skip=(page - 1) * page_size, limit=page_size)
    return [
        UserResponse(
            id=u.id, email=u.email, username=u.username, full_name=u.full_name,
            is_active=u.is_active, is_verified=u.is_verified,
            role=u.role.name if u.role else None,
        )
        for u in users
    ]


@router.patch("/users/{user_id}/toggle-status", response_model=UserResponse)
async def toggle_user_status(
    user_id: str,
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Activate or deactivate a user account."""
    from repositories.user_repo import UserRepository
    from fastapi import HTTPException, status as http_status
    repo = UserRepository(db)
    user = await repo.get_with_role(user_id)
    if not user:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "User not found")
    user.is_active = not user.is_active
    return UserResponse(
        id=user.id, email=user.email, username=user.username, full_name=user.full_name,
        is_active=user.is_active, is_verified=user.is_verified,
        role=user.role.name if user.role else None,
    )


@router.get("/vector-store/stats")
async def vector_store_stats(_: User = Depends(require_admin)):
    """Return vector store (pgvector) index statistics."""
    from utils.vector_store import get_vector_store
    return await get_vector_store().describe_index_stats()
