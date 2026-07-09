from __future__ import annotations

from abc import ABC, abstractmethod


class BaseEmbeddingProvider(ABC):
    """Abstract interface all embedding providers must implement."""

    @abstractmethod
    async def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Return one embedding vector per text."""

    @abstractmethod
    async def embed_query(self, text: str) -> list[float]:
        """Return a single embedding vector for a query string."""

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Embedding vector size."""
