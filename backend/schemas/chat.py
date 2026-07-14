from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ChatFilters(BaseModel):
    """Metadata filters applied to retrieval, matched against chunk_metadata
    set at ingestion time (see services/document_processing.py)."""

    content_types: list[Literal["text", "image", "table"]] | None = None
    file_types: list[str] | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None

    def to_metadata_filter(self) -> dict[str, Any] | None:
        """Translate to the Pinecone-style filter dict consumed by
        rag/retrievers and utils/vector_store._apply_filter."""
        result: dict[str, Any] = {}
        if self.content_types:
            result["type"] = {"$in": self.content_types}
        if self.file_types:
            result["file_type"] = {"$in": self.file_types}
        if self.date_from or self.date_to:
            date_filter: dict[str, datetime] = {}
            if self.date_from:
                date_filter["$gte"] = self.date_from
            if self.date_to:
                date_filter["$lte"] = self.date_to
            result["created_at"] = date_filter
        return result or None


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)
    chat_id: str | None = None
    document_ids: list[str] | None = None
    filters: ChatFilters | None = None
    stream: bool = True


class SourceDocument(BaseModel):
    document_id: str
    document_title: str
    chunk_text: str
    score: float
    page: int | None = None
    source_url: str | None = None


class MessageResponse(BaseModel):
    id: str
    role: str
    content: str
    sources: list[dict[str, Any]] | None
    tokens_used: int
    latency_ms: float
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    message_count: int | None = None

    model_config = {"from_attributes": True}


class ChatDetailResponse(BaseModel):
    id: str
    title: str
    messages: list[MessageResponse]
    created_at: datetime

    model_config = {"from_attributes": True}


class ChatListResponse(BaseModel):
    items: list[ChatResponse]
    total: int


class StreamChunk(BaseModel):
    type: str  # token | sources | done | error
    content: str | None = None
    sources: list[SourceDocument] | None = None
    chat_id: str | None = None
    message_id: str | None = None
