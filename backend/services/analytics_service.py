from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from repositories.chat_repo import ChatRepository
from repositories.document_repo import DocumentRepository
from repositories.feedback_repo import FeedbackRepository
from repositories.user_repo import UserRepository
from schemas.analytics import AnalyticsResponse, DashboardStats


class AnalyticsService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_dashboard(self) -> AnalyticsResponse:
        user_repo = UserRepository(self.db)
        doc_repo = DocumentRepository(self.db)
        chat_repo = ChatRepository(self.db)
        feedback_repo = FeedbackRepository(self.db)

        total_users = await user_repo.count()
        total_docs = await doc_repo.count()
        total_chats = await chat_repo.total_chats()
        total_messages = await chat_repo.total_messages()
        total_embeddings = await doc_repo.total_embeddings()
        avg_rating = await feedback_repo.average_rating()
        total_tokens = await chat_repo.total_tokens()
        docs_by_status = await doc_repo.count_by_status()
        avg_latency = await chat_repo.avg_latency()

        stats = DashboardStats(
            total_users=total_users,
            total_documents=total_docs,
            total_chats=total_chats,
            total_messages=total_messages,
            total_embeddings=total_embeddings,
            avg_rating=round(avg_rating, 2),
            total_tokens_used=total_tokens,
            documents_by_status=docs_by_status,
        )

        return AnalyticsResponse(
            stats=stats,
            daily_usage=[],
            top_documents=[],
            avg_latency_ms=round(avg_latency, 2),
            error_rate=0.0,
        )
