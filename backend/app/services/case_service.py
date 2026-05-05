from uuid import UUID

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.case import Case, CaseFile
from app.models.segmentation import SegmentationVersion
from app.models.user import User
from app.repositories.case_repository import CaseRepository
from app.repositories.lookup_repository import LookupRepository
from app.repositories.segmentation_repository import SegmentationRepository
from app.schemas.case import CaseCreate, CaseFileRead, CaseRead
from app.services.storage_service import StorageService


class CaseService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.case_repository = CaseRepository(db)
        self.lookup_repository = LookupRepository(db)
        self.segmentation_repository = SegmentationRepository(db)
        self.storage_service = StorageService(db)

    def create_case(self, payload: CaseCreate, user: User) -> CaseRead:
        status_row = self.lookup_repository.case_status_by_code("READY")
        if status_row is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Case status lookup missing")
        case = Case(
            case_code=payload.case_code,
            patient_anonymized_id=payload.patient_anonymized_id,
            dataset_source=payload.dataset_source,
            external_dataset_case_id=payload.external_dataset_case_id,
            status_id=status_row.id,
            ground_truth_tumor_type_id=payload.ground_truth_tumor_type_id,
            ground_truth_grade_id=payload.ground_truth_grade_id,
            notes=payload.notes,
            created_by=user.id,
            metadata_json=payload.metadata_json,
        )
        try:
            self.case_repository.create(case)
            self.db.commit()
            self.db.refresh(case)
        except IntegrityError as exc:
            self.db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Case code already exists") from exc
        return self._case_read(case)

    async def upload_case_file(
        self,
        *,
        case_id: UUID,
        modality: str,
        upload_file: UploadFile,
        user: User,
    ) -> CaseFileRead:
        case = self.case_repository.get(case_id)
        if case is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Case not found")
        modality_row = self.lookup_repository.modality_by_code(modality)
        if modality_row is None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid modality")

        object_key = self._case_file_object_key(case.case_code, modality)
        storage_object = None
        try:
            storage_object = await self.storage_service.upload_uploadfile(
                upload_file,
                object_key,
                user.id,
                metadata_json={"case_id": str(case.id), "modality": modality},
            )
            case_file = self.case_repository.add_case_file(
                CaseFile(
                    case_id=case.id,
                    modality_type_id=modality_row.id,
                    storage_object_id=storage_object.id,
                    file_role="GROUND_TRUTH" if modality == "SEG_GT" else "INPUT",
                    is_primary=modality in {"FLAIR", "T1CE"},
                )
            )

            if modality == "SEG_GT":
                source_type = self.lookup_repository.segmentation_source_by_code("IMPORTED_GT")
                if source_type is None:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail="Segmentation source lookup missing",
                    )
                self.segmentation_repository.create(
                    SegmentationVersion(
                        case_id=case.id,
                        source_type_id=source_type.id,
                        storage_object_id=storage_object.id,
                        is_reference=True,
                        is_active_reference=True,
                        is_approved=True,
                        save_reason="ground_truth_import",
                    )
                )

            self.db.commit()
            self.db.refresh(case_file)
            return CaseFileRead(
                id=case_file.id,
                case_id=case_file.case_id,
                modality=modality_row.code,
                file_role=case_file.file_role,
                is_primary=case_file.is_primary,
                storage_object=storage_object,
            )
        except Exception:
            self.db.rollback()
            if storage_object is not None:
                try:
                    self.storage_service.delete_object(storage_object.object_key)
                except Exception:
                    pass
            raise

    @staticmethod
    def _case_file_object_key(case_code: str, modality: str) -> str:
        if modality == "SEG_GT":
            return f"cases/{case_code}/ground_truth/segmentation.nii.gz"
        return f"cases/{case_code}/modalities/{modality.lower()}.nii.gz"

    @staticmethod
    def _case_read(case: Case) -> CaseRead:
        return CaseRead(
            id=case.id,
            case_code=case.case_code,
            patient_anonymized_id=case.patient_anonymized_id,
            dataset_source=case.dataset_source,
            status=case.status.code,
            notes=case.notes,
            created_at=case.created_at,
        )
