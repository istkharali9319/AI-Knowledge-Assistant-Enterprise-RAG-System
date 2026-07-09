from __future__ import annotations

import pytest
from rag.chunking.recursive import recursive_chunk
from rag.chunking.token_based import token_chunk


def test_recursive_chunk_splits_long_text():
    text = "This is a sentence. " * 200
    chunks = recursive_chunk(text, metadata={"doc_id": "test"})
    assert len(chunks) > 1
    for chunk in chunks:
        assert "doc_id" in chunk.metadata
        assert "chunk_index" in chunk.metadata


def test_recursive_chunk_preserves_metadata():
    meta = {"document_id": "abc", "title": "Test Doc"}
    chunks = recursive_chunk("Short text.", metadata=meta)
    assert len(chunks) >= 1
    assert chunks[0].metadata["document_id"] == "abc"


def test_token_chunk_splits_correctly():
    text = "Hello world. " * 500
    chunks = token_chunk(text)
    assert len(chunks) > 1


def test_chunk_indices_are_sequential():
    text = "Paragraph. " * 300
    chunks = recursive_chunk(text)
    indices = [c.metadata["chunk_index"] for c in chunks]
    assert indices == list(range(len(chunks)))
