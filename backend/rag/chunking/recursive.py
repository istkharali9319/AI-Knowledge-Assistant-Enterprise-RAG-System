from __future__ import annotations

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_core.documents import Document

from core.config import get_settings

settings = get_settings()


def recursive_chunk(text: str, metadata: dict | None = None) -> list[Document]:
    """Split text using recursive character splitter — best general-purpose strategy."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.rag.chunk_size,
        chunk_overlap=settings.rag.chunk_overlap,
        separators=["\n\n", "\n", ". ", " ", ""],
        length_function=len,
    )
    chunks = splitter.create_documents([text], metadatas=[metadata or {}])
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = i
    return chunks
