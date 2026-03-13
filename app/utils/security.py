import os
from pathlib import Path
from typing import Optional


def validate_path(path_str: str) -> Optional[Path]:
    """
    Path Traversal 공격을 방지하여 안전한 경로만 허용합니다.
    
    Args:
        path_str: 검증할 경로 문자열
        
    Returns:
        정규화된 Path 객체 (안전한 경우)
        None (안전하지 않은 경우)
    """
    if not path_str:
        return Path(".")
    
    # 상대 경로만 허용 (절대 경로 차단)
    if os.path.isabs(path_str):
        return None
    
    # Path Traversal 공격 방지 ('..' 차단)
    if ".." in path_str:
        return None
    
    # 경로 정규화
    try:
        normalized_path = Path(path_str).resolve()
        return normalized_path
    except (ValueError, OSError):
        return None


def get_safe_path(base_path: Path, relative_path: str) -> Optional[Path]:
    """
    기본 경로를 기준으로 안전한 상대 경로를 생성합니다.
    
    Args:
        base_path: 기본 경로
        relative_path: 상대 경로 문자열
        
    Returns:
        안전한 절대 Path 객체 또는 None
    """
    # 상위 디렉토리 접근 차단
    if ".." in relative_path or os.path.isabs(relative_path):
        return None
    
    try:
        # 경로 정규화 및 base_path 내에 있는지 확인
        full_path = (base_path / relative_path).resolve()
        
        # base_path 밖으로 나가는지 확인
        try:
            full_path.relative_to(base_path.resolve())
        except ValueError:
            return None
        
        return full_path
    except (ValueError, OSError):
        return None

