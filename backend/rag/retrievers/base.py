from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class BaseRetriever(ABC):
    @abstractmethod
    async def retrieve(
        self,
        query: str,
        top_k: int = 5,
        namespace: str = "",
        filter: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Return ranked list of retrieved chunks with metadata and scores."""
