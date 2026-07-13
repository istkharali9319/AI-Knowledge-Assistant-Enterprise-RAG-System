from __future__ import annotations

import fitz
import pytest

from core.config import get_settings
from services.multimodal_extraction import (
    MIN_IMAGE_DIMENSION,
    _rows_to_markdown,
    extract_multimodal_elements,
)


def test_rows_to_markdown_formats_header_and_body():
    rows = [["Name", "Age"], ["Alice", "30"], ["Bob", None]]
    md = _rows_to_markdown(rows)
    lines = md.splitlines()
    assert lines[0] == "| Name | Age |"
    assert lines[1] == "| --- | --- |"
    assert lines[2] == "| Alice | 30 |"
    assert lines[3] == "| Bob |  |"


@pytest.mark.asyncio
async def test_extract_multimodal_elements_skips_non_pdf():
    assert await extract_multimodal_elements(b"hello", "txt") == []


@pytest.mark.asyncio
async def test_extract_multimodal_elements_respects_disabled_flag(monkeypatch):
    monkeypatch.setattr(get_settings().rag, "multimodal_extraction_enabled", False)
    assert await extract_multimodal_elements(b"%PDF-1.4 fake", "pdf") == []


def _make_pdf_with_image(size: int) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    pix = fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, size, size))
    pix.set_rect(pix.irect, (255, 0, 0))
    page.insert_image(fitz.Rect(0, 0, size, size), stream=pix.tobytes("png"))
    return doc.tobytes()


@pytest.mark.asyncio
async def test_extract_multimodal_elements_captions_embedded_image(monkeypatch):
    async def _fake_caption(client, image_bytes, ext):
        return "A red square."

    monkeypatch.setattr("services.multimodal_extraction._caption_image", _fake_caption)
    monkeypatch.setattr("services.multimodal_extraction.get_llm_client", lambda: object())

    pdf_bytes = _make_pdf_with_image(MIN_IMAGE_DIMENSION + 20)
    elements = await extract_multimodal_elements(pdf_bytes, "pdf")

    image_elements = [e for e in elements if e["type"] == "image"]
    assert len(image_elements) == 1
    assert image_elements[0]["text"] == "A red square."
    assert image_elements[0]["page"] == 1


@pytest.mark.asyncio
async def test_extract_multimodal_elements_skips_undersized_images(monkeypatch):
    called = False

    async def _fake_caption(client, image_bytes, ext):
        nonlocal called
        called = True
        return "should not be reached"

    monkeypatch.setattr("services.multimodal_extraction._caption_image", _fake_caption)
    monkeypatch.setattr("services.multimodal_extraction.get_llm_client", lambda: object())

    pdf_bytes = _make_pdf_with_image(MIN_IMAGE_DIMENSION - 10)
    elements = await extract_multimodal_elements(pdf_bytes, "pdf")

    assert elements == []
    assert called is False


@pytest.mark.asyncio
async def test_extract_multimodal_elements_handles_corrupt_pdf_gracefully():
    # Not valid PDF bytes — extract_multimodal_elements must degrade to []
    # rather than raising, since a corrupt PDF shouldn't fail the whole
    # document when pypdf may have already extracted usable text.
    elements = await extract_multimodal_elements(b"not a real pdf", "pdf")
    assert elements == []


@pytest.mark.asyncio
async def test_extract_multimodal_elements_serializes_stubbed_table(monkeypatch):
    class _StubTable:
        def extract(self):
            return [["Col A", "Col B"], ["1", "2"]]

    class _StubTableFinder:
        tables = [_StubTable()]

    class _StubPage:
        def find_tables(self):
            return _StubTableFinder()

        def get_images(self, full=True):
            return []

    class _StubDoc:
        def __len__(self):
            return 1

        def __getitem__(self, index):
            return _StubPage()

        def close(self):
            pass

    monkeypatch.setattr("services.multimodal_extraction.fitz.open", lambda **kwargs: _StubDoc())

    elements = await extract_multimodal_elements(b"irrelevant", "pdf")
    assert len(elements) == 1
    assert elements[0]["type"] == "table"
    assert elements[0]["page"] == 1
    assert "Col A" in elements[0]["text"]
