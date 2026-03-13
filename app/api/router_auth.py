"""인증 관련 라우터"""

from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.auth.dependencies import get_user_service, get_current_user
from app.auth.security import create_access_token, ACCESS_TOKEN_EXPIRE_MINUTES
from app.auth.oauth import exchange_code_for_token, get_google_user_info, get_google_auth_url
from app.services.user_service import UserService
from app.schemas.user_schema import (
    UserCreate,
    UserResponse,
    GoogleAuthRequest,
)
from app.db.models import User

router = APIRouter()


def set_auth_cookie(response: Response, token: str) -> None:
    """
    인증 쿠키를 설정합니다.
    
    보안 설정:
    - httponly=True: XSS 공격 방어 (JavaScript 접근 차단)
    - secure=True/False: HTTPS 전용 (프로덕션에서만)
    - samesite="lax": CSRF 공격 방어
    """
    import os
    is_production = os.getenv("ENVIRONMENT", "development") == "production"
    
    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        secure=is_production,
        samesite="lax",
        max_age=ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        domain=None,
    )


@router.get("/google/url")
async def get_google_login_url():
    """Google OAuth2 로그인 URL을 반환합니다."""
    auth_url = get_google_auth_url()
    return {"url": auth_url}


@router.post("/google/callback", response_model=UserResponse)
async def google_callback(
    response: Response,
    auth_request: GoogleAuthRequest,
    user_service: UserService = Depends(get_user_service)
):
    """
    Google OAuth2 콜백을 처리합니다.
    
    프로세스:
    1. 인증 코드를 Google 액세스 토큰으로 교환
    2. Google API로 사용자 정보 조회
    3. 신규 사용자면 계정 생성 및 개인 디렉토리 생성
    4. JWT 토큰 생성 및 HttpOnly 쿠키에 저장
    
    Returns:
        UserResponse: 사용자 정보 (토큰은 쿠키에 저장됨)
    """
    # 인증 코드를 토큰으로 교환
    token_data = await exchange_code_for_token(auth_request.code)
    if not token_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google 인증에 실패했습니다."
        )
    
    # 사용자 정보 가져오기
    user_info = await get_google_user_info(token_data["access_token"])
    if not user_info:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google 사용자 정보를 가져올 수 없습니다."
        )
    
    google_id = user_info.get("id")
    email = user_info.get("email")
    name = user_info.get("name")
    picture = user_info.get("picture")
    
    # 기존 사용자 확인
    user = user_service.get_user_by_google_id(google_id)
    
    # 새 사용자 생성
    if not user:
        user_create = UserCreate(
            email=email,
            username=name,
            google_id=google_id,
            profile_picture=picture
        )
        user = user_service.create_user(user_create)
        
        if not user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="사용자 생성에 실패했습니다."
            )
    
    # JWT 토큰 생성
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"user_id": user.id, "email": user.email},
        expires_delta=access_token_expires
    )
    
    # HttpOnly 쿠키에 토큰 저장
    set_auth_cookie(response, access_token)
    
    return UserResponse.from_orm(user)


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    """현재 로그인한 사용자 정보를 반환합니다."""
    return UserResponse.from_orm(current_user)


@router.post("/logout")
async def logout(response: Response):
    """로그아웃하고 쿠키를 삭제합니다."""
    response.delete_cookie(key="access_token")
    return {"message": "로그아웃되었습니다."}

