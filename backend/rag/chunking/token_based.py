from __future__ import annotations

from langchain.text_splitter import TokenTextSplitter
from langchain_core.documents import Document

from core.config import get_settings

settings = get_settings()


def token_chunk(text: str, metadata: dict | None = None) -> list[Document]:
    """Split text by token count — precise control for LLM context windows."""
    splitter = TokenTextSplitter(
        chunk_size=settings.rag.chunk_size,
        chunk_overlap=settings.rag.chunk_overlap,
    )
    chunks = splitter.create_documents([text], metadatas=[metadata or {}])
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = i
    return chunks
