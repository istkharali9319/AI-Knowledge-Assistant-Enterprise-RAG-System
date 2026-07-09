from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.feedback import Feedback
from repositories.base import BaseRepository


class FeedbackRepository(BaseRepository[Feedback]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(Feedback, db)

    async def get_by_user(self, user_id: str) -> list[Feedback]:
        result = await self.db.execute(
            select(Feedback)
            .where(Feedback.user_id == user_id)
            .order_by(Feedback.created_at.desc())
        )
        return list(result.scalars().all())

    async def average_rating(self) -> float:
        result = await self.db.execute(select(func.avg(Feedback.rating)))
        return float(result.scalar_one() or 0.0)

    async def get_by_message(self, message_id: str) -> list[Feedback]:
        result = await self.db.execute(
            select(Feedback).where(Feedback.message_id == message_id)
        )
        return list(result.scalars().all())
