from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.user import User
from schemas.analytics import AnalyticsResponse
from services.analytics_service import AnalyticsService
from services.auth_service import require_admin

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("", response_model=AnalyticsResponse)
async def get_analytics(
    _: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Return dashboard analytics. Admin only."""
    return await AnalyticsService(db).get_dashboard()
