from __future__ import annotations

import io
from typing import Any

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.logging import get_logger
from models.document import Document
from models.embedding_metadata import EmbeddingMetadata
from repositories.document_repo import DocumentRepository
from rag.chunking import chunk_text
from rag.embeddings import get_embedding_provider
from security.input_sanitizer import sanitize_filename
from utils.file_validator import get_file_type, validate_upload
from utils.token_counter import count_tokens

logger = get_logger(__name__)


async def _parse_document(content: bytes, file_type: str, filename: str) -> str:
    """Extract text from uploaded file bytes."""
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


class DocumentService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = DocumentRepository(db)

    async def upload_document(
        self, file: UploadFile, user_id: str, s3_client=None
    ) -> Document:
        await validate_upload(file)
        content = await file.read()
        safe_name = sanitize_filename(file.filename or "upload")
        file_type = get_file_type(safe_name)

        doc = Document(
            user_id=user_id,
            title=safe_name,
            filename=safe_name,
            file_type=file_type,
            file_size=len(content),
            status="processing",
            namespace=user_id,
        )

        # Upload to S3 if configured
        if s3_client:
            try:
                s3_key, s3_url = s3_client.upload_file(content, safe_name, user_id)
                doc.s3_key = s3_key
                doc.s3_url = s3_url
            except Exception as exc:
                logger.warning("s3_upload_skipped", error=str(exc))

        await self.repo.create(doc)
        logger.info("document_created", doc_id=doc.id, filename=safe_name)

        # Process asynchronously (in production use Celery/ARQ)
        await self._process_document(doc, content)
        return doc

    async def ingest_url(self, url: str, title: str | None, user_id: str) -> Document:
        from urllib.parse import urlparse
        parsed = urlparse(url)

        if "youtube.com" in parsed.netloc or "youtu.be" in parsed.netloc:
            text = await self._extract_youtube(url)
            file_type = "txt"
        else:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    raw = await resp.read()
            text = await _parse_document(raw, "html", url)
            file_type = "html"

        doc = Document(
            user_id=user_id,
            title=title or parsed.netloc,
            filename=f"{parsed.netloc}.{file_type}",
            file_type=file_type,
            file_size=len(text.encode()),
            status="processing",
            source_url=url,
            namespace=user_id,
        )
        await self.repo.create(doc)
        await self._process_document(doc, text.encode())
        return doc

    async def _extract_youtube(self, url: str) -> str:
        from youtube_transcript_api import YouTubeTranscriptApi
        import re
        video_id_match = re.search(r"(?:v=|youtu\.be/)([^&?]+)", url)
        if not video_id_match:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid YouTube URL")
        video_id = video_id_match.group(1)
        transcript = YouTubeTranscriptApi.get_transcript(video_id)
        return " ".join(entry["text"] for entry in transcript)

    async def _process_document(self, doc: Document, content: bytes) -> None:
        """Chunk, embed, and store embeddings in Postgres via pgvector."""
        try:
            text = await _parse_document(content, doc.file_type, doc.filename)
            if not text.strip():
                doc.status = "failed"
                doc.error_message = "No text extracted from document"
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
                self.db.add(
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
            logger.info("document_indexed", doc_id=doc.id, chunks=len(chunks))

        except Exception as exc:
            logger.exception("document_processing_failed", doc_id=doc.id, error=str(exc))
            doc.status = "failed"
            doc.error_message = str(exc)

    async def delete_document(self, doc_id: str, user_id: str) -> None:
        doc = await self.repo.get_by_user_and_id(user_id, doc_id)
        if not doc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")

        # Document.embeddings has cascade="all, delete-orphan", so embedding_metadata
        # rows (and their vectors) are removed automatically with the document.
        await self.repo.delete(doc)
        logger.info("document_deleted", doc_id=doc_id)

    async def list_documents(
        self, user_id: str, page: int = 1, page_size: int = 20
    ) -> tuple[list[Document], int]:
        skip = (page - 1) * page_size
        return await self.repo.get_by_user(user_id, skip=skip, limit=page_size)
