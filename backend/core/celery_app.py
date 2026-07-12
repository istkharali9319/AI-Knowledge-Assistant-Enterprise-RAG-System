"""
Celery application instance for background job processing.

Reuses the existing Redis instance as both broker and result backend — no
extra infrastructure beyond what's already in docker-compose.yml. Run a
worker with:

    celery -A core.celery_app.celery_app worker --loglevel=info
"""

from __future__ import annotations

from celery import Celery

from core.config import get_settings

settings = get_settings()

celery_app = Celery(
    "rag_worker",
    broker=settings.redis.url,
    backend=settings.redis.url,
    include=["tasks.document_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    # Redeliver a task if the worker dies mid-processing rather than losing it.
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
)
