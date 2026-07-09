from __future__ import annotations

import asyncio
from functools import lru_cache

from core.logging import get_logger
from rag.embeddings.base import BaseEmbeddingProvider

logger = get_logger(__name__)


@lru_cache(maxsize=1)
def _load_model(model_name: str):
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(model_name)


class BGEEmbeddingProvider(BaseEmbeddingProvider):
    """BAAI/bge-small-en-v1.5 — free, runs locally, 384-dim."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        self._model_name = model_name
        self._dim = 384

    def _get_model(self):
        return _load_model(self._model_name)

    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        loop = asyncio.get_event_loop()
        model = self._get_model()
        embeddings = await loop.run_in_executor(
            None, lambda: model.encode(texts, normalize_embeddings=True).tolist()
        )
        return embeddings

    async def embed_query(self, text: str) -> list[float]:
        # BGE requires a specific instruction prefix for queries
        query_text = f"Represent this sentence for searching relevant passages: {text}"
        results = await self.embed_documents([query_text])
        return results[0]

    @property
    def dimension(self) -> int:
        return self._dim
