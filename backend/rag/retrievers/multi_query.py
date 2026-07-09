from __future__ import annotations

from typing import Any

from core.config import get_settings
from core.llm import get_llm_client, get_model_name
from core.logging import get_logger
from rag.embeddings import get_embedding_provider
from rag.retrievers.base import BaseRetriever
from utils.vector_store import get_vector_store

logger = get_logger(__name__)
settings = get_settings()


class MultiQueryRetriever(BaseRetriever):
    """
    Generates N alternative phrasings of the query using the LLM, then retrieves
    for each and deduplicates results. Improves recall significantly.
    """

    def __init__(self, num_queries: int = 3) -> None:
        self.num_queries = num_queries

    async def _generate_queries(self, original: str) -> list[str]:
        system = (
            "You are an AI assistant helping with document retrieval. "
            "Generate alternative phrasings of the user's question to improve search recall. "
            f"Return exactly {self.num_queries} alternatives, one per line, no numbering."
        )
        response = await get_llm_client().chat.completions.create(
            model=get_model_name(),
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": f"Original question: {original}"},
            ],
            temperature=0.7,
            max_tokens=300,
        )
        alternatives = response.choices[0].message.content.strip().split("\n")
        queries = [original] + [q.strip() for q in alternatives if q.strip()]
        return queries[: self.num_queries + 1]

    async def retrieve(
        self,
        query: str,
        top_k: int = 5,
        namespace: str = "",
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        queries = await self._generate_queries(query)
        provider = get_embedding_provider()
        store = get_vector_store()

        seen_ids: set[str] = set()
        all_results: list[dict[str, Any]] = []

        for q in queries:
            vec = await provider.embed_query(q)
            results = await store.query(vector=vec, top_k=top_k, namespace=namespace, filter=filter)
            for r in results:
                if r["id"] not in seen_ids:
                    seen_ids.add(r["id"])
                    all_results.append(r)

        # Re-rank by score and return top_k
        all_results.sort(key=lambda x: x["score"], reverse=True)
        return all_results[:top_k]
