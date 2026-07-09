from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.document import Document
from repositories.base import BaseRepository


class DocumentRepository(BaseRepository[Document]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(Document, db)

    async def get_by_user(
        self, user_id: str, skip: int = 0, limit: int = 20
    ) -> tuple[list[Document], int]:
        count_q = await self.db.execute(
            select(func.count()).select_from(Document).where(Document.user_id == user_id)
        )
        total = count_q.scalar_one()

        result = await self.db.execute(
            select(Document)
            .where(Document.user_id == user_id)
            .order_by(Document.created_at.desc())
            .offset(skip)
            .limit(limit)
        )
        return list(result.scalars().all()), total

    async def get_by_user_and_id(self, user_id: str, doc_id: str) -> Document | None:
        result = await self.db.execute(
            select(Document).where(Document.id == doc_id, Document.user_id == user_id)
        )
        return result.scalar_one_or_none()

    async def get_by_ids(self, doc_ids: list[str]) -> list[Document]:
        result = await self.db.execute(
            select(Document).where(Document.id.in_(doc_ids))
        )
        return list(result.scalars().all())

    async def count_by_status(self) -> dict[str, int]:
        result = await self.db.execute(
            select(Document.status, func.count()).group_by(Document.status)
        )
        return {row[0]: row[1] for row in result.all()}

    async def total_embeddings(self) -> int:
        result = await self.db.execute(select(func.sum(Document.embedding_count)))
        return result.scalar_one() or 0
