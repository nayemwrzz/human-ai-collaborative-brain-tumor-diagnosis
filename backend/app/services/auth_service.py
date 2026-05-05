from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, verify_password
from app.repositories.user_repository import UserRepository
from app.schemas.auth import LoginRequest, LoginResponse
from app.schemas.user import UserRead


class AuthService:
    def login(self, db: Session, payload: LoginRequest) -> LoginResponse:
        user = UserRepository(db).get_by_email(payload.email)
        if user is None or not verify_password(payload.password, user.password_hash):
            if user is not None:
                user.failed_login_attempts += 1
                db.commit()
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
        if user.status.code != "ACTIVE":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User is not active")

        user.failed_login_attempts = 0
        user.last_login_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(user)
        token = create_access_token(user.id)
        return LoginResponse(
            access_token=token,
            user=UserRead(id=user.id, email=user.email, full_name=user.full_name, role=user.role.code),
        )
