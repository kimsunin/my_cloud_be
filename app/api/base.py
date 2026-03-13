"""API 라우터 공통 기능 모듈."""

from typing import Optional, TypeVar, Callable
from fastapi import Depends

from app.services.file_service import FileService
from app.api.dependencies import get_file_service
from app.utils.response import APIError

T = TypeVar('T')


async def execute_file_operation(
    file_service: FileService,
    operation: Callable[[FileService], Optional[T]],
    not_found_message: str = "요청한 항목을 찾을 수 없거나 접근할 수 없습니다."
) -> T:
    """
    파일 서비스 작업을 실행하고 결과를 반환합니다.
    
    Args:
        file_service: 파일 서비스 인스턴스
        operation: 실행할 작업 함수
        not_found_message: 항목을 찾을 수 없을 때 표시할 메시지
        
    Returns:
        작업 결과
        
    Raises:
        HTTPException: 작업이 실패한 경우
    """
    result = operation(file_service)
    if result is None:
        raise APIError.not_found(not_found_message)
    return result

