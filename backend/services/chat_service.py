from __future__ import annotations

import json
import time
from collections.abc import AsyncGenerator
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from agents.rag_agent import run_rag_agent
from core.config import get_settings
from core.llm import get_llm_client, get_model_name
from core.logging import get_logger
from memory.conversation_memory import load_memory, save_memory
from models.chat import Chat
from models.message import Message
from rag.prompts.templates import TITLE_GENERATION_PROMPT
from repositories.chat_repo import ChatRepository
from schemas.chat import ChatRequest
from services.response_cache import get_cached_answer, set_cached_answer

logger = get_logger(__name__)
settings = get_settings()


class ChatService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = ChatRepository(db)

    async def get_or_create_chat(self, chat_id: str | None, user_id: str) -> Chat:
        if chat_id:
            result = await self.repo.get_with_messages(chat_id, user_id)
            if not result:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
            return result

        chat = Chat(user_id=user_id)
        self.db.add(chat)
        # Commit (not just flush) immediately: stream_chat emits chat_id to the
        # client right away, and the client may fetch this chat from a separate
        # request/connection before the rest of this request's transaction commits.
        await self.db.commit()
        await self.db.refresh(chat)
        return chat

    async def chat(self, request: ChatRequest, user_id: str) -> dict[str, Any]:
        """Non-streaming chat response."""
        start = time.perf_counter()
        chat = await self.get_or_create_chat(request.chat_id, user_id)
        history = await load_memory(chat.id)

        # Only cache/reuse answers for standalone questions (no prior turns in
        # this chat) — a cached answer has no notion of conversation context,
        # so serving it into a follow-up could be wrong.
        metadata_filter = request.filters.to_metadata_filter() if request.filters else None
        cached = (
            None
            if history
            else await get_cached_answer(user_id, request.document_ids, request.message, metadata_filter)
        )

        if cached:
            logger.info("chat_cache_hit", chat_id=chat.id)
            result = {
                "answer": cached["answer"],
                "sources": cached["sources"],
                "tokens_used": cached.get("tokens_used", 0),
            }
        else:
            result = await run_rag_agent(
                question=request.message,
                user_id=user_id,
                chat_id=chat.id,
                document_ids=request.document_ids,
                filters=metadata_filter,
                namespace=user_id,
                conversation_history=history,
            )
            if not history and not result.get("error"):
                await set_cached_answer(
                    user_id, request.document_ids, request.message,
                    result["answer"], result["sources"], result["tokens_used"],
                    filters=metadata_filter,
                )

        # Persist messages
        user_msg = Message(
            chat_id=chat.id, role="user", content=request.message, tokens_used=0
        )
        assistant_msg = Message(
            chat_id=chat.id,
            role="assistant",
            content=result["answer"],
            sources=result["sources"],
            tokens_used=result["tokens_used"],
            latency_ms=(time.perf_counter() - start) * 1000,
            model_used=get_model_name(),
        )
        self.db.add(user_msg)
        self.db.add(assistant_msg)

        # Update memory
        await save_memory(chat.id, "user", request.message)
        await save_memory(chat.id, "assistant", result["answer"])

        # Auto-generate title after first message
        if not chat.title or chat.title == "New Chat":
            chat.title = await self._generate_title(request.message)

        return {
            "chat_id": chat.id,
            "message_id": assistant_msg.id,
            "answer": result["answer"],
            "sources": result["sources"],
            "tokens_used": result["tokens_used"],
        }

    async def stream_chat(
        self, request: ChatRequest, user_id: str
    ) -> AsyncGenerator[str, None]:
        """Streaming SSE chat response."""
        chat = await self.get_or_create_chat(request.chat_id, user_id)
        history = await load_memory(chat.id)

        # First yield chat_id so the client knows which chat to subscribe to
        yield f"data: {json.dumps({'type': 'chat_id', 'chat_id': chat.id})}\n\n"

        # Cache fast path: only for standalone questions (no prior turns in this
        # chat), same reasoning as the non-streaming chat() method above.
        metadata_filter = request.filters.to_metadata_filter() if request.filters else None
        cached = (
            None
            if history
            else await get_cached_answer(user_id, request.document_ids, request.message, metadata_filter)
        )
        if cached:
            logger.info("chat_cache_hit", chat_id=chat.id)
            import re as _re

            sources = cached.get("sources", [])
            full_answer = cached.get("answer", "")
            if sources:
                yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"
            for piece in _re.findall(r"\S+\s*", full_answer):
                yield f"data: {json.dumps({'type': 'token', 'content': piece})}\n\n"

            user_msg = Message(chat_id=chat.id, role="user", content=request.message, tokens_used=0)
            assistant_msg = Message(
                chat_id=chat.id,
                role="assistant",
                content=full_answer,
                sources=sources,
                tokens_used=cached.get("tokens_used", 0),
                model_used=get_model_name(),
            )
            self.db.add(user_msg)
            self.db.add(assistant_msg)
            await self.db.flush()

            await save_memory(chat.id, "user", request.message)
            await save_memory(chat.id, "assistant", full_answer)

            if not chat.title or chat.title == "New Chat":
                chat.title = await self._generate_title(request.message)

            yield f"data: {json.dumps({'type': 'done', 'message_id': assistant_msg.id, 'chat_id': chat.id})}\n\n"
            return

        # Run retrieval synchronously before streaming generation
        from agents.nodes.classifier import classify_question
        from agents.nodes.retriever_node import retrieve_documents
        from agents.state import AgentState

        state: AgentState = {
            "question": request.message,
            "chat_id": chat.id,
            "user_id": user_id,
            "document_ids": request.document_ids,
            "filters": metadata_filter,
            "namespace": user_id,
            "question_type": "",
            "retrieved_docs": [],
            "reranked_docs": [],
            "retrieval_attempts": 0,
            "answer": "",
            "sources": [],
            "tokens_used": 0,
            "critic_result": {},
            "needs_more_context": False,
            "conversation_history": history,
            "error": None,
            "latency_ms": 0.0,
        }
        state = await classify_question(state)
        if state["question_type"] in ("RETRIEVAL_NEEDED", "FOLLOW_UP", "CLARIFICATION"):
            state = await retrieve_documents(state)

        # Emit sources before streaming tokens
        from agents.nodes.generator import _format_context
        from core.config import get_settings
        from datetime import UTC, datetime
        from rag.prompts.templates import RAG_SYSTEM_PROMPT, RAG_USER_PROMPT

        docs = state.get("reranked_docs") or state.get("retrieved_docs", [])
        context, sources = _format_context(docs)

        if sources:
            yield f"data: {json.dumps({'type': 'sources', 'sources': sources})}\n\n"

        messages = [
            {
                "role": "system",
                "content": RAG_SYSTEM_PROMPT.format(current_date=datetime.now(UTC).strftime("%Y-%m-%d")),
            }
        ]
        for turn in history[-6:]:
            messages.append(turn)
        messages.append({
            "role": "user",
            "content": RAG_USER_PROMPT.format(context=context, question=request.message),
        })

        client = get_llm_client()
        full_answer = ""
        total_tokens = 0

        # Use streaming create (works with both OpenAI and Ollama)
        stream = await client.chat.completions.create(
            model=get_model_name(),
            messages=messages,
            temperature=settings.openai.temperature,
            max_tokens=settings.openai.max_tokens,
            stream=True,
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content if chunk.choices else None
            if delta:
                full_answer += delta
                yield f"data: {json.dumps({'type': 'token', 'content': delta})}\n\n"

        if not history and full_answer:
            await set_cached_answer(
                user_id, request.document_ids, request.message, full_answer, sources, total_tokens,
                filters=metadata_filter,
            )

        # Persist
        user_msg = Message(chat_id=chat.id, role="user", content=request.message, tokens_used=0)
        assistant_msg = Message(
            chat_id=chat.id,
            role="assistant",
            content=full_answer,
            sources=sources,
            tokens_used=total_tokens,
            model_used=get_model_name(),
        )
        self.db.add(user_msg)
        self.db.add(assistant_msg)
        await self.db.flush()

        await save_memory(chat.id, "user", request.message)
        await save_memory(chat.id, "assistant", full_answer)

        if not chat.title or chat.title == "New Chat":
            chat.title = await self._generate_title(request.message)

        yield f"data: {json.dumps({'type': 'done', 'message_id': assistant_msg.id, 'chat_id': chat.id})}\n\n"

    async def _generate_title(self, question: str) -> str:
        try:
            client = get_llm_client()
            response = await client.chat.completions.create(
                model=get_model_name(),
                messages=[
                    {"role": "user", "content": TITLE_GENERATION_PROMPT.format(question=question)}
                ],
                temperature=0.5,
                max_tokens=30,
            )
            return response.choices[0].message.content.strip()[:100]
        except Exception:
            return question[:60]

    async def list_chats(self, user_id: str, page: int = 1, page_size: int = 20):
        skip = (page - 1) * page_size
        return await self.repo.get_by_user(user_id, skip=skip, limit=page_size)

    async def get_chat(self, chat_id: str, user_id: str) -> Chat:
        chat = await self.repo.get_with_messages(chat_id, user_id)
        if not chat:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
        return chat

    async def delete_chat(self, chat_id: str, user_id: str) -> None:
        chat = await self.repo.get_with_messages(chat_id, user_id)
        if not chat:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Chat not found")
        await self.repo.delete(chat)
