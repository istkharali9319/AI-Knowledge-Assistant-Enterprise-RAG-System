"""
Document ingestion pipeline: parse -> chunk -> embed -> store.

Extracted from DocumentService so the same logic can run either inline
(tests) or inside a Celery worker process (production) — see
services/document_service.py (enqueue_document_processing) and
tasks/document_tasks.py.

process_document() owns the transaction on the session it's given (commits
on every branch, including failure) but never closes it; the caller decides
the session's lifetime.
"""

from __future__ import annotations

import io
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from core.logging import get_logger
from models.embedding_metadata import EmbeddingMetadata
from rag.chunking import chunk_text
from rag.embeddings import get_embedding_provider
from repositories.document_repo import DocumentRepository
from utils.token_counter import count_tokens

logger = get_logger(__name__)


async def parse_document(content: bytes, file_type: str, filename: str) -> str:
    """Extract text from raw file bytes."""
    if file_type == "pdf":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(content))
        return "\n\n".join(page.extract_text() or "" for page in reader.pages)

    elif file_type == "docx":
        from docx import Document as DocxDocument
        doc = DocxDocument(io.BytesIO(content))
        return "\n".join(p.text for p in doc.paragraphs)

    elif file_type in ("txt", "md"):
        return content.decode("utf-8", errors="replace")

    elif file_type in ("html", "htm"):
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(content, "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()
        return soup.get_text(separator="\n", strip=True)

    return content.decode("utf-8", errors="replace")


async def process_document(doc_id: str, content: bytes, db: AsyncSession) -> None:
    """Chunk, embed, and store embeddings for a previously-created Document row."""
    repo = DocumentRepository(db)
    doc = await repo.get_by_id(doc_id)
    if doc is None:
        logger.warning("process_document_missing_doc", doc_id=doc_id)
        return

    doc.status = "processing"
    await db.commit()

    try:
        text = await parse_document(content, doc.file_type, doc.filename)
        if not text.strip():
            doc.status = "failed"
            doc.error_message = "No text extracted from document"
            await db.commit()
            return

        metadata_base: dict[str, Any] = {
            "document_id": doc.id,
            "document_title": doc.title,
            "user_id": doc.user_id,
            "file_type": doc.file_type,
            "source_url": doc.source_url or "",
        }

        chunks = await chunk_text(text, metadata_base)
        provider = get_embedding_provider()
        chunk_texts = [c.page_content for c in chunks]

        # Embed in batches
        batch_size = 50
        all_embeddings: list[list[float]] = []
        for i in range(0, len(chunk_texts), batch_size):
            batch = chunk_texts[i : i + batch_size]
            embeddings = await provider.embed_documents(batch)
            all_embeddings.extend(embeddings)

        for i, (chunk, embedding) in enumerate(zip(chunks, all_embeddings)):
            db.add(
                EmbeddingMetadata(
                    document_id=doc.id,
                    pinecone_id=f"{doc.id}_{i}",
                    chunk_index=i,
                    chunk_text=chunk.page_content,
                    token_count=count_tokens(chunk.page_content),
                    chunk_metadata=chunk.metadata,
                    embedding=embedding,
                    namespace=doc.namespace,
                )
            )

        doc.status = "indexed"
        doc.chunk_count = len(chunks)
        doc.embedding_count = len(all_embeddings)
        await db.commit()
        logger.info("document_indexed", doc_id=doc.id, chunks=len(chunks))

    except Exception as exc:
        logger.exception("document_processing_failed", doc_id=doc.id, error=str(exc))
        await db.rollback()
        doc.status = "failed"
        doc.error_message = str(exc)
        await db.commit()
