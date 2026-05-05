import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.user import User
from app.services.minio_service import MinioService


def main() -> None:
    with SessionLocal() as db:
        db.execute(text("select 1"))
        users = list(db.scalars(select(User).where(User.email.in_(["admin@example.com", "expert@example.com", "ai-expert@example.com"]))))
        print(f"database: ok")
        print(f"seed_users: {len(users)}/3")

    minio = MinioService()
    minio.ensure_bucket_exists()
    print(f"minio: ok")
    print(f"bucket: {settings.MINIO_BUCKET_NAME}")


if __name__ == "__main__":
    main()
