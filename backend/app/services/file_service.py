from uuid import UUID
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.assignment_repository import AssignmentRepository
from app.repositories.case_repository import CaseRepository
from app.repositories.segmentation_repository import SegmentationRepository
from app.repositories.storage_repository import StorageRepository
from app.schemas.storage import PresignedUrlResponse
from app.services.storage_service import StorageService


@dataclass(frozen=True)
class FileContent:
    data: bytes
    content_type: str
    filename: str | None


class FileService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.storage_repository = StorageRepository(db)
        self.case_repository = CaseRepository(db)
        self.assignment_repository = AssignmentRepository(db)
        self.segmentation_repository = SegmentationRepository(db)
        self.storage_service = StorageService(db)

    def get_download_url(self, storage_object_id: UUID, user: User) -> PresignedUrlResponse:
        storage_object = self.storage_repository.get(storage_object_id)
        if storage_object is None or storage_object.is_deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
        if not self._can_access_storage_object(storage_object_id, user):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="File access denied")

        url = self.storage_service.get_presigned_download_url(storage_object.object_key, expires_minutes=60)
        return PresignedUrlResponse(
            storage_object_id=storage_object.id,
            download_url=url,
            expires_in_seconds=3600,
            file_id=storage_object.id,
            download_url_camel=url,
            expires_in_seconds_camel=3600,
        )

    def get_content(self, storage_object_id: UUID, user: User) -> FileContent:
        storage_object = self.storage_repository.get(storage_object_id)
        if storage_object is None or storage_object.is_deleted:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="File not found")
        if not self._can_access_storage_object(storage_object_id, user):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="File access denied")
        return FileContent(
            data=self.storage_service.minio.download_file(storage_object.object_key),
            content_type=storage_object.content_type or "application/octet-stream",
            filename=storage_object.original_filename,
        )

    def _can_access_storage_object(self, storage_object_id: UUID, user: User) -> bool:
        if user.role.code in {"ADMIN", "RESEARCHER"}:
            return True

        case_file = self.case_repository.get_case_file_by_storage_object(storage_object_id)
        if case_file is not None:
            if case_file.modality_type.code == "SEG_GT":
                return False
            return any(assignment.case_id == case_file.case_id for assignment in self.assignment_repository.list_for_user(user.id))

        segmentation = self.segmentation_repository.get_by_storage_object(storage_object_id)
        if segmentation is not None:
            if segmentation.is_reference:
                return False
            assignment = segmentation.assignment
            return assignment is not None and assignment.user_id == user.id

        return False
