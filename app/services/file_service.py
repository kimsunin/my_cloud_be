import mimetypes
import os
import shutil
import tempfile
import zipfile
from pathlib import Path

from fastapi import UploadFile

from app.schemas.file_schema import DirectoryResponse, FileContentResponse, FileItem
from app.utils.file_helpers import (
    calculate_directory_size,
    is_hidden_file,
    safe_get_item_count,
)
from app.utils.security import get_safe_path


class FileService:
    """파일 및 디렉토리 관련 비즈니스 로직"""

    def __init__(self, root_path: Path | str):
        resolved_root = Path(root_path).expanduser().resolve(strict=False)
        resolved_root.mkdir(parents=True, exist_ok=True)
        self.root_path = resolved_root

    def browse_directory(self, relative_path: str) -> DirectoryResponse | None:
        """
        디렉토리를 탐색하여 하위 항목 목록을 반환합니다.

        Args:
            relative_path: 탐색할 상대 경로

        Returns:
            DirectoryResponse 또는 None (경로가 유효하지 않은 경우)
        """
        safe_path = get_safe_path(self.root_path, relative_path)
        if safe_path is None:
            return None

        if not safe_path.exists():
            return None

        if not safe_path.is_dir():
            return None

        files: list[FileItem] = []
        directories: list[FileItem] = []

        try:
            for item in sorted(safe_path.iterdir()):
                # 숨김 파일 제외
                if is_hidden_file(item):
                    continue

                item_path = item.relative_to(self.root_path)

                if item.is_file():
                    files.append(
                        FileItem(
                            name=item.name,
                            path=str(item_path),
                            type="file",
                            size=item.stat().st_size,
                        )
                    )
                elif item.is_dir():
                    item_count = safe_get_item_count(item)
                    directories.append(
                        FileItem(
                            name=item.name,
                            path=str(item_path),
                            type="directory",
                            item_count=item_count,
                        )
                    )
        except (PermissionError, OSError):
            return None

        display_path = relative_path if relative_path else "."
        return DirectoryResponse(
            path=display_path, files=files, directories=directories
        )

    def _prepare_file_base_path(self, relative_path: str, filename: str) -> Path | None:
        safe_path = get_safe_path(self.root_path, relative_path)
        if safe_path is None:
            return None

        if safe_path.exists():
            if safe_path.is_dir():
                # 디렉토리면 그 안에 파일 저장
                return safe_path / filename
            else:
                # 기존 파일이면 그 파일의 부모 디렉토리에 새 파일 저장
                return safe_path.parent / filename

        if relative_path.endswith("/"):
            safe_path.mkdir(parents=True, exist_ok=True)
            return safe_path / filename

        if safe_path.suffix:
            # 경로에 확장자가 있으면 파일 경로로 간주
            # 하지만 존재하지 않으므로 부모 디렉토리에 filename 저장
            safe_path.parent.mkdir(parents=True, exist_ok=True)
            return safe_path.parent / filename

        safe_path.mkdir(parents=True, exist_ok=True)
        return safe_path / filename

    def _prepare_directory_destination(
        self, relative_path: str, filename: str
    ) -> Path | None:
        safe_path = get_safe_path(self.root_path, relative_path)
        if safe_path is None:
            return None

        name_stem = Path(filename).stem or "uploaded_directory"

        if safe_path.exists():
            if safe_path.is_dir():
                base_dir = safe_path / name_stem
            else:
                base_dir = safe_path.parent / safe_path.stem
        else:
            if relative_path.endswith("/"):
                safe_path.mkdir(parents=True, exist_ok=True)
                base_dir = safe_path / name_stem
            elif safe_path.suffix:
                safe_path.parent.mkdir(parents=True, exist_ok=True)
                base_dir = safe_path.with_suffix("")
            else:
                base_dir = safe_path

        base_dir.parent.mkdir(parents=True, exist_ok=True)
        return self._resolve_directory_conflict(base_dir)

    def _resolve_file_conflict(self, path: Path) -> Path:
        """
        파일 경로 충돌을 해결합니다.
        원본 파일명 전체를 유지하고 뒤에 번호를 붙입니다.
        
        Examples:
            test.txt → test (1).txt → test (2).txt
            파일명 (1).txt → 파일명 (1) (1).txt → 파일명 (1) (2).txt
        """
        if not path.exists():
            return path
        
        parent = path.parent
        stem = path.stem  # 원본 파일명 (확장자 제외)
        suffix = path.suffix  # 확장자
        
        # 원본 이름 전체에 번호를 붙임
        counter = 1
        while True:
            candidate_name = f"{stem} ({counter}){suffix}"
            candidate = parent / candidate_name
            if not candidate.exists():
                return candidate
            counter += 1

    def _resolve_directory_conflict(self, path: Path) -> Path:
        """
        디렉토리 경로 충돌을 해결합니다.
        원본 디렉토리명 전체를 유지하고 뒤에 번호를 붙입니다.
        
        Examples:
            folder → folder (1) → folder (2)
            폴더 (1) → 폴더 (1) (1) → 폴더 (1) (2)
        """
        if not path.exists():
            return path
        
        parent = path.parent
        name = path.name  # 원본 디렉토리명
        
        # 원본 이름 전체에 번호를 붙임
        counter = 1
        while True:
            candidate = parent / f"{name} ({counter})"
            if not candidate.exists():
                return candidate
            counter += 1

    def _safe_extract_zip(self, zip_path: Path, destination: Path) -> None:
        with zipfile.ZipFile(zip_path) as zipf:
            for member in zipf.infolist():
                member_path = Path(member.filename)
                if member_path.is_absolute() or ".." in member_path.parts:
                    raise ValueError("Unsafe archive entry detected")
                target_path = destination / member_path
                if member.is_dir():
                    target_path.mkdir(parents=True, exist_ok=True)
                else:
                    target_path.parent.mkdir(parents=True, exist_ok=True)
                    with zipf.open(member) as source, open(target_path, "wb") as dest:
                        shutil.copyfileobj(source, dest)

    def _calculate_directory_size(self, directory: Path) -> int:
        """디렉토리의 전체 크기를 계산합니다."""
        return calculate_directory_size(directory)

    def get_file_path(self, relative_path: str) -> Path | None:
        """
        안전한 파일 경로를 반환합니다.

        Args:
            relative_path: 파일의 상대 경로

        Returns:
            Path 객체 또는 None
        """
        safe_path = get_safe_path(self.root_path, relative_path)
        if safe_path is None:
            return None

        if not safe_path.exists() or not safe_path.is_file():
            return None

        return safe_path

    def get_directory_path(self, relative_path: str) -> Path | None:
        """안전한 디렉토리 경로를 반환합니다."""
        safe_path = get_safe_path(self.root_path, relative_path)
        if safe_path is None:
            return None

        if not safe_path.exists() or not safe_path.is_dir():
            return None

        return safe_path

    def create_directory_archive(
        self, relative_path: str
    ) -> tuple[Path, Path, str] | None:
        """디렉토리를 ZIP 파일로 압축하여 일시 경로에 저장합니다."""
        safe_dir = self.get_directory_path(relative_path)
        if safe_dir is None:
            return None

        temp_dir = Path(tempfile.mkdtemp(prefix="cloud_archive_"))
        archive_name = f"{safe_dir.name or 'root'}.zip"
        archive_path = temp_dir / archive_name
        base_path = safe_dir.parent if safe_dir != self.root_path else self.root_path

        try:
            with zipfile.ZipFile(
                archive_path, "w", compression=zipfile.ZIP_DEFLATED
            ) as zipf:
                for root, dirs, files in os.walk(safe_dir):
                    root_path = Path(root)
                    relative_root = root_path.relative_to(base_path)
                    if not files and not dirs:
                        # 빈 디렉토리도 포함
                        zip_info = zipfile.ZipInfo(str(relative_root) + "/")
                        zipf.writestr(zip_info, "")
                    for file_name in files:
                        file_path = root_path / file_name
                        arcname = file_path.relative_to(base_path)
                        zipf.write(file_path, arcname=str(arcname))
            return archive_path, temp_dir, archive_name
        except (PermissionError, OSError, zipfile.BadZipFile):
            shutil.rmtree(temp_dir, ignore_errors=True)
            return None

    def read_file_content(
        self, relative_path: str, *, encoding: str = "utf-8", max_bytes: int = 1024 * 1024
    ) -> FileContentResponse | None:
        """파일의 내용을 읽어 반환합니다."""
        safe_path = get_safe_path(self.root_path, relative_path)
        if safe_path is None or not safe_path.exists() or not safe_path.is_file():
            return None

        try:
            file_size = safe_path.stat().st_size
        except (PermissionError, OSError):
            return None

        truncated = False
        read_bytes = max_bytes if max_bytes > 0 else file_size
        mime_type, _ = mimetypes.guess_type(str(safe_path))
        is_binary = False

        try:
            with open(safe_path, "r", encoding=encoding, errors="strict") as fp:
                if file_size > read_bytes:
                    truncated = True
                    content = fp.read(read_bytes)
                else:
                    content = fp.read()
        except (UnicodeDecodeError, ValueError):
            # 바이너리 파일인 경우 텍스트 내용을 제공하지 않음
            is_binary = True
            encoding = "binary"
            content = ""
            truncated = False
        except (PermissionError, OSError):
            return None

        return FileContentResponse(
            path=str(safe_path.relative_to(self.root_path)),
            name=safe_path.name,
            size=file_size,
            content=content,
            encoding=encoding,
            truncated=truncated,
            mime_type=mime_type,
            is_binary=is_binary,
        )

    def save_file(self, relative_path: str, file: UploadFile) -> dict | None:
        """업로드된 파일을 저장합니다."""
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(delete=False) as tmp:
                shutil.copyfileobj(file.file, tmp)
                temp_path = Path(tmp.name)

            file.file.seek(0)

            if zipfile.is_zipfile(temp_path):
                destination_dir = self._prepare_directory_destination(
                    relative_path, file.filename
                )
                if destination_dir is None:
                    return None

                destination_dir.mkdir(parents=True, exist_ok=True)

                try:
                    self._safe_extract_zip(temp_path, destination_dir)
                except (ValueError, zipfile.BadZipFile):
                    shutil.rmtree(destination_dir, ignore_errors=True)
                    return None

                total_size = self._calculate_directory_size(destination_dir)
                return {
                    "message": "디렉토리가 성공적으로 업로드되었습니다",
                    "path": str(destination_dir.relative_to(self.root_path)),
                    "size": total_size,
                }

            base_path = self._prepare_file_base_path(relative_path, file.filename)
            if base_path is None:
                return None

            final_path = self._resolve_file_conflict(base_path)
            final_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(temp_path), final_path)
            temp_path = None
            saved_size = final_path.stat().st_size

            return {
                "message": "파일이 성공적으로 저장되었습니다",
                "path": str(final_path.relative_to(self.root_path)),
                "size": saved_size,
            }
        finally:
            if temp_path is not None and temp_path.exists():
                temp_path.unlink(missing_ok=True)

    def delete_path(self, relative_path: str) -> dict | None:
        """
        파일 또는 디렉토리를 삭제합니다.

        Args:
            relative_path: 삭제할 경로

        Returns:
            삭제 정보 딕셔너리 또는 None
        """
        safe_path = get_safe_path(self.root_path, relative_path)
        if safe_path is None:
            return None

        if not safe_path.exists():
            return None

        try:
            if safe_path.is_file():
                safe_path.unlink()
            elif safe_path.is_dir():
                shutil.rmtree(safe_path)
            else:
                return None

            return {"message": "항목이 성공적으로 삭제되었습니다", "path": relative_path}
        except (PermissionError, OSError, IOError):
            return None

    def search_files(self, query: str) -> list[FileItem]:
        """
        모든 디렉토리를 재귀적으로 탐색하여 파일명에 검색어가 포함된 파일들을 찾습니다.

        Args:
            query: 검색할 파일명 키워드 (부분 일치, 대소문자 구분 없음)

        Returns:
            검색된 파일 목록
        """
        results: list[FileItem] = []
        query_lower = query.lower()

        try:
            for root, dirs, files in os.walk(self.root_path):
                root_path = Path(root)

                # 숨김 디렉토리 제외
                dirs[:] = [d for d in dirs if not is_hidden_file(root_path / d)]

                for file_name in files:
                    # 숨김 파일 제외
                    if is_hidden_file(root_path / file_name):
                        continue

                    # 파일명에 검색어가 포함되어 있는지 확인
                    if query_lower in file_name.lower():
                        file_path = root_path / file_name
                        try:
                            relative_path = file_path.relative_to(self.root_path)
                            file_size = file_path.stat().st_size

                            results.append(
                                FileItem(
                                    name=file_name,
                                    path=str(relative_path),
                                    type="file",
                                    size=file_size,
                                )
                            )
                        except (PermissionError, OSError, ValueError):
                            # 접근 불가능한 파일은 건너뛰기
                            continue
        except (PermissionError, OSError):
            pass

        return results

    def search_directories(self, query: str) -> list[FileItem]:
        """
        모든 디렉토리를 재귀적으로 탐색하여 폴더명에 검색어가 포함된 폴더들을 찾습니다.

        Args:
            query: 검색할 폴더명 키워드 (부분 일치, 대소문자 구분 없음)

        Returns:
            검색된 디렉토리 목록
        """
        results: list[FileItem] = []
        query_lower = query.lower()

        try:
            for root, dirs, files in os.walk(self.root_path):
                root_path = Path(root)

                # 숨김 디렉토리 제외
                dirs[:] = [d for d in dirs if not is_hidden_file(root_path / d)]

                for dir_name in dirs:
                    # 숨김 디렉토리 제외
                    if is_hidden_file(root_path / dir_name):
                        continue

                    # 디렉토리명에 검색어가 포함되어 있는지 확인
                    if query_lower in dir_name.lower():
                        dir_path = root_path / dir_name
                        try:
                            relative_path = dir_path.relative_to(self.root_path)
                            item_count = safe_get_item_count(dir_path)

                            results.append(
                                FileItem(
                                    name=dir_name,
                                    path=str(relative_path),
                                    type="directory",
                                    item_count=item_count,
                                )
                            )
                        except (PermissionError, OSError, ValueError):
                            # 접근 불가능한 디렉토리는 건너뛰기
                            continue
        except (PermissionError, OSError):
            pass

        return results

