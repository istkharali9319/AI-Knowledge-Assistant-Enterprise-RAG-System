from __future__ import annotations

import hashlib
import json
from typing import Any

from core.config import get_settings
from core.logging import get_logger
from core.redis import cache_get, cache_set

logger = get_logger(__name__)
settings = get_settings()


def _normalize(question: str) -> str:
    return " ".join(question.strip().lower().split())


def _cache_key(
    namespace: str,
    document_ids: list[str] | None,
    question: str,
    filters: dict[str, Any] | None = None,
) -> str:
    doc_part = ",".join(sorted(document_ids)) if document_ids else "all"
    # Filters change which chunks retrieval can see, so they must be part of
    # the key — otherwise a filtered query could be served a cached answer
    # that was generated without (or with different) filters.
    filter_part = json.dumps(filters, sort_keys=True, default=str) if filters else "none"
    raw = f"{namespace}|{doc_part}|{filter_part}|{_normalize(question)}"
    digest = hashlib.sha256(raw.encode()).hexdigest()
    return f"chat:answer_cache:{digest}"


async def get_cached_answer(
    namespace: str,
    document_ids: list[str] | None,
    question: str,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """
    Return a cached {answer, sources, tokens_used} dict, or None on a miss.

    Callers must only use this for standalone questions (no prior conversation
    turns in the chat) — the cache key has no notion of conversation history,
    so serving a cached answer into a context-dependent follow-up could be wrong.
    """
    key = _cache_key(namespace, document_ids, question, filters)
    cached = await cache_get(key)
    if cached:
        logger.debug("response_cache_hit", key=key)
    return cached


async def set_cached_answer(
    namespace: str,
    document_ids: list[str] | None,
    question: str,
    answer: str,
    sources: list[dict[str, Any]],
    tokens_used: int = 0,
    filters: dict[str, Any] | None = None,
) -> None:
    key = _cache_key(namespace, document_ids, question, filters)
    await cache_set(
        key,
        {"answer": answer, "sources": sources, "tokens_used": tokens_used},
        ttl_seconds=settings.rag.response_cache_ttl_seconds,
    )
