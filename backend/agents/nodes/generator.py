from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from agents.state import AgentState
from core.config import get_settings
from core.llm import get_llm_client, get_model_name
from core.logging import get_logger
from rag.prompts.templates import RAG_SYSTEM_PROMPT, RAG_USER_PROMPT

logger = get_logger(__name__)
settings = get_settings()


def _format_context(docs: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Format retrieved docs into context string and source list."""
    context_parts = []
    sources = []

    for i, doc in enumerate(docs, 1):
        meta = doc.get("metadata", {})
        text = meta.get("text", "")
        title = meta.get("document_title", "Unknown")
        doc_id = meta.get("document_id", "")

        context_parts.append(f"[Doc {i}] {title}\n{text}")
        sources.append({
            "doc_num": i,
            "document_id": doc_id,
            "document_title": title,
            "chunk_text": text[:300],
            "score": doc.get("rerank_score", doc.get("score", 0)),
            "page": meta.get("page"),
            "source_url": meta.get("source_url"),
        })

    return "\n\n---\n\n".join(context_parts), sources


async def generate_answer(state: AgentState) -> AgentState:
    """Generate a grounded answer from retrieved documents."""
    client = get_llm_client()
    docs = state.get("reranked_docs") or state.get("retrieved_docs", [])

    if not docs and state.get("question_type") == "GENERAL_CONVERSATION":
        return {
            **state,
            "answer": "Hello! I can help you find information from your uploaded documents. What would you like to know?",
            "sources": [],
            "tokens_used": 0,
        }

    context, sources = _format_context(docs)

    messages: list[dict[str, str]] = [
        {
            "role": "system",
            "content": RAG_SYSTEM_PROMPT.format(current_date=datetime.now(UTC).strftime("%Y-%m-%d")),
        }
    ]

    # Inject conversation history for context
    for turn in (state.get("conversation_history") or [])[-6:]:
        messages.append(turn)

    messages.append({
        "role": "user",
        "content": RAG_USER_PROMPT.format(context=context, question=state["question"]),
    })

    response = await client.chat.completions.create(
        model=get_model_name(),
        messages=messages,
        temperature=settings.openai.temperature,
        max_tokens=settings.openai.max_tokens,
    )

    answer = response.choices[0].message.content or ""
    tokens = response.usage.total_tokens if response.usage else 0

    logger.info("answer_generated", tokens=tokens, sources=len(sources))
    return {**state, "answer": answer, "sources": sources, "tokens_used": tokens}
