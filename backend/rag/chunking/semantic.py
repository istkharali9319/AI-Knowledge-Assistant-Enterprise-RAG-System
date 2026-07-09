from __future__ import annotations

from langchain_core.documents import Document
from langchain_experimental.text_splitter import SemanticChunker

from rag.embeddings import get_embedding_provider


async def semantic_chunk(text: str, metadata: dict | None = None) -> list[Document]:
    """
    Semantic chunking: splits on embedding similarity breakpoints.
    Produces more coherent chunks than character-based splitting.
    """
    provider = get_embedding_provider()

    # SemanticChunker needs a LangChain-compatible embeddings object
    from langchain_openai import OpenAIEmbeddings
    from core.config import get_settings
    settings = get_settings()
    lc_embeddings = OpenAIEmbeddings(
        model=settings.openai.embedding_model,
        api_key=settings.openai.api_key,
    )

    chunker = SemanticChunker(
        embeddings=lc_embeddings,
        breakpoint_threshold_type="percentile",
        breakpoint_threshold_amount=95,
    )
    chunks = chunker.create_documents([text], metadatas=[metadata or {}])
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_index"] = i
    return chunks
