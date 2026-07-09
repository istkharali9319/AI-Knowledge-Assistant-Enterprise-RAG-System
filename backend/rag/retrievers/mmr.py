from __future__ import annotations

import numpy as np
from typing import Any

from rag.embeddings import get_embedding_provider
from rag.retrievers.base import BaseRetriever
from utils.vector_store import get_vector_store


class MMRRetriever(BaseRetriever):
    """
    Maximal Marginal Relevance retrieval — balances relevance and diversity.
    Fetches fetch_k candidates then selects top_k using MMR scoring.
    """

    def __init__(self, lambda_mult: float = 0.5, fetch_k: int = 20) -> None:
        self.lambda_mult = lambda_mult  # 0 = max diversity, 1 = max relevance
        self.fetch_k = fetch_k

    async def retrieve(
        self,
        query: str,
        top_k: int = 5,
        namespace: str = "",
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        provider = get_embedding_provider()
        query_vec = np.array(await provider.embed_query(query))
        store = get_vector_store()

        # Fetch more candidates than needed
        candidates = await store.query(
            vector=query_vec.tolist(),
            top_k=self.fetch_k,
            namespace=namespace,
            filter=filter,
            include_metadata=True,
        )
        if not candidates:
            return []

        selected: list[dict[str, Any]] = []
        remaining = list(candidates)

        while len(selected) < top_k and remaining:
            if not selected:
                best = max(remaining, key=lambda x: x["score"])
            else:
                selected_ids = {s["id"] for s in selected}
                # MMR: maximise λ*relevance - (1-λ)*max_similarity_to_selected
                scores = []
                for candidate in remaining:
                    relevance = candidate["score"]
                    sim_to_selected = max(
                        self._cosine_sim(
                            np.array(candidate.get("values", [0])),
                            np.array(s.get("values", [0])),
                        )
                        for s in selected
                    )
                    mmr_score = self.lambda_mult * relevance - (1 - self.lambda_mult) * sim_to_selected
                    scores.append((candidate, mmr_score))
                best = max(scores, key=lambda x: x[1])[0]

            selected.append(best)
            remaining = [r for r in remaining if r["id"] != best["id"]]

        return selected

    @staticmethod
    def _cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
        if a.shape != b.shape or np.linalg.norm(a) == 0 or np.linalg.norm(b) == 0:
            return 0.0
        return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b)))
