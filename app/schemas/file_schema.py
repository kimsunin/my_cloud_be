"""파일 및 디렉토리 관련 스키마"""

from pydantic import BaseModel, Field
from typing import Literal


class FileItem(BaseModel):
    """파일 또는 디렉토리 항목 정보"""
    name: str = Field(..., description="파일/디렉토리 이름")
    path: str = Field(..., description="상대 경로")
    type: Literal["file", "directory"] = Field(..., description="항목 타입")
    size: int | None = Field(None, description="파일 크기 (바이트)")
    item_count: int | None = Field(None, description="디렉토리 내 항목 개수")


class FileContentResponse(BaseModel):
    """파일 내용 조회 응답"""
    type: Literal["file"] = "file"
    path: str
    name: str
    size: int = Field(..., ge=0, description="파일 크기 (바이트)")
    content: str = Field(..., description="파일 내용")
    encoding: str = Field(..., description="문자 인코딩")
    truncated: bool = Field(False, description="내용이 잘렸는지 여부")
    mime_type: str | None = Field(None, description="MIME 타입")
    is_binary: bool = Field(False, description="바이너리 파일 여부")


class DirectoryResponse(BaseModel):
    """디렉토리 탐색 응답"""
    type: Literal["directory"] = "directory"
    path: str
    files: list[FileItem] = Field(..., description="파일 목록")
    directories: list[FileItem] = Field(..., description="디렉토리 목록")
    selected_file: FileContentResponse | None = Field(None, description="선택된 파일 내용")


class FileUploadResponse(BaseModel):
    """파일 업로드 응답"""
    message: str
    path: str
    size: int = Field(..., ge=0, description="업로드된 크기")


class FileDeleteResponse(BaseModel):
    """파일 삭제 응답"""
    message: str
    path: str

