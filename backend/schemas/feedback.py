from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class FeedbackRequest(BaseModel):
    message_id: str
    rating: int = Field(..., ge=1, le=5)
    comment: str | None = Field(None, max_length=1000)
    label: str | None = Field(None, pattern="^(helpful|not_helpful|hallucination|irrelevant)$")


class FeedbackResponse(BaseModel):
    id: str
    message_id: str
    rating: int
    comment: str | None
    label: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
