from __future__ import annotations

import pytest

from rag.retrievers.mmr import MMRRetriever
from rag.retrievers.multi_query import MultiQueryRetriever
from rag.retrievers.similarity import SimilarityRetriever
from tests.conftest import FakeLLMClient


class FakeVectorStore:
    def __init__(self, results=None, results_by_call=None):
        self._results = results or []
        self._results_by_call = results_by_call  # optional: list consumed per call
        self.calls = []

    async def query(self, vector, top_k=5, namespace="", filter=None, include_metadata=True):
        self.calls.append({"vector": vector, "top_k": top_k, "namespace": namespace, "filter": filter})
        if self._results_by_call is not None:
            return self._results_by_call[len(self.calls) - 1]
        return self._results


@pytest.mark.asyncio
async def test_similarity_retriever_delegates_to_vector_store(monkeypatch, fake_embeddings):
    fake_store = FakeVectorStore(results=[{"id": "a", "score": 0.9, "metadata": {}, "values": []}])
    monkeypatch.setattr("rag.retrievers.similarity.get_vector_store", lambda: fake_store)

    results = await SimilarityRetriever().retrieve("What is Python?", top_k=3, namespace="user-1")

    assert results == fake_store._results
    assert fake_store.calls[0]["top_k"] == 3
    assert fake_store.calls[0]["namespace"] == "user-1"


@pytest.mark.asyncio
async def test_multi_query_retriever_dedupes_across_phrasings(monkeypatch, fake_embeddings):
    # Query generation returns two extra phrasings on top of the original.
    monkeypatch.setattr(
        "rag.retrievers.multi_query.get_llm_client",
        lambda: FakeLLMClient(title="Alt phrasing one\nAlt phrasing two"),
    )
    # Each of the 3 queries (original + 2 alts) hits the store; "a" repeats across calls.
    fake_store = FakeVectorStore(
        results_by_call=[
            [{"id": "a", "score": 0.9, "metadata": {}, "values": []}],
            [{"id": "a", "score": 0.9, "metadata": {}, "values": []}],
            [{"id": "b", "score": 0.5, "metadata": {}, "values": []}],
        ]
    )
    monkeypatch.setattr("rag.retrievers.multi_query.get_vector_store", lambda: fake_store)

    results = await MultiQueryRetriever(num_queries=2).retrieve("What is Python?", top_k=5)

    ids = [r["id"] for r in results]
    assert ids == ["a", "b"]  # deduped, sorted by score desc
    assert len(fake_store.calls) == 3  # ran once per generated query


@pytest.mark.asyncio
async def test_multi_query_retriever_respects_top_k(monkeypatch, fake_embeddings):
    monkeypatch.setattr(
        "rag.retrievers.multi_query.get_llm_client",
        lambda: FakeLLMClient(title=""),
    )
    fake_store = FakeVectorStore(
        results=[{"id": str(i), "score": 1.0 - i * 0.1, "metadata": {}, "values": []} for i in range(5)]
    )
    monkeypatch.setattr("rag.retrievers.multi_query.get_vector_store", lambda: fake_store)

    results = await MultiQueryRetriever(num_queries=0).retrieve("q", top_k=2)
    assert len(results) == 2


@pytest.mark.asyncio
async def test_mmr_retriever_prefers_diverse_candidates(monkeypatch, fake_embeddings):
    # Two near-duplicate high-scoring vectors plus one distinct, lower-scoring vector.
    candidates = [
        {"id": "dup-1", "score": 0.95, "metadata": {}, "values": [1.0, 0.0, 0.0]},
        {"id": "dup-2", "score": 0.94, "metadata": {}, "values": [1.0, 0.0, 0.0]},
        {"id": "distinct", "score": 0.80, "metadata": {}, "values": [0.0, 1.0, 0.0]},
    ]
    fake_store = FakeVectorStore(results=candidates)
    monkeypatch.setattr("rag.retrievers.mmr.get_vector_store", lambda: fake_store)

    # lambda_mult=0.5 balances relevance and diversity, so the near-duplicate
    # should lose out to the distinct vector for the second pick.
    results = await MMRRetriever(lambda_mult=0.5, fetch_k=3).retrieve("q", top_k=2)

    ids = [r["id"] for r in results]
    assert ids[0] == "dup-1"  # highest relevance picked first
    assert "distinct" in ids  # diversity term keeps the near-duplicate out of 2nd pick


@pytest.mark.asyncio
async def test_mmr_retriever_returns_empty_for_no_candidates(monkeypatch, fake_embeddings):
    fake_store = FakeVectorStore(results=[])
    monkeypatch.setattr("rag.retrievers.mmr.get_vector_store", lambda: fake_store)

    results = await MMRRetriever().retrieve("q", top_k=5)
    assert results == []
