"""
Core configuration module.

Loads all environment variables at startup via Pydantic Settings.
Any missing required variable raises a ValidationError before the app binds
to a port, preventing silent misconfigurations in production.

Design decisions:
- Nested models group related settings; avoids one flat class with 40+ fields.
- `@lru_cache` ensures a single Settings instance is created per process.
- `model_config` with `env_file` supports both .env files and real env vars
  (real env vars always win, following 12-factor app conventions).
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    host: str = Field("localhost", alias="POSTGRES_HOST")
    port: int = Field(5432, alias="POSTGRES_PORT")
    user: str = Field("raguser", alias="POSTGRES_USER")
    password: str = Field("ragpassword", alias="POSTGRES_PASSWORD")
    db: str = Field("ragdb", alias="POSTGRES_DB")
    url: str = Field(
        "postgresql+asyncpg://raguser:ragpassword@localhost:5432/ragdb",
        alias="DATABASE_URL",
    )

    # Production-tuned pool settings
    pool_size: int = 10
    max_overflow: int = 20
    pool_pre_ping: bool = True
    pool_recycle: int = 3600  # recycle connections every hour


class RedisSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    url: str = Field("redis://localhost:6379/0", alias="REDIS_URL")
    host: str = Field("localhost", alias="REDIS_HOST")
    port: int = Field(6379, alias="REDIS_PORT")
    password: str = Field("", alias="REDIS_PASSWORD")
    db: int = Field(0, alias="REDIS_DB")
    max_connections: int = 20
    decode_responses: bool = True


class JWTSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    secret_key: str = Field(..., alias="JWT_SECRET_KEY")
    algorithm: str = Field("HS256", alias="JWT_ALGORITHM")
    access_token_expire_minutes: int = Field(30, alias="JWT_ACCESS_TOKEN_EXPIRE_MINUTES")
    refresh_token_expire_days: int = Field(7, alias="JWT_REFRESH_TOKEN_EXPIRE_DAYS")


class OpenAISettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    api_key: str = Field("ollama", alias="OPENAI_API_KEY")
    # Override to point at Ollama: http://localhost:11434/v1
    base_url: str | None = Field(None, alias="OPENAI_BASE_URL")
    model: str = Field("llama3.2:latest", alias="OPENAI_MODEL")
    embedding_model: str = Field(
        "text-embedding-3-small", alias="OPENAI_EMBEDDING_MODEL"
    )
    # Vision-capable model used to caption images extracted from PDFs. Kept
    # separate from `model` since a chat model (e.g. an Ollama text model)
    # may not support image input.
    vision_model: str = Field("gpt-4o-mini", alias="OPENAI_VISION_MODEL")
    max_tokens: int = 2048
    temperature: float = 0.0

    @property
    def is_ollama(self) -> bool:
        return self.base_url is not None and "11434" in self.base_url


class AWSSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    access_key_id: str = Field("", alias="AWS_ACCESS_KEY_ID")
    secret_access_key: str = Field("", alias="AWS_SECRET_ACCESS_KEY")
    region: str = Field("us-east-1", alias="AWS_REGION")
    s3_bucket: str = Field("rag-documents", alias="AWS_S3_BUCKET")


class RAGSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    embedding_provider: Literal["openai", "bge", "sentence-transformers"] = Field(
        "openai", alias="EMBEDDING_PROVIDER"
    )
    chunking_strategy: Literal["recursive", "semantic", "parent-child", "token"] = Field(
        "recursive", alias="CHUNKING_STRATEGY"
    )
    chunk_size: int = Field(1000, alias="CHUNK_SIZE")
    chunk_overlap: int = Field(200, alias="CHUNK_OVERLAP")
    retrieval_top_k: int = Field(5, alias="RETRIEVAL_TOP_K")
    reranking_enabled: bool = Field(True, alias="RERANKING_ENABLED")
    reranker_provider: Literal["cohere", "bge"] = Field("cohere", alias="RERANKER_PROVIDER")
    cohere_api_key: str = Field("", alias="COHERE_API_KEY")
    response_cache_ttl_seconds: int = Field(1800, alias="RESPONSE_CACHE_TTL_SECONDS")
    multimodal_extraction_enabled: bool = Field(True, alias="MULTIMODAL_EXTRACTION_ENABLED")


class LangSmithSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    tracing_v2: bool = Field(False, alias="LANGCHAIN_TRACING_V2")
    api_key: str = Field("", alias="LANGCHAIN_API_KEY")
    project: str = Field("rag-knowledge-assistant", alias="LANGCHAIN_PROJECT")


class RateLimitSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    per_minute: int = Field(60, alias="RATE_LIMIT_PER_MINUTE")
    per_hour: int = Field(1000, alias="RATE_LIMIT_PER_HOUR")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ── App ──────────────────────────────────────────────────────────────────
    app_name: str = Field("AI Knowledge Assistant", alias="APP_NAME")
    app_env: Literal["development", "staging", "production"] = Field(
        "development", alias="APP_ENV"
    )
    app_host: str = Field("0.0.0.0", alias="APP_HOST")
    app_port: int = Field(8000, alias="APP_PORT")
    app_debug: bool = Field(False, alias="APP_DEBUG")
    secret_key: str = Field(..., alias="SECRET_KEY")

    # ── CORS ─────────────────────────────────────────────────────────────────
    cors_origins: list[str] = Field(
        default=["http://localhost:5173", "http://localhost:3000"],
        alias="CORS_ORIGINS",
    )

    # ── Nested Settings ───────────────────────────────────────────────────────
    database: DatabaseSettings = Field(default_factory=DatabaseSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)
    jwt: JWTSettings = Field(default_factory=JWTSettings)
    openai: OpenAISettings = Field(default_factory=OpenAISettings)
    aws: AWSSettings = Field(default_factory=AWSSettings)
    rag: RAGSettings = Field(default_factory=RAGSettings)
    langsmith: LangSmithSettings = Field(default_factory=LangSmithSettings)
    rate_limit: RateLimitSettings = Field(default_factory=RateLimitSettings)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: str | list[str]) -> list[str]:
        if isinstance(v, str):
            return [origin.strip() for origin in v.split(",")]
        return v

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"


@lru_cache
def get_settings() -> Settings:
    """Return cached singleton Settings instance."""
    return Settings()
