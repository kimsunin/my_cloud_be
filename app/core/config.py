"""애플리케이션 전역 설정 관리 모듈."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Final, List

from dotenv import load_dotenv

_BACK_ROOT: Final[Path] = Path(__file__).resolve().parents[2]

# `.env` 파일을 가능한 한 일관된 위치에서 로드합니다.
load_dotenv()
load_dotenv(_BACK_ROOT / ".env")


@dataclass(frozen=True, slots=True)
class Settings:
    """애플리케이션이 참조하는 환경 설정 값 모음."""

    app_title: str
    app_description: str
    app_version: str
    cloud_root_path: Path
    allowed_origins: List[str]


def _resolve_cloud_root_path() -> Path:
    """환경변수 기반으로 클라우드 루트 경로를 계산합니다."""

    env_value = os.getenv("CLOUD_ROOT_PATH")
    default_path = _BACK_ROOT / "cloud_storage"

    if env_value:
        candidate = Path(env_value).expanduser()
        if not candidate.is_absolute():
            candidate = (_BACK_ROOT / candidate).resolve(strict=False)
        else:
            candidate = candidate.resolve(strict=False)
    else:
        candidate = default_path.resolve(strict=False)

    candidate.mkdir(parents=True, exist_ok=True)
    return candidate


def _parse_allowed_origins() -> List[str]:
    raw_value = os.getenv("CORS_ALLOWED_ORIGINS")
    if not raw_value:
        return ["http://localhost:3000"]

    origins: List[str] = []
    for origin in raw_value.split(","):
        cleaned = origin.strip()
        if cleaned:
            origins.append(cleaned)

    return origins or ["http://localhost:3000"]


def _validate_required_env_vars() -> None:
    """필수 환경 변수를 검증합니다."""
    required_vars = {
        "GOOGLE_CLIENT_ID": "Google OAuth Client ID",
        "GOOGLE_CLIENT_SECRET": "Google OAuth Client Secret",
    }
    
    missing = []
    for var, description in required_vars.items():
        if not os.getenv(var):
            missing.append(f"{var} ({description})")
    
    if missing:
        raise ValueError(
            f"필수 환경 변수가 설정되지 않았습니다:\n" + "\n".join(f"  - {m}" for m in missing)
        )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """싱글톤으로 사용할 설정 인스턴스를 반환합니다."""
    _validate_required_env_vars()

    return Settings(
        app_title=os.getenv("APP_TITLE", "My Cloud Service Backend"),
        app_description=os.getenv("APP_DESCRIPTION", "나만의 클라우드 서비스 백엔드 API"),
        app_version=os.getenv("APP_VERSION", "1.0.0"),
        cloud_root_path=_resolve_cloud_root_path(),
        allowed_origins=_parse_allowed_origins(),
    )


