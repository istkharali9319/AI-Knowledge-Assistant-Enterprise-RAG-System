from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.user import User
from schemas.chat import ChatDetailResponse, ChatListResponse, ChatRequest, ChatResponse
from services.auth_service import get_current_user
from services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["Chat"])


@router.post("", response_model=dict)
async def chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Send a message. If request.stream=True returns SSE stream.
    Otherwise returns a JSON response.
    """
    svc = ChatService(db)
    if request.stream:
        return StreamingResponse(
            svc.stream_chat(request, current_user.id),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
    return await svc.chat(request, current_user.id)


@router.get("/history", response_model=ChatListResponse)
async def list_chats(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return paginated list of the user's chat sessions."""
    svc = ChatService(db)
    chats, total = await svc.list_chats(current_user.id, page=page, page_size=page_size)
    return ChatListResponse(
        items=[ChatResponse.model_validate(c) for c in chats],
        total=total,
    )


@router.get("/{chat_id}", response_model=ChatDetailResponse)
async def get_chat(
    chat_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Return a full chat with all messages."""
    chat = await ChatService(db).get_chat(chat_id, current_user.id)
    return ChatDetailResponse.model_validate(chat)


@router.delete("/{chat_id}", status_code=204)
async def delete_chat(
    chat_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await ChatService(db).delete_chat(chat_id, current_user.id)
