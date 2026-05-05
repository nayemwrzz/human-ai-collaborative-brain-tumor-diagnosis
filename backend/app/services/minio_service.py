from datetime import timedelta
from io import BytesIO

from minio import Minio
from minio.error import S3Error

from app.core.config import settings


class MinioService:
    def get_client(self) -> Minio:
        return Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
        )

    def ensure_bucket_exists(self) -> None:
        client = self.get_client()
        if not client.bucket_exists(settings.MINIO_BUCKET_NAME):
            client.make_bucket(settings.MINIO_BUCKET_NAME)

    def upload_file(self, file_data: bytes, object_key: str, content_type: str | None) -> None:
        self.ensure_bucket_exists()
        self.get_client().put_object(
            settings.MINIO_BUCKET_NAME,
            object_key,
            BytesIO(file_data),
            length=len(file_data),
            content_type=content_type or "application/octet-stream",
        )

    def download_file(self, object_key: str) -> bytes:
        self.ensure_bucket_exists()
        response = self.get_client().get_object(settings.MINIO_BUCKET_NAME, object_key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def get_presigned_download_url(self, object_key: str, expires_minutes: int = 60) -> str:
        self.ensure_bucket_exists()
        return self.get_client().presigned_get_object(
            settings.MINIO_BUCKET_NAME,
            object_key,
            expires=timedelta(minutes=expires_minutes),
        )

    def get_presigned_upload_url(self, object_key: str, expires_minutes: int = 60) -> str:
        self.ensure_bucket_exists()
        return self.get_client().presigned_put_object(
            settings.MINIO_BUCKET_NAME,
            object_key,
            expires=timedelta(minutes=expires_minutes),
        )

    def object_exists(self, object_key: str) -> bool:
        try:
            self.get_client().stat_object(settings.MINIO_BUCKET_NAME, object_key)
            return True
        except S3Error:
            return False

    def delete_object(self, object_key: str) -> None:
        self.get_client().remove_object(settings.MINIO_BUCKET_NAME, object_key)
