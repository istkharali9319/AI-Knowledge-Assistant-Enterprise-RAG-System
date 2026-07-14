from __future__ import annotations

import time
from typing import Any

from langgraph.graph import END, StateGraph

from agents.nodes.classifier import classify_question
from agents.nodes.critic import critic_node
from agents.nodes.generator import generate_answer
from agents.nodes.retriever_node import retrieve_documents
from agents.state import AgentState
from core.logging import get_logger

logger = get_logger(__name__)


def _route_after_classify(state: AgentState) -> str:
    qtype = state.get("question_type", "RETRIEVAL_NEEDED")
    if qtype == "GENERAL_CONVERSATION":
        return "generate"
    return "retrieve"


def _route_after_critic(state: AgentState) -> str:
    if state.get("needs_more_context") and state.get("retrieval_attempts", 0) < 2:
        return "retrieve"
    return END


def build_rag_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    graph.add_node("classify", classify_question)
    graph.add_node("retrieve", retrieve_documents)
    graph.add_node("generate", generate_answer)
    graph.add_node("critic", critic_node)

    graph.set_entry_point("classify")

    graph.add_conditional_edges(
        "classify",
        _route_after_classify,
        {"generate": "generate", "retrieve": "retrieve"},
    )
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", "critic")
    graph.add_conditional_edges(
        "critic",
        _route_after_critic,
        {"retrieve": "retrieve", END: END},
    )

    return graph.compile()


_graph = None


def get_rag_graph():
    global _graph
    if _graph is None:
        _graph = build_rag_graph()
    return _graph


async def run_rag_agent(
    question: str,
    user_id: str,
    chat_id: str | None = None,
    document_ids: list[str] | None = None,
    filters: dict[str, Any] | None = None,
    namespace: str = "",
    conversation_history: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    """Run the full RAG agent and return a result dict."""
    start = time.perf_counter()

    initial_state: AgentState = {
        "question": question,
        "chat_id": chat_id,
        "user_id": user_id,
        "document_ids": document_ids,
        "filters": filters,
        "namespace": namespace,
        "question_type": "",
        "retrieved_docs": [],
        "reranked_docs": [],
        "retrieval_attempts": 0,
        "answer": "",
        "sources": [],
        "tokens_used": 0,
        "critic_result": {},
        "needs_more_context": False,
        "conversation_history": conversation_history or [],
        "error": None,
        "latency_ms": 0.0,
    }

    graph = get_rag_graph()
    try:
        final_state = await graph.ainvoke(initial_state)
    except Exception as exc:
        logger.exception("rag_agent_error", error=str(exc))
        final_state = {**initial_state, "answer": "I encountered an error. Please try again.", "error": str(exc)}

    elapsed_ms = (time.perf_counter() - start) * 1000
    final_state["latency_ms"] = elapsed_ms

    logger.info(
        "rag_agent_complete",
        latency_ms=round(elapsed_ms, 2),
        tokens=final_state.get("tokens_used", 0),
        sources=len(final_state.get("sources", [])),
    )
    return final_state
