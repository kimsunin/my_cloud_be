from pathlib import Path
from typing import Union
from urllib.parse import unquote

from fastapi import APIRouter, Depends

from app.api.dependencies import get_file_service
from app.api.base import execute_file_operation
from app.services.file_service import FileService
from app.schemas.file_schema import DirectoryResponse, FileContentResponse
from app.utils.response import APIError

router = APIRouter()


@router.get("", response_model=DirectoryResponse)
@router.get("/", response_model=DirectoryResponse)
async def browse_root(
    file_service: FileService = Depends(get_file_service),
):
    """루트 디렉토리를 탐색합니다. (슬래시 있거나 없거나 모두 허용)"""
    return await execute_file_operation(
        file_service,
        lambda fs: fs.browse_directory(""),
        "루트 디렉토리를 찾을 수 없거나 접근할 수 없습니다."
    )


@router.get("/{path:path}", response_model=Union[DirectoryResponse, FileContentResponse])
async def browse_path(
    path: str,
    file_service: FileService = Depends(get_file_service),
):
    """경로에 따라 디렉토리를 탐색하거나 파일 내용을 반환합니다."""
    decoded_path = unquote(path)
    
    # 디렉토리 탐색 시도
    directory_result = file_service.browse_directory(decoded_path)
    if directory_result is not None:
        return directory_result

    # 파일 내용 조회 시도
    file_content = file_service.read_file_content(decoded_path)
    if file_content is not None:
        parent_path = str(Path(decoded_path).parent)
        directory_path = parent_path if parent_path != "." else ""
        directory_result = file_service.browse_directory(directory_path)
        
        if directory_result is None:
            return file_content
            
        directory_result.path = directory_path if directory_path else "."
        directory_result.selected_file = file_content
        return directory_result

    raise APIError.not_found("항목을 찾을 수 없거나 접근할 수 없습니다.")

