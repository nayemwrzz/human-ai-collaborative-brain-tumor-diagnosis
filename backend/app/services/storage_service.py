import hashlib
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.storage import StorageObject
from app.repositories.storage_repository import StorageRepository
from app.services.minio_service import MinioService


def file_extension(filename: str | None) -> str | None:
    if not filename:
        return None
    suffixes = Path(filename).suffixes
    if len(suffixes) >= 2 and suffixes[-2:] == [".nii", ".gz"]:
        return ".nii.gz"
    return suffixes[-1] if suffixes else None


class StorageService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = StorageRepository(db)
        self.minio = MinioService()

    def upload_file(
        self,
        *,
        file_data: bytes,
        object_key: str,
        content_type: str | None,
        original_filename: str | None,
        created_by_user_id: UUID | None,
        metadata_json: dict | None = None,
    ) -> StorageObject:
        bucket = self.repository.ensure_bucket_row(
            settings.MINIO_BUCKET_NAME,
            base_url=f"http://{settings.MINIO_ENDPOINT}",
        )
        checksum = hashlib.sha256(file_data).hexdigest()
        try:
            self.minio.upload_file(file_data, object_key, content_type)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"MinIO upload failed: {exc}",
            ) from exc

        return self.repository.create_storage_object(
            bucket_id=bucket.id,
            object_key=object_key,
            original_filename=original_filename,
            content_type=content_type,
            file_extension=file_extension(original_filename or object_key),
            file_size_bytes=len(file_data),
            checksum_sha256=checksum,
            created_by=created_by_user_id,
            metadata_json=metadata_json,
        )

    async def upload_uploadfile(
        self,
        upload_file: UploadFile,
        object_key: str,
        created_by_user_id: UUID | None,
        metadata_json: dict | None = None,
    ) -> StorageObject:
        file_data = await upload_file.read()
        return self.upload_file(
            file_data=file_data,
            object_key=object_key,
            content_type=upload_file.content_type,
            original_filename=upload_file.filename,
            created_by_user_id=created_by_user_id,
            metadata_json=metadata_json,
        )

    def get_presigned_download_url(self, object_key: str, expires_minutes: int = 60) -> str:
        return self.minio.get_presigned_download_url(object_key, expires_minutes)

    def get_presigned_upload_url(self, object_key: str, expires_minutes: int = 60) -> str:
        return self.minio.get_presigned_upload_url(object_key, expires_minutes)

    def object_exists(self, object_key: str) -> bool:
        return self.minio.object_exists(object_key)

    def delete_object(self, object_key: str) -> None:
        self.minio.delete_object(object_key)

    def soft_delete_storage_object(self, storage_object_id: UUID) -> None:
        storage_object = self.repository.get(storage_object_id)
        if storage_object is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Storage object not found")
        storage_object.is_deleted = True
        self.db.flush()
