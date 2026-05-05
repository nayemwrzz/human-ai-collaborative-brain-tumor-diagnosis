from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.storage import StorageObjectRead


class CaseCreate(BaseModel):
    case_code: str
    patient_anonymized_id: str | None = None
    dataset_source: str | None = None
    external_dataset_case_id: str | None = None
    ground_truth_tumor_type_id: int | None = None
    ground_truth_grade_id: int | None = None
    notes: str | None = None
    metadata_json: dict = Field(default_factory=dict)


class CaseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_code: str
    patient_anonymized_id: str | None = None
    dataset_source: str | None = None
    status: str
    notes: str | None = None
    created_at: datetime


class CaseFileRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    case_id: UUID
    modality: str
    file_role: str
    is_primary: bool
    storage_object: StorageObjectRead


class CaseInfoRead(BaseModel):
    case_id: str = Field(serialization_alias="caseId")
    anonymized_patient_id: str | None = Field(default=None, serialization_alias="anonymizedPatientId")
    dataset_source: str | None = Field(default=None, serialization_alias="datasetSource")
    age_range: str | None = Field(default=None, serialization_alias="ageRange")
    sex: str = "Unknown"
    notes: str | None = None


class CaseFileForAssignmentRead(BaseModel):
    file_id: str = Field(serialization_alias="fileId")
    modality: str
    object_key: str = Field(serialization_alias="objectKey")
    file_name: str | None = Field(default=None, serialization_alias="fileName")
    download_url: str | None = Field(default=None, serialization_alias="downloadUrl")
