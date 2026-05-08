from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    PROJECT_NAME: str = "MRI Helper Research Platform"
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    DATABASE_URL: str = "postgresql+psycopg://brain_tumor_user:brain_tumor_password@localhost:5432/brain_tumor_db"

    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin123"
    MINIO_BUCKET_NAME: str = "brain-tumor-platform"
    MINIO_SECURE: bool = False

    REDIS_URL: str = "redis://localhost:6379/0"

    JWT_SECRET_KEY: str = Field(default="change_this_secret")
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    ANNOTATION_SLICE_INDICES: list[int] = [55, 60, 65, 70, 75, 80, 85, 90, 95, 100]
    ANNOTATION_SLICE_START: int = 55
    ANNOTATION_SLICE_END: int = 100

    AI_API_BASE_URL: str = "http://127.0.0.1:8002"
    AI_API_TIMEOUT_SECONDS: int = 300

    APP_ENV: str = "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
