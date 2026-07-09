from __future__ import annotations

from core.config import get_settings
from rag.embeddings.base import BaseEmbeddingProvider

_provider: BaseEmbeddingProvider | None = None


def get_embedding_provider() -> BaseEmbeddingProvider:
    global _provider
    if _provider is None:
        settings = get_settings()
        match settings.rag.embedding_provider:
            case "openai":
                from rag.embeddings.openai_embeddings import OpenAIEmbeddingProvider
                _provider = OpenAIEmbeddingProvider()
            case "bge" | "sentence-transformers":
                from rag.embeddings.bge_embeddings import BGEEmbeddingProvider
                _provider = BGEEmbeddingProvider()
            case _:
                from rag.embeddings.openai_embeddings import OpenAIEmbeddingProvider
                _provider = OpenAIEmbeddingProvider()
    return _provider
