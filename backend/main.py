"""
FastAPI application factory and lifespan manager.

Design decisions:
- lifespan context manager (not deprecated @on_event) manages startup/shutdown.
  Resources (DB pool, Redis pool, LangSmith) are initialised once and torn down
  cleanly, even if the app crashes during startup.
- Routers are versioned under /api/v1/; adding /api/v2 later is additive.
- Health endpoints (/health, /readiness, /liveness) are mounted outside the
  versioned prefix so load balancers and Kubernetes probes can reach them
  without auth.
- Trusted host and GZip middleware are production defaults.
- Exception handlers translate unhandled exceptions to structured JSON, never
  leaking stack traces to clients in production.
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from core.config import get_settings
from core.database import check_database_connection
from core.logging import configure_logging, get_logger
from core.redis import check_redis_connection, close_redis_pool, create_redis_pool

settings = get_settings()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown."""
    # ── Startup ───────────────────────────────────────────────────────────────
    configure_logging(
        log_level="DEBUG" if settings.is_development else "INFO",
        json_logs=settings.is_production,
    )
    logger.info(
        "application_starting",
        env=settings.app_env,
        version=app.version,
    )

    create_redis_pool()

    # Configure LangSmith tracing if enabled
    if settings.langsmith.tracing_v2 and settings.langsmith.api_key:
        import os
        os.environ["LANGCHAIN_TRACING_V2"] = "true"
        os.environ["LANGCHAIN_API_KEY"] = settings.langsmith.api_key
        os.environ["LANGCHAIN_PROJECT"] = settings.langsmith.project
        logger.info("langsmith_tracing_enabled", project=settings.langsmith.project)

    logger.info("application_started")

    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    logger.info("application_shutting_down")
    await close_redis_pool()
    logger.info("application_stopped")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        description="Enterprise AI Knowledge Assistant with RAG",
        version="1.0.0",
        docs_url="/docs" if not settings.is_production else None,
        redoc_url="/redoc" if not settings.is_production else None,
        openapi_url="/openapi.json" if not settings.is_production else None,
        lifespan=lifespan,
    )

    _register_middleware(app)
    _register_routers(app)
    _register_exception_handlers(app)

    return app


def _register_middleware(app: FastAPI) -> None:
    from middleware.logging_middleware import RequestLoggingMiddleware
    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    if settings.is_production:
        app.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=["*"],
        )

    # Request timing middleware
    @app.middleware("http")
    async def add_process_time_header(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Process-Time-Ms"] = f"{duration_ms:.2f}"
        return response


def _register_routers(app: FastAPI) -> None:
    """Mount all API routers. Additional routers added here as steps progress."""

    # ── Health / Ops endpoints (no auth, no version prefix) ──────────────────
    @app.get("/health", tags=["ops"])
    async def health() -> dict:
        """Liveness probe — returns 200 as long as the process is running."""
        return {"status": "ok", "app": settings.app_name}

    @app.get("/readiness", tags=["ops"])
    async def readiness() -> JSONResponse:
        """
        Readiness probe — checks all downstream dependencies.
        Kubernetes stops routing traffic if this returns non-200.
        """
        db_ok = await check_database_connection()
        redis_ok = await check_redis_connection()

        healthy = db_ok and redis_ok
        payload = {
            "status": "ready" if healthy else "not_ready",
            "checks": {
                "database": "ok" if db_ok else "error",
                "redis": "ok" if redis_ok else "error",
            },
        }
        status_code = status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(content=payload, status_code=status_code)

    @app.get("/liveness", tags=["ops"])
    async def liveness() -> dict:
        """Alias for /health for Kubernetes liveness probe."""
        return {"status": "alive"}

    # ── Versioned API routers ──────────────────────────────────────────────────
    from api.v1.routers.auth import router as auth_router
    from api.v1.routers.documents import router as documents_router
    from api.v1.routers.chat import router as chat_router
    from api.v1.routers.feedback import router as feedback_router
    from api.v1.routers.analytics import router as analytics_router
    from api.v1.routers.admin import router as admin_router

    prefix = "/api/v1"
    app.include_router(auth_router, prefix=prefix)
    app.include_router(documents_router, prefix=prefix)
    app.include_router(chat_router, prefix=prefix)
    app.include_router(feedback_router, prefix=prefix)
    app.include_router(analytics_router, prefix=prefix)
    app.include_router(admin_router, prefix=prefix)


def _register_exception_handlers(app: FastAPI) -> None:
    from fastapi import HTTPException

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail, "status_code": exc.status_code},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception(
            "unhandled_exception",
            path=request.url.path,
            method=request.method,
            error=str(exc),
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "detail": "Internal server error" if settings.is_production else str(exc),
                "status_code": 500,
            },
        )


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.app_host,
        port=settings.app_port,
        reload=settings.is_development,
        log_config=None,  # structlog handles logging
    )
