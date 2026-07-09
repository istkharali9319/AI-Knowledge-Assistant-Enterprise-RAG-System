from __future__ import annotations

from typing import Any

from core.config import get_settings


async def rerank(
    query: str, results: list[dict[str, Any]], top_n: int = 5
) -> list[dict[str, Any]]:
    """Route to configured reranker or return as-is if disabled."""
    settings = get_settings()
    if not settings.rag.reranking_enabled:
        return results[:top_n]

    match settings.rag.reranker_provider:
        case "cohere":
            from rag.rerankers.cohere_reranker import CohereReranker
            return CohereReranker(top_n=top_n).rerank(query, results)
        case "bge":
            from rag.rerankers.bge_reranker import BGEReranker
            return await BGEReranker(top_n=top_n).rerank(query, results)
        case _:
            return results[:top_n]
