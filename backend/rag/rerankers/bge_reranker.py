from __future__ import annotations

import asyncio
from functools import lru_cache
from typing import Any

from core.logging import get_logger

logger = get_logger(__name__)


@lru_cache(maxsize=1)
def _load_bge_reranker(model_name: str):
    from sentence_transformers import CrossEncoder
    return CrossEncoder(model_name)


class BGEReranker:
    """BAAI/bge-reranker-base — free local cross-encoder reranker."""

    def __init__(self, model_name: str = "BAAI/bge-reranker-base", top_n: int = 5) -> None:
        self._model_name = model_name
        self._top_n = top_n

    async def rerank(
        self, query: str, results: list[dict[str, Any]], top_n: int | None = None
    ) -> list[dict[str, Any]]:
        if not results:
            return []

        model = _load_bge_reranker(self._model_name)
        pairs = [(query, r["metadata"].get("text", "")) for r in results]

        loop = asyncio.get_event_loop()
        scores = await loop.run_in_executor(None, lambda: model.predict(pairs).tolist())

        for result, score in zip(results, scores):
            result["rerank_score"] = float(score)

        reranked = sorted(results, key=lambda x: x.get("rerank_score", 0), reverse=True)
        return reranked[: top_n or self._top_n]
