import shutil
import mimetypes
from urllib.parse import quote, unquote
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import FileResponse, StreamingResponse

from app.api.dependencies import get_file_service
from app.services.file_service import FileService
from app.utils.response import APIError

router = APIRouter()


def encode_filename(filename: str) -> str:
    """
    파일 이름을 RFC 5987 형식으로 인코딩합니다.
    ASCII와 비ASCII 문자를 모두 지원합니다.
    """
    # ASCII 문자만 있는지 확인
    try:
        filename.encode('ascii')
        # ASCII만 있으면 간단한 형식 사용
        return f'attachment; filename="{filename}"'
    except UnicodeEncodeError:
        # 비ASCII 문자가 있으면 RFC 5987 형식 사용
        encoded = quote(filename)
        return f"attachment; filename*=UTF-8''{encoded}"


def file_iterator(file_path: Path, chunk_size: int = 65536):
    """파일을 청크 단위로 읽어서 반환하는 제너레이터"""
    with open(file_path, "rb") as file:
        while chunk := file.read(chunk_size):
            yield chunk


@router.get("/{path:path}")
async def download_path(
    path: str,
    background_tasks: BackgroundTasks,
    file_service: FileService = Depends(get_file_service),
):
    """파일 또는 디렉토리를 다운로드합니다."""
    # URL 디코딩
    decoded_path = unquote(path)
    
    # 파일 다운로드 시도
    file_path = file_service.get_file_path(decoded_path)
    if file_path is not None:
        mime_type, _ = mimetypes.guess_type(str(file_path))
        content_disposition = encode_filename(file_path.name)
        
        return StreamingResponse(
            file_iterator(file_path),
            media_type=mime_type or 'application/octet-stream',
            headers={
                "Content-Disposition": content_disposition,
                "Content-Length": str(file_path.stat().st_size),
            }
        )

    # 디렉토리 압축 다운로드 시도
    archive_result = file_service.create_directory_archive(decoded_path)
    if archive_result is not None:
        archive_path, temp_dir, archive_name = archive_result
        background_tasks.add_task(shutil.rmtree, temp_dir, ignore_errors=True)
        content_disposition = encode_filename(archive_name)
        
        return StreamingResponse(
            file_iterator(archive_path),
            media_type='application/zip',
            headers={
                "Content-Disposition": content_disposition,
                "Content-Length": str(archive_path.stat().st_size),
            }
        )

    raise APIError.not_found("파일 또는 디렉토리를 찾을 수 없거나 접근할 수 없습니다.")

