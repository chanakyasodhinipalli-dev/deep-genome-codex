"""Async wrapper around boto3 for S3 / MinIO object storage."""

from __future__ import annotations

import asyncio
from functools import partial
from typing import Any

import boto3
from botocore.config import Config as BotoConfig

from services.core.config import BaseServiceSettings


class S3Client:
    """Thin async wrapper over a synchronous boto3 S3 client.

    All blocking boto3 calls are dispatched to the default executor via
    ``asyncio.get_running_loop().run_in_executor``.
    """

    def __init__(self, settings: BaseServiceSettings) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            config=BotoConfig(
                signature_version="s3v4",
                retries={"max_attempts": 3, "mode": "adaptive"},
            ),
        )

    async def _run(self, func: partial[Any]) -> Any:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, func)

    async def generate_presigned_upload(
        self,
        bucket: str,
        key: str,
        content_type: str,
        expires_in: int = 3600,
    ) -> dict[str, Any]:
        """Generate a presigned POST URL and form fields for direct upload.

        Returns a dict with ``url`` and ``fields`` keys.
        """
        func = partial(
            self._client.generate_presigned_post,
            Bucket=bucket,
            Key=key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
            ],
            ExpiresIn=expires_in,
        )
        return await self._run(func)

    async def generate_presigned_download(
        self,
        bucket: str,
        key: str,
        expires_in: int = 3600,
    ) -> str:
        """Generate a presigned GET URL for downloading an object."""
        func = partial(
            self._client.generate_presigned_url,
            "get_object",
            Params={"Bucket": bucket, "Key": key},
            ExpiresIn=expires_in,
        )
        return await self._run(func)

    async def upload_file(
        self,
        bucket: str,
        key: str,
        data: bytes,
        content_type: str,
    ) -> None:
        """Upload raw bytes to S3."""
        import io

        body = io.BytesIO(data)
        func = partial(
            self._client.upload_fileobj,
            Fileobj=body,
            Bucket=bucket,
            Key=key,
            ExtraArgs={"ContentType": content_type},
        )
        await self._run(func)

    async def download_file(self, bucket: str, key: str) -> bytes:
        """Download an object and return its contents as bytes."""
        import io

        buf = io.BytesIO()
        func = partial(
            self._client.download_fileobj,
            Bucket=bucket,
            Key=key,
            Fileobj=buf,
        )
        await self._run(func)
        buf.seek(0)
        return buf.read()

    async def delete_file(self, bucket: str, key: str) -> None:
        """Delete a single object."""
        func = partial(
            self._client.delete_object,
            Bucket=bucket,
            Key=key,
        )
        await self._run(func)

    async def file_exists(self, bucket: str, key: str) -> bool:
        """Return ``True`` if the object exists in the bucket."""
        try:
            func = partial(
                self._client.head_object,
                Bucket=bucket,
                Key=key,
            )
            await self._run(func)
        except self._client.exceptions.NoSuchKey:
            return False
        except Exception as exc:
            # head_object raises ClientError with 404 code when not found
            error_code = getattr(getattr(exc, "response", None), "get", lambda *_: None)
            if error_code is None:
                # Try the botocore ClientError shape
                response = getattr(exc, "response", {})
                if isinstance(response, dict):
                    code = response.get("Error", {}).get("Code", "")
                    if code in ("404", "NoSuchKey"):
                        return False
                raise
            raise
        return True
