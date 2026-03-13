"""사용자 관련 서비스"""

import os
import re
from pathlib import Path
from typing import Optional
from sqlalchemy.orm import Session

from app.db.models import User
from app.schemas.user_schema import UserCreate


class UserService:
    """사용자 관련 비즈니스 로직"""

    def __init__(self, db: Session, storage_root: Path):
        self.db = db
        self.storage_root = storage_root

    def get_user_by_email(self, email: str) -> Optional[User]:
        """이메일로 사용자를 조회합니다."""
        return self.db.query(User).filter(User.email == email).first()

    def get_user_by_id(self, user_id: int) -> Optional[User]:
        """ID로 사용자를 조회합니다."""
        return self.db.query(User).filter(User.id == user_id).first()

    def get_user_by_google_id(self, google_id: str) -> Optional[User]:
        """Google ID로 사용자를 조회합니다."""
        return self.db.query(User).filter(User.google_id == google_id).first()

    def _generate_storage_path(self, email: str, username: str) -> str:
        """사용자 스토리지 경로를 생성합니다."""
        # 이메일의 로컬 부분을 기본으로 사용
        base_name = email.split('@')[0]
        # 안전한 디렉토리 이름으로 변환
        safe_name = re.sub(r'[^\w\-]', '_', base_name)
        
        # 경로가 중복되지 않도록 확인
        counter = 0
        storage_path = safe_name
        while self.db.query(User).filter(User.storage_path == storage_path).first():
            counter += 1
            storage_path = f"{safe_name}_{counter}"
        
        return storage_path

    def _create_user_directory(self, storage_path: str) -> bool:
        """사용자 디렉토리를 생성합니다."""
        try:
            user_dir = self.storage_root / storage_path
            user_dir.mkdir(parents=True, exist_ok=True)
            
            # 환영 파일 생성
            welcome_file = user_dir / "welcome.txt"
            welcome_file.write_text(
                "환영합니다! My Cloud 스토리지입니다.\n\n"
                "이 공간은 귀하의 개인 클라우드 스토리지입니다.\n"
                "파일과 폴더를 자유롭게 업로드하고 관리하세요.\n",
                encoding="utf-8"
            )
            return True
        except Exception:
            return False

    def create_user(self, user_data: UserCreate) -> Optional[User]:
        """새 사용자를 생성합니다 (Google OAuth 전용)."""
        # 이메일 중복 체크
        if self.get_user_by_email(user_data.email):
            return None

        # Google ID 중복 체크
        if self.get_user_by_google_id(user_data.google_id):
            return None

        # 스토리지 경로 생성
        storage_path = self._generate_storage_path(user_data.email, user_data.username)

        # 사용자 디렉토리 생성
        if not self._create_user_directory(storage_path):
            return None

        # 사용자 생성
        db_user = User(
            email=user_data.email,
            username=user_data.username,
            google_id=user_data.google_id,
            profile_picture=user_data.profile_picture,
            storage_path=storage_path,
            is_active=True,
            is_verified=True  # Google 로그인은 자동 인증
        )

        try:
            self.db.add(db_user)
            self.db.commit()
            self.db.refresh(db_user)
            return db_user
        except Exception:
            self.db.rollback()
            # 생성 실패 시 디렉토리도 삭제
            user_dir = self.storage_root / storage_path
            if user_dir.exists():
                import shutil
                shutil.rmtree(user_dir, ignore_errors=True)
            return None

    def update_user(self, user_id: int, **kwargs) -> Optional[User]:
        """사용자 정보를 업데이트합니다."""
        user = self.get_user_by_id(user_id)
        if not user:
            return None

        for key, value in kwargs.items():
            if hasattr(user, key) and value is not None:
                setattr(user, key, value)

        try:
            self.db.commit()
            self.db.refresh(user)
            return user
        except Exception:
            self.db.rollback()
            return None

