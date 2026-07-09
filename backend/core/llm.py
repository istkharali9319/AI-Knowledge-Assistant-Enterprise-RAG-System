"""
Centralized LLM client factory.

Returns an AsyncOpenAI client configured against OpenAI (uses OPENAI_API_KEY).
Setting OPENAI_BASE_URL repoints it at any OpenAI-compatible endpoint instead
(Ollama, Gemini's OpenAI-compat API, etc.) without touching call sites.

All agent nodes and services import get_llm_client() instead of
instantiating AsyncOpenAI directly, so switching providers is one env-var change.
"""
from __future__ import annotations

from openai import AsyncOpenAI

from core.config import get_settings


def get_llm_client() -> AsyncOpenAI:
    """Return an AsyncOpenAI client pointed at the configured LLM backend."""
    settings = get_settings()
    kwargs = {"api_key": settings.openai.api_key}
    if settings.openai.base_url:
        kwargs["base_url"] = settings.openai.base_url
    return AsyncOpenAI(**kwargs)


def get_model_name() -> str:
    return get_settings().openai.model
