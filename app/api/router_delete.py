from urllib.parse import unquote
from fastapi import APIRouter, Depends

from app.api.dependencies import get_file_service
from app.api.base import execute_file_operation
from app.services.file_service import FileService
from app.schemas.file_schema import FileDeleteResponse

router = APIRouter()


@router.delete("/{path:path}", response_model=FileDeleteResponse)
async def delete_path(
    path: str,
    file_service: FileService = Depends(get_file_service),
):
    """
    파일 또는 디렉토리를 삭제합니다.
    
    Args:
        path: 삭제할 경로 (상대 경로)
        
    Returns:
        FileDeleteResponse: 삭제 결과 정보
    """
    # URL 디코딩
    decoded_path = unquote(path)
    
    result = await execute_file_operation(
        file_service,
        lambda fs: fs.delete_path(decoded_path),
        "삭제할 항목을 찾을 수 없거나 접근할 수 없습니다."
    )
    
    return FileDeleteResponse(**result)

