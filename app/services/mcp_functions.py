"""MCP (Model Context Protocol) 함수 정의 및 실행"""

from typing import Dict, Any, List
from app.services.file_service import FileService
from app.schemas.file_schema import FileItem


def browse_files(path: str, file_service: FileService) -> Dict[str, Any]:
    """
    지정된 경로의 파일 및 디렉토리를 탐색합니다.
    
    Args:
        path: 탐색할 경로 (빈 문자열이면 루트 디렉토리)
        file_service: FileService 인스턴스
        
    Returns:
        디렉토리 정보 딕셔너리
    """
    result = file_service.browse_directory(path)
    if result is None:
        return {
            "error": "경로를 찾을 수 없거나 접근할 수 없습니다.",
            "path": path
        }
    
    return {
        "success": True,
        "path": result.path,
        "files": [{"name": f.name, "path": f.path, "type": f.type, "size": f.size} for f in result.files],
        "directories": [{"name": d.name, "path": d.path, "type": d.type, "item_count": d.item_count} for d in result.directories]
    }


def search_files(query: str, file_service: FileService) -> Dict[str, Any]:
    """
    모든 디렉토리를 재귀적으로 탐색하여 파일명에 검색어가 포함된 파일들을 찾습니다.
    
    Args:
        query: 검색할 파일명 키워드
        file_service: FileService 인스턴스
        
    Returns:
        검색된 파일 목록 딕셔너리
    """
    results = file_service.search_files(query)
    
    return {
        "success": True,
        "query": query,
        "count": len(results),
        "files": [
            {
                "name": f.name,
                "path": f.path,
                "type": f.type,
                "size": f.size
            }
            for f in results
        ]
    }


def search_directories(query: str, file_service: FileService) -> Dict[str, Any]:
    """
    모든 디렉토리를 재귀적으로 탐색하여 폴더명에 검색어가 포함된 폴더들을 찾습니다.
    
    Args:
        query: 검색할 폴더명 키워드
        file_service: FileService 인스턴스
        
    Returns:
        검색된 디렉토리 목록 딕셔너리
    """
    results = file_service.search_directories(query)
    
    return {
        "success": True,
        "query": query,
        "count": len(results),
        "directories": [
            {
                "name": d.name,
                "path": d.path,
                "type": d.type,
                "item_count": d.item_count
            }
            for d in results
        ]
    }


def list_files_for_deletion(path: str, file_service: FileService) -> Dict[str, Any]:
    """
    1단계: 삭제할 파일/디렉토리 정보를 조회합니다.
    실제 삭제는 수행하지 않습니다.
    
    Args:
        path: 삭제할 파일 또는 디렉토리의 경로
        file_service: FileService 인스턴스
        
    Returns:
        삭제 대상 정보 딕셔너리
    """
    # 경로가 파일인 경우
    file_path = file_service.get_file_path(path)
    if file_path:
        return {
            "type": "file",
            "path": path,
            "name": file_path.name,
            "size": file_path.stat().st_size,
            "requires_confirmation": True
        }
    
    # 경로가 디렉토리인 경우
    dir_path = file_service.get_directory_path(path)
    if dir_path:
        # 디렉토리 내 파일/하위 디렉토리 목록 조회
        directory_result = file_service.browse_directory(path)
        if directory_result:
            return {
                "type": "directory",
                "path": path,
                "name": dir_path.name,
                "files": [{"name": f.name, "path": f.path, "type": f.type, "size": f.size} for f in directory_result.files],
                "directories": [{"name": d.name, "path": d.path, "type": d.type, "item_count": d.item_count} for d in directory_result.directories],
                "requires_confirmation": True
            }
    
    return {
        "error": "파일 또는 디렉토리를 찾을 수 없습니다.",
        "path": path
    }


def confirm_delete_file(path: str, file_service: FileService) -> Dict[str, Any]:
    """
    2단계: 사용자 확인 후 실제 삭제를 수행합니다.
    
    Args:
        path: 삭제할 파일 또는 디렉토리의 경로
        file_service: FileService 인스턴스
        
    Returns:
        삭제 결과 딕셔너리
    """
    result = file_service.delete_path(path)
    if result:
        return {
            "success": True,
            "message": result.get("message", "삭제되었습니다."),
            "path": path
        }
    return {
        "success": False,
        "error": "삭제에 실패했습니다.",
        "path": path
    }
