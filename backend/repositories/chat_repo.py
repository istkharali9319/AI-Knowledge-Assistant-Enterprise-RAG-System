from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models.chat import Chat
from models.message import Message
from repositories.base import BaseRepository


class ChatRepository(BaseRepository[Chat]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(Chat, db)

    async def get_by_user(self, user_id: str, skip: int = 0, limit: int = 20) -> tuple[list[Chat], int]:
        count_q = await self.db.execute(
            select(func.count()).select_from(Chat).where(Chat.user_id == user_id)
        )
        total = count_q.scalar_one()

        result = await self.db.execute(
            select(Chat)
            .where(Chat.user_id == user_id)
            .order_by(Chat.updated_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all()), total

    async def get_with_messages(self, chat_id: str, user_id: str) -> Chat | None:
        result = await self.db.execute(
            select(Chat)
            .options(selectinload(Chat.messages))
            .where(Chat.id == chat_id, Chat.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_recent_messages(self, chat_id: str, limit: int = 10) -> list[Message]:
        result = await self.db.execute(
            select(Message)
            .where(Message.chat_id == chat_id)
            .order_by(Message.created_at.desc())
            .limit(limit)
        )
        return list(reversed(result.scalars().all()))

    async def total_chats(self) -> int:
        result = await self.db.execute(select(func.count()).select_from(Chat))
        return result.scalar_one()

    async def total_messages(self) -> int:
        result = await self.db.execute(select(func.count()).select_from(Message))
        return result.scalar_one()

    async def total_tokens(self) -> int:
        result = await self.db.execute(select(func.sum(Message.tokens_used)))
        return result.scalar_one() or 0

    async def avg_latency(self) -> float:
        result = await self.db.execute(select(func.avg(Message.latency_ms)))
        return float(result.scalar_one() or 0.0)
