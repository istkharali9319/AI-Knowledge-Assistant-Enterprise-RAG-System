from __future__ import annotations

import json

from core.logging import get_logger
from core.redis import cache_delete, cache_get, cache_set

logger = get_logger(__name__)

MEMORY_TTL = 3600 * 4  # 4 hours


def _key(chat_id: str) -> str:
    return f"chat:memory:{chat_id}"


async def load_memory(chat_id: str) -> list[dict[str, str]]:
    """Load conversation history from Redis."""
    data = await cache_get(_key(chat_id))
    if data is None:
        return []
    if isinstance(data, list):
        return data
    try:
        return json.loads(data)
    except Exception:
        return []


async def save_memory(chat_id: str, role: str, content: str, max_turns: int = 20) -> None:
    """Append a turn to conversation memory, capped at max_turns."""
    history = await load_memory(chat_id)
    history.append({"role": role, "content": content})
    # Keep last max_turns messages
    if len(history) > max_turns:
        history = history[-max_turns:]
    await cache_set(_key(chat_id), history, ttl_seconds=MEMORY_TTL)


async def clear_memory(chat_id: str) -> None:
    await cache_delete(_key(chat_id))
