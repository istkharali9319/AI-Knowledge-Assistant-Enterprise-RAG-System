from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=10000)
    chat_id: str | None = None
    document_ids: list[str] | None = None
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
