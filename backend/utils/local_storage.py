"""
Local staging area for raw upload bytes awaiting background processing.

The backend and worker containers both bind-mount ./backend (see
docker-compose.yml), so a file written here by the API process is visible
to the Celery worker process without needing S3 as a hard dependency.
"""

from __future__ import annotations

from pathlib import Path

STAGING_DIR = Path(__file__).resolve().parent.parent / "storage" / "staging"


def save_staged_file(doc_id: str, content: bytes) -> str:
    """Write raw upload bytes to disk. Returns the path for the worker to read."""
    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    path = STAGING_DIR / doc_id
    path.write_bytes(content)
    return str(path)


def read_staged_file(path: str) -> bytes:
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(path)
    return p.read_bytes()


def delete_staged_file(path: str) -> None:
    Path(path).unlink(missing_ok=True)
