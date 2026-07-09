from __future__ import annotations

from typing import Any

import cohere

from core.config import get_settings
from core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class CohereReranker:
    """Cohere rerank-english-v3.0 — cross-encoder reranking."""

    def __init__(self, model: str = "rerank-english-v3.0", top_n: int = 5) -> None:
        self._client = cohere.Client(api_key=settings.rag.cohere_api_key)
        self._model = model
        self._top_n = top_n

    def rerank(
        self, query: str, results: list[dict[str, Any]], top_n: int | None = None
    ) -> list[dict[str, Any]]:
        if not results:
            return []

        documents = [r["metadata"].get("text", "") for r in results]
        response = self._client.rerank(
            model=self._model,
            query=query,
            documents=documents,
            top_n=top_n or self._top_n,
        )

        reranked = []
        for hit in response.results:
            original = results[hit.index]
            original["rerank_score"] = hit.relevance_score
            reranked.append(original)

        logger.debug("cohere_rerank_complete", input=len(results), output=len(reranked))
        return reranked
