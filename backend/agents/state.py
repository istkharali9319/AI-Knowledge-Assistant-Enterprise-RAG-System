from __future__ import annotations

from typing import Any, TypedDict


class AgentState(TypedDict):
    """Shared state flowing through the LangGraph RAG agent graph."""

    # Input
    question: str
    chat_id: str | None
    user_id: str
    document_ids: list[str] | None
    filters: dict[str, Any] | None
    namespace: str

    # Classification
    question_type: str  # RETRIEVAL_NEEDED | GENERAL_CONVERSATION | CLARIFICATION | FOLLOW_UP

    # Retrieval
    retrieved_docs: list[dict[str, Any]]
    reranked_docs: list[dict[str, Any]]
    retrieval_attempts: int

    # Generation
    answer: str
    sources: list[dict[str, Any]]
    tokens_used: int

    # Critic
    critic_result: dict[str, bool]
    needs_more_context: bool

    # History (for memory)
    conversation_history: list[dict[str, str]]

    # Meta
    error: str | None
    latency_ms: float
