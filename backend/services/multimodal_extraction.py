"""
Image and table extraction for PDF documents (multimodal RAG).

Runs only for PDFs. Embedded images are captioned via a vision-capable LLM
call; tables are detected and serialized to markdown. Both become their own
embeddable chunks alongside the regular text chunks (see
services/document_processing.py), tagged with chunk_metadata={"type": ...}
so they're distinguishable at retrieval time.

Failures here are non-fatal to document processing: a broken image or a PDF
with no tables should never fail the whole upload, so every extraction step
is wrapped and logged rather than raised.
"""

from __future__ import annotations

import base64
from typing import Any

import fitz

from core.config import get_settings
from core.llm import get_llm_client
from core.logging import get_logger

logger = get_logger(__name__)

# Skip tiny decorative images (icons, bullets, logos) — not worth a vision call.
MIN_IMAGE_DIMENSION = 80
# Bound vision API calls on documents with many embedded images.
MAX_IMAGES_PER_DOCUMENT = 20

IMAGE_CAPTION_PROMPT = (
    "Describe this image in 2-3 sentences, focused on any information, data, "
    "diagrams, or text it conveys that would be useful to answer questions "
    "about the document it came from. Be factual and concise."
)


async def extract_multimodal_elements(content: bytes, file_type: str) -> list[dict[str, Any]]:
    """Extract image captions and tables from a document, if it's a PDF."""
    settings = get_settings()
    if file_type != "pdf" or not settings.rag.multimodal_extraction_enabled:
        return []

    elements: list[dict[str, Any]] = []
    try:
        doc = fitz.open(stream=content, filetype="pdf")
    except Exception as exc:
        # A corrupt PDF here shouldn't fail the whole document — pypdf may
        # still have extracted usable text upstream in parse_document().
        logger.warning("multimodal_pdf_open_failed", error=str(exc))
        return []

    try:
        try:
            elements.extend(_extract_tables(doc))
        except Exception as exc:
            logger.warning("table_extraction_failed", error=str(exc))

        try:
            elements.extend(await _extract_images(doc))
        except Exception as exc:
            logger.warning("image_extraction_failed", error=str(exc))
    finally:
        doc.close()

    return elements


def _extract_tables(doc: fitz.Document) -> list[dict[str, Any]]:
    elements: list[dict[str, Any]] = []
    for page_index in range(len(doc)):
        page = doc[page_index]
        try:
            found = page.find_tables()
        except Exception as exc:
            logger.warning("table_detection_failed", page=page_index + 1, error=str(exc))
            continue

        for table in found.tables:
            rows = table.extract()
            if not rows or len(rows) < 2:
                continue
            elements.append(
                {
                    "text": _rows_to_markdown(rows),
                    "type": "table",
                    "page": page_index + 1,
                }
            )
    return elements


def _rows_to_markdown(rows: list[list[str | None]]) -> str:
    cleaned = [[(cell or "").strip().replace("\n", " ") for cell in row] for row in rows]
    header, *body = cleaned
    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(["---"] * len(header)) + " |",
    ]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


async def _extract_images(doc: fitz.Document) -> list[dict[str, Any]]:
    elements: list[dict[str, Any]] = []
    client = get_llm_client()
    processed = 0

    for page_index in range(len(doc)):
        if processed >= MAX_IMAGES_PER_DOCUMENT:
            logger.info("image_extraction_capped", limit=MAX_IMAGES_PER_DOCUMENT)
            break

        for img in doc[page_index].get_images(full=True):
            if processed >= MAX_IMAGES_PER_DOCUMENT:
                break

            try:
                extracted = doc.extract_image(img[0])
            except Exception:
                continue

            if extracted["width"] < MIN_IMAGE_DIMENSION or extracted["height"] < MIN_IMAGE_DIMENSION:
                continue

            processed += 1
            caption = await _caption_image(client, extracted["image"], extracted["ext"])
            if not caption:
                continue

            elements.append({"text": caption, "type": "image", "page": page_index + 1})

    return elements


async def _caption_image(client, image_bytes: bytes, ext: str) -> str | None:
    settings = get_settings()
    b64 = base64.b64encode(image_bytes).decode()
    try:
        response = await client.chat.completions.create(
            model=settings.openai.vision_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": IMAGE_CAPTION_PROMPT},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/{ext};base64,{b64}"},
                        },
                    ],
                }
            ],
            max_tokens=200,
            temperature=0.0,
        )
        return response.choices[0].message.content
    except Exception as exc:
        logger.warning("image_captioning_failed", error=str(exc))
        return None
