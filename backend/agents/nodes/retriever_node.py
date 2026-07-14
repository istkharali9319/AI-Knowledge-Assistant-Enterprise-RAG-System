from __future__ import annotations

from agents.state import AgentState
from core.config import get_settings
from core.logging import get_logger
from rag.rerankers import rerank
from rag.retrievers.multi_query import MultiQueryRetriever
from rag.retrievers.similarity import SimilarityRetriever

logger = get_logger(__name__)
settings = get_settings()


async def retrieve_documents(state: AgentState) -> AgentState:
    """Retrieve relevant documents and rerank them."""
    filter_dict: dict | None = None
    if state.get("document_ids"):
        filter_dict = {"document_id": {"$in": state["document_ids"]}}
    if state.get("filters"):
        filter_dict = {**(filter_dict or {}), **state["filters"]}

    # Use MultiQuery on first attempt, Similarity on retry
    if state.get("retrieval_attempts", 0) == 0:
        retriever = MultiQueryRetriever(num_queries=3)
    else:
        retriever = SimilarityRetriever()

    results = await retriever.retrieve(
        query=state["question"],
        top_k=settings.rag.retrieval_top_k * 2,  # fetch more for reranking
        namespace=state.get("namespace", ""),
        filter=filter_dict,
    )

    reranked = await rerank(
        query=state["question"],
        results=results,
        top_n=settings.rag.retrieval_top_k,
    )

    logger.debug(
        "retrieval_complete",
        raw=len(results),
        reranked=len(reranked),
        attempt=state.get("retrieval_attempts", 0),
    )

    return {
        **state,
        "retrieved_docs": results,
        "reranked_docs": reranked,
        "retrieval_attempts": state.get("retrieval_attempts", 0) + 1,
    }
