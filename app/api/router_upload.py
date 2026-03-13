from urllib.parse import unquote
from fastapi import APIRouter, Depends, File, UploadFile

from app.api.dependencies import get_file_service
from app.api.base import execute_file_operation
from app.services.file_service import FileService
from app.schemas.file_schema import FileUploadResponse
from app.utils.response import APIError

router = APIRouter()


@router.put("/upload", response_model=FileUploadResponse)
@router.put("/upload/", response_model=FileUploadResponse)
async def upload_file_root(
    file: UploadFile = File(...),
    file_service: FileService = Depends(get_file_service),
):
    """
    루트 디렉토리에 파일을 업로드하고 저장합니다.
    
    Args:
        file: 업로드할 파일
        
    Returns:
        FileUploadResponse: 업로드 결과 정보
    """
    result = await execute_file_operation(
        file_service,
        lambda fs: fs.save_file("", file),
        "파일 저장에 실패했습니다. 파일 이름을 확인해주세요."
    )
    
    return FileUploadResponse(**result)


@router.put("/upload/{path:path}", response_model=FileUploadResponse)
async def upload_file(
    path: str,
    file: UploadFile = File(...),
    file_service: FileService = Depends(get_file_service),
):
    """
    파일을 업로드하고 저장합니다.
    
    Args:
        path: 저장할 파일의 경로 (상대 경로 또는 디렉토리)
        file: 업로드할 파일
        
    Returns:
        FileUploadResponse: 업로드 결과 정보
    """
    # URL 디코딩
    decoded_path = unquote(path)
    
    result = await execute_file_operation(
        file_service,
        lambda fs: fs.save_file(decoded_path, file),
        "파일 저장에 실패했습니다. 경로와 파일 이름을 확인해주세요."
    )
    
    return FileUploadResponse(**result)

