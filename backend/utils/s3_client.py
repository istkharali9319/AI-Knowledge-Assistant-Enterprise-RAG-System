from __future__ import annotations

import uuid
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from core.config import get_settings
from core.logging import get_logger

logger = get_logger(__name__)
settings = get_settings()


class S3Client:
    """Thin wrapper around boto3 S3 with upload/download/delete helpers."""

    def __init__(self) -> None:
        self._client = boto3.client(
            "s3",
            aws_access_key_id=settings.aws.access_key_id,
            aws_secret_access_key=settings.aws.secret_access_key,
            region_name=settings.aws.region,
        )
        self.bucket = settings.aws.s3_bucket

    def upload_file(self, file_bytes: bytes, filename: str, user_id: str) -> tuple[str, str]:
        """Upload bytes to S3. Returns (s3_key, s3_url)."""
        ext = Path(filename).suffix
        key = f"documents/{user_id}/{uuid.uuid4()}{ext}"
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=file_bytes,
            ContentType=self._content_type(ext),
        )
        url = f"https://{self.bucket}.s3.{settings.aws.region}.amazonaws.com/{key}"
        logger.info("s3_upload_success", key=key)
        return key, url

    def download_file(self, s3_key: str) -> bytes:
        response = self._client.get_object(Bucket=self.bucket, Key=s3_key)
        return response["Body"].read()

    def delete_file(self, s3_key: str) -> None:
        try:
            self._client.delete_object(Bucket=self.bucket, Key=s3_key)
            logger.info("s3_delete_success", key=s3_key)
        except ClientError as e:
            logger.error("s3_delete_failed", key=s3_key, error=str(e))

    def generate_presigned_url(self, s3_key: str, expiry: int = 3600) -> str:
        return self._client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": s3_key},
            ExpiresIn=expiry,
        )

    @staticmethod
    def _content_type(ext: str) -> str:
        return {
            ".pdf": "application/pdf",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".txt": "text/plain",
            ".md": "text/markdown",
            ".html": "text/html",
        }.get(ext, "application/octet-stream")


_s3_client: S3Client | None = None


def get_s3_client() -> S3Client:
    global _s3_client
    if _s3_client is None:
        _s3_client = S3Client()
    return _s3_client
