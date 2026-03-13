from urllib.parse import unquote
from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_file_service
from app.api.base import execute_file_operation
from app.services.file_service import FileService
from app.schemas.file_schema import FileContentResponse

router = APIRouter()


@router.get("/{path:path}", response_model=FileContentResponse)
async def read_file_content(
    path: str,
    encoding: str = Query("utf-8", description="파일을 읽을 문자 인코딩"),
    max_bytes: int = Query(
        1024 * 1024,
        ge=1,
        le=5 * 1024 * 1024,
        description="읽어올 최대 바이트 수"
    ),
    file_service: FileService = Depends(get_file_service),
):
    """파일 내용을 텍스트로 반환합니다."""
    # URL 디코딩
    decoded_path = unquote(path)
    
    return await execute_file_operation(
        file_service,
        lambda fs: fs.read_file_content(decoded_path, encoding=encoding, max_bytes=max_bytes),
        "파일을 읽을 수 없거나 존재하지 않습니다."
    )
