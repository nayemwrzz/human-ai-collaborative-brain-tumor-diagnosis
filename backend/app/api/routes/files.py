from uuid import UUID
from io import BytesIO

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.storage import PresignedUrlResponse
from app.services.file_service import FileService

router = APIRouter()


@router.get("/{file_id}/download-url", response_model=PresignedUrlResponse, response_model_by_alias=True)
def get_download_url(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PresignedUrlResponse:
    return FileService(db).get_download_url(file_id, current_user)


@router.get("/{file_id}/content")
def get_file_content(
    file_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    content = FileService(db).get_content(file_id, current_user)
    headers = {}
    if content.filename:
        headers["Content-Disposition"] = f'inline; filename="{content.filename}"'
    return StreamingResponse(BytesIO(content.data), media_type=content.content_type, headers=headers)
