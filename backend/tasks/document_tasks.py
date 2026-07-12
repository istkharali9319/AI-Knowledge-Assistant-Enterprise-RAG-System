"""Celery tasks for document ingestion — runs in a separate worker process."""

from __future__ import annotations

import asyncio

from core.celery_app import celery_app
from core.database import AsyncSessionFactory
from core.logging import get_logger
from repositories.document_repo import DocumentRepository
from services.document_processing import process_document
from utils.local_storage import delete_staged_file, read_staged_file

logger = get_logger(__name__)


async def _process_document_async(doc_id: str, content: bytes) -> None:
    async with AsyncSessionFactory() as session:
        await process_document(doc_id, content, session)


async def _mark_failed_async(doc_id: str, message: str) -> None:
    async with AsyncSessionFactory() as session:
        repo = DocumentRepository(session)
        doc = await repo.get_by_id(doc_id)
        if doc is not None:
            doc.status = "failed"
            doc.error_message = message
            await session.commit()


@celery_app.task(
    name="tasks.process_document",
    bind=True,
    max_retries=2,
    default_retry_delay=30,
)
def process_document_task(self, doc_id: str, staged_path: str) -> None:
    """Parse, chunk, embed, and index a staged document upload.

    Runs in a worker process, so it opens its own DB session (the
    request-scoped FastAPI session is long gone by the time this executes).
    """
    try:
        content = read_staged_file(staged_path)
    except FileNotFoundError:
        logger.error("staged_file_missing", doc_id=doc_id, path=staged_path)
        asyncio.run(_mark_failed_async(doc_id, "Staged upload file not found"))
        return

    try:
        asyncio.run(_process_document_async(doc_id, content))
    except Exception as exc:
        logger.exception("document_task_error", doc_id=doc_id, error=str(exc))
        if self.request.retries >= self.max_retries:
            asyncio.run(_mark_failed_async(doc_id, f"Processing failed after retries: {exc}"))
            delete_staged_file(staged_path)
            return
        raise self.retry(exc=exc)
    else:
        delete_staged_file(staged_path)
