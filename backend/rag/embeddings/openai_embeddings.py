from __future__ import annotations

from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from core.config import get_settings
from core.logging import get_logger
from rag.embeddings.base import BaseEmbeddingProvider

logger = get_logger(__name__)
settings = get_settings()


class OpenAIEmbeddingProvider(BaseEmbeddingProvider):
    """OpenAI text-embedding-3-small / text-embedding-3-large provider."""

    def __init__(self, model: str | None = None) -> None:
        self._model = model or settings.openai.embedding_model
        self._client = AsyncOpenAI(api_key=settings.openai.api_key)
        self._dim = 1536 if "small" in self._model else 3072

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        # OpenAI recommends replacing newlines
        cleaned = [t.replace("\n", " ") for t in texts]
        response = await self._client.embeddings.create(model=self._model, input=cleaned)
        logger.debug("openai_embed_documents", count=len(texts), model=self._model)
        return [item.embedding for item in response.data]

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def embed_query(self, text: str) -> list[float]:
        cleaned = text.replace("\n", " ")
        response = await self._client.embeddings.create(model=self._model, input=[cleaned])
        return response.data[0].embedding

    @property
    def dimension(self) -> int:
        return self._dim
