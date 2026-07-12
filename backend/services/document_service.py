from __future__ import annotations

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from core.logging import get_logger
from models.document import Document
from repositories.document_repo import DocumentRepository
from security.input_sanitizer import sanitize_filename
from tasks.document_tasks import process_document_task
from utils.file_validator import get_file_type, validate_upload
from utils.local_storage import save_staged_file

logger = get_logger(__name__)


async def enqueue_document_processing(doc_id: str, content: bytes) -> None:
    """Stage raw bytes to disk and hand off to the Celery worker.

    A thin, monkeypatchable seam: tests replace this to run processing
    inline against the test DB session instead of dispatching to a real
    worker (see conftest.py's fake_embeddings fixture).
    """
    staged_path = save_staged_file(doc_id, content)
    process_document_task.delay(doc_id, staged_path)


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
            status="pending",
            namespace=user_id,
        )

        # Upload to S3 if configured (permanent storage; independent of the
        # local staging file used to hand raw bytes to the worker below)
        if s3_client:
            try:
                s3_key, s3_url = s3_client.upload_file(content, safe_name, user_id)
                doc.s3_key = s3_key
                doc.s3_url = s3_url
            except Exception as exc:
                logger.warning("s3_upload_skipped", error=str(exc))

        await self.repo.create(doc)
        # Commit before enqueueing: the worker opens its own DB session in a
        # separate process and must be able to see this row immediately.
        await self.db.commit()
        logger.info("document_created", doc_id=doc.id, filename=safe_name)

        await enqueue_document_processing(doc.id, content)
        return doc

    async def ingest_url(self, url: str, title: str | None, user_id: str) -> Document:
        from urllib.parse import urlparse
        parsed = urlparse(url)

        if "youtube.com" in parsed.netloc or "youtu.be" in parsed.netloc:
            text = await self._extract_youtube(url)
            file_type = "txt"
        else:
            import aiohttp
            from services.document_processing import parse_document

            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=30)) as resp:
                    raw = await resp.read()
            text = await parse_document(raw, "html", url)
            file_type = "html"

        content = text.encode()
        doc = Document(
            user_id=user_id,
            title=title or parsed.netloc,
            filename=f"{parsed.netloc}.{file_type}",
            file_type=file_type,
            file_size=len(content),
            status="pending",
            source_url=url,
            namespace=user_id,
        )
        await self.repo.create(doc)
        await self.db.commit()

        await enqueue_document_processing(doc.id, content)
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
