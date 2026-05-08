from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.assignment import Assignment
from app.models.case import Case, CaseFile
from app.models.lookup import (
    AssignmentStatus,
    CaseStatus,
    ModalityType,
    Role,
    SegmentationSourceType,
    StudyArm,
    TumorType,
    UserStatus,
    WhoGrade,
)
from app.models.storage import StorageBucket
from app.models.storage import StorageObject
from app.models.user import User
from app.services.minio_service import MinioService
from app.services.storage_service import StorageService


def upsert_lookup(db, model, values: list[dict]) -> None:
    next_id = int(db.scalar(select(func.max(model.id))) or 0) + 1
    for value in values:
        row = db.scalar(select(model).where(model.code == value["code"]))
        if row is None:
            row = model(id=next_id, **value)
            next_id += 1
            db.add(row)
        else:
            for key, item in value.items():
                setattr(row, key, item)


def seed_lookups(db) -> None:
    upsert_lookup(
        db,
        Role,
        [
            {"code": "ADMIN", "name": "Admin", "description": "System administrator"},
            {"code": "EXPERT", "name": "Expert", "description": "Manual expert annotator"},
            {"code": "AI_POWERED_EXPERT", "name": "AI-powered expert", "description": "Expert with AI assistance"},
            {"code": "RESEARCHER", "name": "Researcher", "description": "Research and analysis access"},
            {"code": "REVIEWER", "name": "Reviewer", "description": "Review access"},
            {"code": "VIEWER", "name": "Viewer", "description": "Read-only access"},
        ],
    )
    upsert_lookup(
        db,
        UserStatus,
        [
            {"code": "ACTIVE", "name": "Active"},
            {"code": "DISABLED", "name": "Disabled"},
            {"code": "PENDING", "name": "Pending"},
            {"code": "LOCKED", "name": "Locked"},
        ],
    )
    upsert_lookup(
        db,
        CaseStatus,
        [
            {"code": "DRAFT", "name": "Draft"},
            {"code": "READY", "name": "Ready"},
            {"code": "ASSIGNED", "name": "Assigned"},
            {"code": "IN_PROGRESS", "name": "In progress"},
            {"code": "SUBMITTED", "name": "Submitted"},
            {"code": "COMPLETED", "name": "Completed"},
            {"code": "EXCLUDED", "name": "Excluded"},
            {"code": "ARCHIVED", "name": "Archived"},
        ],
    )
    upsert_lookup(
        db,
        StudyArm,
        [
            {"code": "MANUAL_ONLY", "name": "Manual only", "ai_visible": False, "description": "No AI outputs visible"},
            {"code": "AI_ASSISTED", "name": "AI assisted", "ai_visible": True, "description": "AI outputs may be visible"},
            {"code": "AI_ONLY", "name": "AI only", "ai_visible": True, "description": "AI baseline"},
            {"code": "REVIEW_GT", "name": "Review ground truth", "ai_visible": False, "description": "Ground truth review"},
        ],
    )
    upsert_lookup(
        db,
        ModalityType,
        [
            {"code": "FLAIR", "name": "FLAIR"},
            {"code": "T1CE", "name": "T1CE"},
            {"code": "T1", "name": "T1"},
            {"code": "T2", "name": "T2"},
            {"code": "SEG_GT", "name": "Ground truth segmentation"},
            {"code": "SEG_AI", "name": "AI segmentation"},
            {"code": "SEG_HUMAN", "name": "Human segmentation"},
            {"code": "OTHER", "name": "Other"},
        ],
    )
    upsert_lookup(
        db,
        TumorType,
        [
            {"code": "GLIOMA", "name": "Glioma", "is_active": True, "description": None},
            {"code": "ASTROCYTOMA", "name": "Astrocytoma", "is_active": True, "description": "AI model glioma subtype"},
            {"code": "GLIOBLASTOMA", "name": "Glioblastoma", "is_active": True, "description": "AI model glioma subtype"},
            {"code": "OLIGOASTROCYTOMA", "name": "Oligoastrocytoma", "is_active": True, "description": "AI model glioma subtype"},
            {"code": "OLIGODENDROGLIOMA", "name": "Oligodendroglioma", "is_active": True, "description": "AI model glioma subtype"},
            {"code": "MENINGIOMA", "name": "Meningioma", "is_active": True, "description": None},
            {"code": "PITUITARY", "name": "Pituitary", "is_active": True, "description": None},
            {"code": "OTHER", "name": "Other", "is_active": True, "description": None},
        ],
    )
    upsert_lookup(
        db,
        WhoGrade,
        [
            {"code": "GRADE_2", "name": "Grade 2", "numeric_grade": 2, "description": None},
            {"code": "GRADE_3", "name": "Grade 3", "numeric_grade": 3, "description": None},
            {"code": "GRADE_4", "name": "Grade 4", "numeric_grade": 4, "description": None},
            {"code": "UNKNOWN", "name": "Unknown", "numeric_grade": None, "description": None},
        ],
    )
    upsert_lookup(
        db,
        AssignmentStatus,
        [
            {"code": "ASSIGNED", "name": "Assigned"},
            {"code": "IN_PROGRESS", "name": "In progress"},
            {"code": "SUBMITTED", "name": "Submitted"},
            {"code": "APPROVED", "name": "Approved"},
            {"code": "REJECTED", "name": "Rejected"},
            {"code": "CANCELLED", "name": "Cancelled"},
        ],
    )
    upsert_lookup(
        db,
        SegmentationSourceType,
        [
            {"code": "HUMAN_MANUAL", "name": "Human manual"},
            {"code": "HUMAN_EDITED_AI", "name": "Human edited AI"},
            {"code": "AI_INITIAL", "name": "AI initial"},
            {"code": "IMPORTED_GT", "name": "Imported ground truth"},
            {"code": "CONSENSUS_GT", "name": "Consensus ground truth"},
            {"code": "AUTOSAVE", "name": "Autosave"},
        ],
    )


def seed_users(db) -> None:
    active = db.scalar(select(UserStatus).where(UserStatus.code == "ACTIVE"))
    roles = {role.code: role for role in db.scalars(select(Role))}
    users = [
        ("admin@example.com", "Admin User", "ADMIN"),
        ("expert@example.com", "Dr. Expert User", "EXPERT"),
        ("ai-expert@example.com", "Dr. AI Expert User", "AI_POWERED_EXPERT"),
    ]
    for email, full_name, role_code in users:
        existing = db.scalar(select(User).where(User.email == email))
        if existing is None:
            db.add(
                User(
                    email=email,
                    password_hash=hash_password("password123"),
                    full_name=full_name,
                    role_id=roles[role_code].id,
                    status_id=active.id,
                    institution="Demo Research Hospital",
                    department="Radiology",
                    timezone="Asia/Dhaka",
                )
            )


def seed_storage_bucket(db) -> None:
    bucket = db.scalar(select(StorageBucket).where(StorageBucket.bucket_name == settings.MINIO_BUCKET_NAME))
    if bucket is None:
        db.add(StorageBucket(bucket_name=settings.MINIO_BUCKET_NAME, base_url=f"http://{settings.MINIO_ENDPOINT}"))
    try:
        MinioService().ensure_bucket_exists()
    except Exception as exc:
        print(f"Warning: MinIO bucket could not be created now: {exc}")


def seed_demo_case_and_assignment(db) -> None:
    ready = db.scalar(select(CaseStatus).where(CaseStatus.code == "READY"))
    glioma = db.scalar(select(TumorType).where(TumorType.code == "GLIOMA"))
    grade_4 = db.scalar(select(WhoGrade).where(WhoGrade.code == "GRADE_4"))
    admin = db.scalar(select(User).where(User.email == "admin@example.com"))
    expert = db.scalar(select(User).where(User.email == "expert@example.com"))
    manual_only = db.scalar(select(StudyArm).where(StudyArm.code == "MANUAL_ONLY"))
    assigned = db.scalar(select(AssignmentStatus).where(AssignmentStatus.code == "ASSIGNED"))

    case = db.scalar(select(Case).where(Case.case_code == "CASE_001"))
    if case is None:
        case = Case(
            case_code="CASE_001",
            patient_anonymized_id="PAT-DEMO-001",
            dataset_source="Demo seed data",
            status_id=ready.id,
            ground_truth_tumor_type_id=glioma.id,
            ground_truth_grade_id=grade_4.id,
            notes="Demo metadata only. Upload real FLAIR/T1CE/SEG_GT files through admin endpoints.",
            created_by=admin.id if admin else None,
        )
        db.add(case)
        db.flush()

    seed_demo_modalities(db, case, admin)

    if expert and manual_only and assigned:
        existing_assignment = db.scalar(
            select(Assignment).where(
                Assignment.case_id == case.id,
                Assignment.user_id == expert.id,
                Assignment.study_arm_id == manual_only.id,
                Assignment.cancelled_at.is_(None),
            )
        )
        if existing_assignment is None:
            db.add(
                Assignment(
                    case_id=case.id,
                    user_id=expert.id,
                    study_arm_id=manual_only.id,
                    status_id=assigned.id,
                    assigned_by=admin.id if admin else None,
                    blinded_to_ai=True,
                    blinded_to_ground_truth=True,
                )
            )


def seed_demo_modalities(db, case: Case, admin: User | None) -> None:
    storage_service = StorageService(db)
    for modality_code in ["FLAIR", "T1CE"]:
        modality = db.scalar(select(ModalityType).where(ModalityType.code == modality_code))
        existing_case_file = db.scalar(
            select(CaseFile).where(CaseFile.case_id == case.id, CaseFile.modality_type_id == modality.id)
        )
        if existing_case_file is not None:
            continue

        object_key = f"cases/{case.case_code}/modalities/{modality_code.lower()}.nii.gz"
        storage_object = db.scalar(select(StorageObject).where(StorageObject.object_key == object_key))
        if storage_object is None:
            try:
                storage_object = storage_service.upload_file(
                    file_data=f"placeholder {modality_code} NIfTI bytes for local demo only".encode("utf-8"),
                    object_key=object_key,
                    content_type="application/gzip",
                    original_filename=f"{case.case_code}_{modality_code}.nii.gz",
                    created_by_user_id=admin.id if admin else None,
                    metadata_json={"seed_placeholder": True, "modality": modality_code},
                )
            except Exception as exc:
                print(f"Warning: could not upload demo {modality_code} placeholder to MinIO: {exc}")
                return

        db.add(
            CaseFile(
                case_id=case.id,
                modality_type_id=modality.id,
                storage_object_id=storage_object.id,
                file_role="INPUT",
                is_primary=True,
            )
        )


def main() -> None:
    with SessionLocal() as db:
        seed_lookups(db)
        db.commit()
        seed_users(db)
        seed_storage_bucket(db)
        seed_demo_case_and_assignment(db)
        db.commit()
    print("Seed complete.")


if __name__ == "__main__":
    main()
