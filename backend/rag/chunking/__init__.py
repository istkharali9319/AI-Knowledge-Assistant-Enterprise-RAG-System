from __future__ import annotations

from langchain_core.documents import Document

from core.config import get_settings


async def chunk_text(text: str, metadata: dict | None = None) -> list[Document]:
    """Route to the configured chunking strategy."""
    settings = get_settings()
    match settings.rag.chunking_strategy:
        case "recursive":
            from rag.chunking.recursive import recursive_chunk
            return recursive_chunk(text, metadata)
        case "token":
            from rag.chunking.token_based import token_chunk
            return token_chunk(text, metadata)
        case "semantic":
            from rag.chunking.semantic import semantic_chunk
            return await semantic_chunk(text, metadata)
        case _:
            from rag.chunking.recursive import recursive_chunk
            return recursive_chunk(text, metadata)
