"""공통 API 응답 유틸리티."""

from typing import Any, Dict, Optional
from fastapi import HTTPException, status


class APIError:
    """표준화된 API 에러 응답 생성기."""
    
    @staticmethod
    def not_found(detail: str = "요청한 항목을 찾을 수 없습니다.") -> HTTPException:
        """404 Not Found 에러를 생성합니다."""
        return HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=detail
        )
    
    @staticmethod
    def bad_request(detail: str = "잘못된 요청입니다.") -> HTTPException:
        """400 Bad Request 에러를 생성합니다."""
        return HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=detail
        )
    
    @staticmethod
    def forbidden(detail: str = "접근 권한이 없습니다.") -> HTTPException:
        """403 Forbidden 에러를 생성합니다."""
        return HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=detail
        )
    
    @staticmethod
    def internal_error(detail: str = "서버 내부 오류가 발생했습니다.") -> HTTPException:
        """500 Internal Server Error를 생성합니다."""
        return HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=detail
        )


def success_response(
    message: str,
    data: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """성공 응답을 생성합니다."""
    response = {"success": True, "message": message}
    if data:
        response.update(data)
    return response

