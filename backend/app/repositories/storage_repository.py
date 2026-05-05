from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.storage import StorageBucket, StorageObject


class StorageRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_bucket_by_name(self, bucket_name: str) -> StorageBucket | None:
        return self.db.scalar(select(StorageBucket).where(StorageBucket.bucket_name == bucket_name))

    def ensure_bucket_row(self, bucket_name: str, base_url: str | None = None) -> StorageBucket:
        bucket = self.get_bucket_by_name(bucket_name)
        if bucket:
            return bucket
        bucket = StorageBucket(bucket_name=bucket_name, base_url=base_url)
        self.db.add(bucket)
        self.db.flush()
        return bucket

    def create_storage_object(
        self,
        *,
        bucket_id: int,
        object_key: str,
        original_filename: str | None,
        content_type: str | None,
        file_extension: str | None,
        file_size_bytes: int | None,
        checksum_sha256: str | None,
        created_by: UUID | None,
        metadata_json: dict | None = None,
    ) -> StorageObject:
        storage_object = StorageObject(
            bucket_id=bucket_id,
            object_key=object_key,
            original_filename=original_filename,
            content_type=content_type,
            file_extension=file_extension,
            file_size_bytes=file_size_bytes,
            checksum_sha256=checksum_sha256,
            created_by=created_by,
            metadata_json=metadata_json or {},
        )
        self.db.add(storage_object)
        self.db.flush()
        return storage_object

    def get(self, storage_object_id: UUID) -> StorageObject | None:
        return self.db.get(StorageObject, storage_object_id)

    def get_active_by_object_key(self, object_key: str) -> StorageObject | None:
        return self.db.scalar(
            select(StorageObject).where(
                StorageObject.object_key == object_key,
                StorageObject.is_deleted.is_(False),
            )
        )
