from __future__ import annotations

import fitz
import pytest
from httpx import AsyncClient
from sqlalchemy import select

from models.embedding_metadata import EmbeddingMetadata
from services.multimodal_extraction import MIN_IMAGE_DIMENSION


@pytest.mark.asyncio
async def test_upload_txt_document_gets_indexed(client: AsyncClient, auth_headers, fake_embeddings):
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("notes.txt", b"Llamas are camelids native to South America.", "text/plain")},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["filename"] == "notes.txt"
    assert data["status"] == "indexed"


@pytest.mark.asyncio
async def test_upload_stores_embeddings_with_namespace(
    client: AsyncClient, auth_headers, fake_embeddings, db
):
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("notes.txt", b"Some content to chunk and embed.", "text/plain")},
    )
    doc_id = resp.json()["id"]

    rows = (
        await db.execute(select(EmbeddingMetadata).where(EmbeddingMetadata.document_id == doc_id))
    ).scalars().all()
    assert len(rows) >= 1
    assert rows[0].embedding is not None
    assert rows[0].namespace is not None  # set to the owning user's id


def _make_pdf_with_image_and_text() -> bytes:
    size = MIN_IMAGE_DIMENSION + 20
    doc = fitz.open()
    page = doc.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, size, size))
    pix.set_rect(pix.irect, (0, 0, 255))
    page.insert_image(fitz.Rect(0, 0, size, size), stream=pix.tobytes("png"))
    page.insert_text((10, size + 20), "Some extractable PDF text for chunking.")
    return doc.tobytes()


@pytest.mark.asyncio
async def test_upload_pdf_indexes_embedded_image_as_its_own_chunk(
    client: AsyncClient, auth_headers, fake_embeddings, db, monkeypatch
):
    async def _fake_caption(client_, image_bytes, ext):
        return "A test image caption."

    monkeypatch.setattr("services.multimodal_extraction._caption_image", _fake_caption)

    resp = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("report.pdf", _make_pdf_with_image_and_text(), "application/pdf")},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "indexed"

    rows = (
        await db.execute(select(EmbeddingMetadata).where(EmbeddingMetadata.document_id == data["id"]))
    ).scalars().all()

    image_rows = [r for r in rows if (r.chunk_metadata or {}).get("type") == "image"]
    text_rows = [r for r in rows if (r.chunk_metadata or {}).get("type") == "text"]
    assert len(image_rows) == 1
    assert image_rows[0].chunk_text == "A test image caption."
    assert image_rows[0].chunk_metadata["page"] == 1
    assert len(text_rows) >= 1


@pytest.mark.asyncio
async def test_upload_rejects_unsupported_extension(client: AsyncClient, auth_headers):
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("archive.zip", b"not really a zip", "application/zip")},
    )
    assert resp.status_code == 415


@pytest.mark.asyncio
async def test_upload_rejects_empty_file(client: AsyncClient, auth_headers):
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_upload_requires_auth(client: AsyncClient):
    resp = await client.post(
        "/api/v1/documents/upload",
        files={"file": ("notes.txt", b"content", "text/plain")},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_documents_only_returns_own(
    client: AsyncClient, auth_headers, other_auth_headers, fake_embeddings
):
    await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("mine.txt", b"my content", "text/plain")},
    )

    mine = await client.get("/api/v1/documents", headers=auth_headers)
    theirs = await client.get("/api/v1/documents", headers=other_auth_headers)

    assert mine.json()["total"] == 1
    assert theirs.json()["total"] == 0


@pytest.mark.asyncio
async def test_document_status_endpoint(client: AsyncClient, auth_headers, fake_embeddings):
    upload = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("notes.txt", b"content here", "text/plain")},
    )
    doc_id = upload.json()["id"]

    resp = await client.get(f"/api/v1/documents/{doc_id}/status", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["status"] == "indexed"
    assert resp.json()["chunk_count"] >= 1


@pytest.mark.asyncio
async def test_document_status_404_for_missing_doc(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/documents/does-not-exist/status", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_delete_document_removes_embeddings(
    client: AsyncClient, auth_headers, fake_embeddings, db
):
    upload = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("notes.txt", b"content to delete later", "text/plain")},
    )
    doc_id = upload.json()["id"]

    resp = await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
    assert resp.status_code == 204

    remaining = (
        await db.execute(select(EmbeddingMetadata).where(EmbeddingMetadata.document_id == doc_id))
    ).scalars().all()
    assert remaining == []


@pytest.mark.asyncio
async def test_upload_with_no_extractable_text_marks_failed(
    client: AsyncClient, auth_headers, fake_embeddings
):
    html = b"<html><head><style>.x{color:red}</style></head><body></body></html>"
    resp = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("empty.html", html, "text/html")},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == "failed"


@pytest.mark.asyncio
async def test_cannot_delete_other_users_document(
    client: AsyncClient, auth_headers, other_auth_headers, fake_embeddings
):
    upload = await client.post(
        "/api/v1/documents/upload",
        headers=auth_headers,
        files={"file": ("notes.txt", b"owned by user one", "text/plain")},
    )
    doc_id = upload.json()["id"]

    resp = await client.delete(f"/api/v1/documents/{doc_id}", headers=other_auth_headers)
    assert resp.status_code == 404
