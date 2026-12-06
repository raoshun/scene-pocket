"""MinIOオブジェクトストレージクライアント。"""

from io import BytesIO
from typing import Protocol

from minio import Minio

from app.core.config import get_settings


class Storage(Protocol):
    def put_object(self, key: str, data: bytes, content_type: str) -> None: ...

    def get_object(self, key: str) -> bytes: ...

    def delete_object(self, key: str) -> None: ...

    def presigned_url(self, key: str, expires_seconds: int = 3600) -> str: ...


class MinioStorage:
    def __init__(self) -> None:
        settings = get_settings()
        self._bucket = settings.minio_bucket
        self._client = Minio(
            settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)

    def put_object(self, key: str, data: bytes, content_type: str) -> None:
        self._client.put_object(
            self._bucket, key, BytesIO(data), length=len(data), content_type=content_type
        )

    def delete_object(self, key: str) -> None:
        self._client.remove_object(self._bucket, key)

    def get_object(self, key: str) -> bytes:
        resp = self._client.get_object(self._bucket, key)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()

    def presigned_url(self, key: str, expires_seconds: int = 3600) -> str:
        from datetime import timedelta

        return self._client.presigned_get_object(
            self._bucket, key, expires=timedelta(seconds=expires_seconds)
        )


_storage: MinioStorage | None = None


def get_storage() -> Storage:
    """FastAPI依存注入用。テストでは差し替える。"""
    global _storage
    if _storage is None:
        _storage = MinioStorage()
    return _storage
