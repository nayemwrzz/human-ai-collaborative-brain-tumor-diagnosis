from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(func.lower(User.email) == email.lower(), User.deleted_at.is_(None)))

    def get_by_id(self, user_id: UUID) -> User | None:
        return self.db.get(User, user_id)
