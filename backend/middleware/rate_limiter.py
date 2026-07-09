from __future__ import annotations

from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from core.config import get_settings

settings = get_settings()

limiter = Limiter(key_func=get_remote_address)


def get_limiter() -> Limiter:
    return limiter
