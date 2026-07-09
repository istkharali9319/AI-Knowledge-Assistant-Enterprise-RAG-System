from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class DocumentResponse(BaseModel):
    id: str
    title: str
    filename: str
    file_type: str
    file_size: int
    status: str
    chunk_count: int
    embedding_count: int
    source_url: str | None
    doc_metadata: dict[str, Any] | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DocumentListResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int
    pages: int


class DocumentUploadResponse(BaseModel):
    id: str
    title: str
    filename: str
    status: str
    message: str


class WebURLIngestRequest(BaseModel):
    url: str = Field(..., description="Public URL of the webpage or YouTube video")
    title: str | None = None


class DocumentStatusResponse(BaseModel):
    id: str
    status: str
    chunk_count: int
    embedding_count: int
    error_message: str | None
