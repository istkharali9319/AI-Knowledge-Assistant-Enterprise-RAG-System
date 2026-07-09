from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.feedback import Feedback
from models.user import User
from schemas.feedback import FeedbackRequest, FeedbackResponse
from services.auth_service import get_current_user

router = APIRouter(prefix="/feedback", tags=["Feedback"])


@router.post("", response_model=FeedbackResponse, status_code=201)
async def submit_feedback(
    data: FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Submit a rating and optional comment for an AI response."""
    fb = Feedback(
        message_id=data.message_id,
        user_id=current_user.id,
        rating=data.rating,
        comment=data.comment,
        label=data.label,
    )
    db.add(fb)
    await db.flush()
    await db.refresh(fb)
    return FeedbackResponse.model_validate(fb)


@router.get("", response_model=list[FeedbackResponse])
async def my_feedback(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from repositories.feedback_repo import FeedbackRepository
    items = await FeedbackRepository(db).get_by_user(current_user.id)
    return [FeedbackResponse.model_validate(f) for f in items]
