from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from pathlib import Path
from typing import BinaryIO

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text
from starlette.datastructures import Headers
from starlette.datastructures import UploadFile

from app.core.database import SessionLocal
from app.db.base import Base
from app.db import seed as db_seed
from app.models import ai, annotation, assignment, audit, case, diagnostic, lookup, metrics, segmentation, storage, user  # noqa: F401
from app.models.lookup import TumorType, WhoGrade
from app.models.user import User
from app.services.admin_service import AdminService
from app.services.minio_service import MinioService


DEFAULT_DATASET_NAME = "UTSW-GLIOMA"
DEFAULT_CASE_ROOT = Path(r"D:\UTSW-Glioma\UTSW-Glioma")
DEFAULT_TSV = Path(r"C:\Users\n45is\Downloads\UTSW_Glioma_Metadata-2-1.tsv")
FALLBACK_TSV = Path(r"..\Model Server\UTSW_Glioma_Metadata-2-1.tsv")
DEFAULT_LIMIT = 100
ACTIVE_GT_FILENAME = "tumorseg_FeTS.nii.gz"


class LocalUploadFile(UploadFile):
    def __init__(self, path: Path, handle: BinaryIO) -> None:
        super().__init__(
            file=handle,
            filename=path.name,
            headers=Headers({"content-type": "application/gzip"}),
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Reset PostgreSQL/MinIO if requested, then import UTSW glioma cases from local folders. "
            "Run from the backend directory."
        )
    )
    parser.add_argument("--case-root", type=Path, default=DEFAULT_CASE_ROOT, help="Folder containing BTxxxx case directories.")
    parser.add_argument("--metadata-tsv", type=Path, default=DEFAULT_TSV, help="UTSW metadata TSV with Tumor Type and Tumor Grade columns.")
    parser.add_argument("--dataset-name", default=DEFAULT_DATASET_NAME, help="Dataset name used in MinIO object keys.")
    parser.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="Number of cases to import.")
    parser.add_argument("--admin-email", default="admin@example.com", help="Admin user recorded as uploader.")
    parser.add_argument("--reset", action="store_true", help="Destructively clear PostgreSQL tables and the MinIO bucket before importing.")
    parser.add_argument(
        "--yes-i-understand-this-deletes-data",
        action="store_true",
        help="Required with --reset to confirm destructive deletion.",
    )
    return parser.parse_args()


def metadata_path(path: Path) -> Path:
    if path.exists():
        return path
    fallback = (Path(__file__).resolve().parents[2] / FALLBACK_TSV).resolve()
    if fallback.exists():
        return fallback
    raise FileNotFoundError(f"Metadata TSV not found: {path}")


def load_metadata(path: Path) -> dict[str, dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle, delimiter="\t")
        rows = {}
        for row in reader:
            subject_id = (row.get("Subject ID") or "").strip()
            if subject_id:
                rows[subject_id] = row
        return rows


def case_sort_key(path: Path) -> tuple[int, str]:
    suffix = path.name.removeprefix("BT")
    return (int(suffix) if suffix.isdigit() else sys.maxsize, path.name)


def selected_case_dirs(root: Path, limit: int, metadata: dict[str, dict[str, str]]) -> list[Path]:
    if not root.exists():
        raise FileNotFoundError(f"Case root does not exist: {root}")
    candidates = [path for path in root.iterdir() if path.is_dir() and path.name in metadata]
    return sorted(candidates, key=case_sort_key)[:limit]


def tumor_code(row: dict[str, str]) -> str:
    raw = (row.get("Tumor Type") or "").strip().upper()
    if raw.startswith("ASTROCYTOMA"):
        return "ASTROCYTOMA"
    if raw.startswith("OLIGOASTROCYTOMA"):
        return "OLIGOASTROCYTOMA"
    if raw.startswith("OLIGODENDROGLIOMA"):
        return "OLIGODENDROGLIOMA"
    if raw == "GLIOBLASTOMA":
        return "GLIOBLASTOMA"
    if "GLIOMA" in raw:
        return "GLIOMA"
    if raw == "OTHER":
        return "OTHER"
    return raw.replace(" ", "_").replace("-", "_").replace(",", "")


def grade_code(row: dict[str, str]) -> str:
    raw = (row.get("Tumor Grade") or "").strip().upper()
    aliases = {
        "2": "GRADE_2",
        "II": "GRADE_2",
        "GRADE 2": "GRADE_2",
        "GRADE II": "GRADE_2",
        "3": "GRADE_3",
        "III": "GRADE_3",
        "GRADE 3": "GRADE_3",
        "GRADE III": "GRADE_3",
        "4": "GRADE_4",
        "IV": "GRADE_4",
        "GRADE 4": "GRADE_4",
        "GRADE IV": "GRADE_4",
    }
    return aliases.get(raw, "UNKNOWN")


def required_lookup_ids(db, row: dict[str, str]) -> tuple[int, int]:
    tumor = db.scalar(select(TumorType).where(TumorType.code == tumor_code(row)))
    grade = db.scalar(select(WhoGrade).where(WhoGrade.code == grade_code(row)))
    if tumor is None:
        raise ValueError(f"Unsupported tumor type for row {row.get('Subject ID')}: {row.get('Tumor Type')}")
    if grade is None:
        raise ValueError(f"Unsupported WHO grade for row {row.get('Subject ID')}: {row.get('Tumor Grade')}")
    return tumor.id, grade.id


def reset_postgres(db) -> None:
    table_names = [f'"{table.name}"' for table in Base.metadata.sorted_tables]
    if table_names:
        db.execute(text(f"TRUNCATE {', '.join(table_names)} RESTART IDENTITY CASCADE"))
        db.commit()


def reset_minio_bucket() -> None:
    service = MinioService()
    service.ensure_bucket_exists()
    client = service.get_client()
    bucket_name = service_settings_bucket()
    for obj in client.list_objects(bucket_name, recursive=True):
        client.remove_object(bucket_name, obj.object_name)


def service_settings_bucket() -> str:
    from app.core.config import settings

    return settings.MINIO_BUCKET_NAME


def case_files(case_dir: Path) -> list[Path]:
    return sorted(path for path in case_dir.iterdir() if path.is_file() and (path.name.endswith(".nii") or path.name.endswith(".nii.gz")))


async def upload_case(db, admin: User, case_dir: Path, row: dict[str, str], dataset_name: str) -> None:
    paths = case_files(case_dir)
    if not paths:
        raise ValueError(f"No NIfTI files found in {case_dir}")
    if not (case_dir / ACTIVE_GT_FILENAME).exists():
        raise ValueError(f"{case_dir.name} is missing required active GT file {ACTIVE_GT_FILENAME}")
    tumor_type_id, who_grade_id = required_lookup_ids(db, row)
    handles: list[BinaryIO] = []
    uploads: list[LocalUploadFile] = []
    try:
        for path in paths:
            handle = path.open("rb")
            handles.append(handle)
            uploads.append(LocalUploadFile(path, handle))
        await AdminService(db).upload_patient(
            dataset_name=dataset_name,
            patient_id=case_dir.name,
            tumor_type_id=tumor_type_id,
            who_grade_id=who_grade_id,
            notes=(
                f"Imported from UTSW TSV. Tumor Type={row.get('Tumor Type')}; "
                f"Tumor Grade={row.get('Tumor Grade')}."
            ),
            active_ground_truth_filename=ACTIVE_GT_FILENAME,
            duplicate_strategy="ERROR",
            files=uploads,
            user=admin,
        )
    finally:
        for handle in handles:
            handle.close()


async def run_import(args: argparse.Namespace) -> None:
    metadata = load_metadata(metadata_path(args.metadata_tsv))
    case_dirs = selected_case_dirs(args.case_root, args.limit, metadata)
    if not case_dirs:
        raise RuntimeError("No case folders matched the TSV metadata.")

    with SessionLocal() as db:
        if args.reset:
            if not args.yes_i_understand_this_deletes_data:
                raise RuntimeError("Use --yes-i-understand-this-deletes-data with --reset.")
            print("Resetting PostgreSQL tables...")
            reset_postgres(db)
            print("Resetting MinIO bucket...")
            reset_minio_bucket()

        db_seed.seed_lookups(db)
        db.commit()
        db_seed.seed_users(db)
        db.commit()
        db_seed.seed_storage_bucket(db)
        db.commit()

        admin = db.scalar(select(User).where(User.email == args.admin_email))
        if admin is None:
            raise RuntimeError(f"Admin user not found after seed: {args.admin_email}")

        imported = 0
        failed: list[tuple[str, str]] = []
        for index, case_dir in enumerate(case_dirs, start=1):
            try:
                print(f"[{index}/{len(case_dirs)}] Importing {case_dir.name}...")
                await upload_case(db, admin, case_dir, metadata[case_dir.name], args.dataset_name)
                imported += 1
            except Exception as exc:
                db.rollback()
                failed.append((case_dir.name, str(exc)))
                print(f"FAILED {case_dir.name}: {exc}")

        print(f"Import complete. Imported={imported}, Failed={len(failed)}")
        if failed:
            print("Failures:")
            for case_id, reason in failed:
                print(f"- {case_id}: {reason}")


def main() -> None:
    asyncio.run(run_import(parse_args()))


if __name__ == "__main__":
    main()
