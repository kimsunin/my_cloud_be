"""FastAPI 의존성 주입 도우미 모듈."""

from __future__ import annotations

from fastapi import Depends

from app.core.config import get_settings
from app.services.file_service import FileService
from app.auth.dependencies import get_current_user
from app.db.models import User


def get_file_service(current_user: User = Depends(get_current_user)) -> FileService:
    """사용자별 FileService 인스턴스를 제공합니다."""
    settings = get_settings()
    user_storage_path = settings.cloud_root_path / current_user.storage_path
    return FileService(user_storage_path)


