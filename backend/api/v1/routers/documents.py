from __future__ import annotations

import math

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from core.database import get_db
from models.user import User
from schemas.document import (
    DocumentListResponse,
    DocumentResponse,
    DocumentStatusResponse,
    DocumentUploadResponse,
    WebURLIngestRequest,
)
from services.auth_service import get_current_user
from services.document_service import DocumentService

router = APIRouter(prefix="/documents", tags=["Documents"])


@router.post("/upload", response_model=DocumentUploadResponse, status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a PDF, DOCX, TXT, Markdown, or HTML file for indexing."""
    svc = DocumentService(db)
    doc = await svc.upload_document(file, user_id=current_user.id)
    return DocumentUploadResponse(
        id=doc.id, title=doc.title, filename=doc.filename,
        status=doc.status, message="Document uploaded and queued for processing"
    )


@router.post("/ingest-url", response_model=DocumentUploadResponse, status_code=201)
async def ingest_url(
    data: WebURLIngestRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Ingest content from a public URL or YouTube video."""
    svc = DocumentService(db)
    doc = await svc.ingest_url(data.url, data.title, user_id=current_user.id)
    return DocumentUploadResponse(
        id=doc.id, title=doc.title, filename=doc.filename,
        status=doc.status, message="URL content queued for processing"
    )


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    page: int = 1,
    page_size: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """List all documents belonging to the current user."""
    svc = DocumentService(db)
    docs, total = await svc.list_documents(current_user.id, page=page, page_size=page_size)
    return DocumentListResponse(
        items=[DocumentResponse.model_validate(d) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
        pages=math.ceil(total / page_size) if total else 0,
    )


@router.get("/{doc_id}/status", response_model=DocumentStatusResponse)
async def document_status(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Poll the indexing status of a document."""
    from repositories.document_repo import DocumentRepository
    repo = DocumentRepository(db)
    doc = await repo.get_by_user_and_id(current_user.id, doc_id)
    if not doc:
        from fastapi import HTTPException, status
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    return DocumentStatusResponse(
        id=doc.id, status=doc.status, chunk_count=doc.chunk_count,
        embedding_count=doc.embedding_count, error_message=doc.error_message
    )


@router.delete("/{doc_id}", status_code=204)
async def delete_document(
    doc_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Delete a document and its embeddings from Pinecone."""
    await DocumentService(db).delete_document(doc_id, current_user.id)
