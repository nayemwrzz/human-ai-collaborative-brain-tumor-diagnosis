from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class StorageObjectRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    bucket_id: int
    object_key: str
    original_filename: str | None = None
    content_type: str | None = None
    file_size_bytes: int | None = None
    created_at: datetime


class PresignedUrlResponse(BaseModel):
    storage_object_id: UUID = Field(serialization_alias="storage_object_id")
    download_url: str = Field(serialization_alias="download_url")
    expires_in_seconds: int = Field(serialization_alias="expires_in_seconds")
    # Backward-compatible aliases used by the existing frontend API type.
    file_id: UUID = Field(serialization_alias="fileId")
    download_url_camel: str = Field(serialization_alias="downloadUrl")
    expires_in_seconds_camel: int = Field(serialization_alias="expiresInSeconds")
