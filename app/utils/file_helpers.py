"""파일 작업 헬퍼 함수"""

from pathlib import Path



def calculate_directory_size(directory: Path) -> int:
    """
    디렉토리의 전체 크기를 계산합니다.
    
    Args:
        directory: 크기를 계산할 디렉토리
        
    Returns:
        총 바이트 수
    """
    total = 0
    for entry in directory.rglob("*"):
        if entry.is_file():
            try:
                total += entry.stat().st_size
            except (PermissionError, OSError):
                pass
    return total


def is_hidden_file(path: Path) -> bool:
    """
    파일이 숨김 파일인지 확인합니다.
    
    Args:
        path: 확인할 경로
        
    Returns:
        숨김 파일 여부
    """
    return path.name.startswith('.')


def safe_get_item_count(directory: Path) -> int:
    """
    디렉토리 내 항목 개수를 안전하게 가져옵니다.
    
    Args:
        directory: 확인할 디렉토리
        
    Returns:
        항목 개수 (접근 불가 시 0)
    """
    try:
        return len(list(directory.iterdir()))
    except (PermissionError, OSError):
        return 0

