"""사용자 관련 스키마 (Google OAuth 전용)"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, EmailStr, Field


class UserBase(BaseModel):
    """사용자 기본 스키마"""
    email: EmailStr
    username: str


class UserCreate(UserBase):
    """
    사용자 생성 스키마 (Google OAuth 전용)
    
    Google에서 받은 정보로 신규 사용자를 생성합니다.
    """
    google_id: str = Field(..., description="Google 사용자 고유 ID")
    profile_picture: Optional[str] = Field(None, description="프로필 사진 URL")


class UserResponse(UserBase):
    """
    사용자 응답 스키마
    
    클라이언트에 반환되는 사용자 정보입니다.
    """
    id: int
    google_id: Optional[str] = None
    profile_picture: Optional[str] = None
    storage_path: str = Field(..., description="사용자별 스토리지 경로")
    is_active: bool
    is_verified: bool
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class GoogleAuthRequest(BaseModel):
    """Google 인증 요청 스키마"""
    code: str = Field(..., description="Google OAuth 인증 코드")

