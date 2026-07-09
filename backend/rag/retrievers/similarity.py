from __future__ import annotations

from typing import Any

from rag.embeddings import get_embedding_provider
from rag.retrievers.base import BaseRetriever
from utils.vector_store import get_vector_store


class SimilarityRetriever(BaseRetriever):
    """Standard cosine similarity retrieval via pgvector."""

    async def retrieve(
        self,
        query: str,
        top_k: int = 5,
        namespace: str = "",
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        provider = get_embedding_provider()
        query_vector = await provider.embed_query(query)
        store = get_vector_store()
        return await store.query(vector=query_vector, top_k=top_k, namespace=namespace, filter=filter)
