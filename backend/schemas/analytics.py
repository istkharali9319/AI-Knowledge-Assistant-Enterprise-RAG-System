from __future__ import annotations

from pydantic import BaseModel


class DashboardStats(BaseModel):
    total_users: int
    total_documents: int
    total_chats: int
    total_messages: int
    total_embeddings: int
    avg_rating: float
    total_tokens_used: int
    documents_by_status: dict[str, int]


class UsageMetrics(BaseModel):
    date: str
    messages: int
    tokens: int
    chats: int


class TopDocument(BaseModel):
    id: str
    title: str
    query_count: int


class AnalyticsResponse(BaseModel):
    stats: DashboardStats
    daily_usage: list[UsageMetrics]
    top_documents: list[TopDocument]
    avg_latency_ms: float
    error_rate: float
