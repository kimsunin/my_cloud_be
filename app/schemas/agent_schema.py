"""에이전트 관련 스키마"""

from typing import List, Optional, Literal
from pydantic import BaseModel, Field


class SearchResultItem(BaseModel):
    """검색 결과 항목"""
    name: str
    path: str
    type: Literal["file", "directory"]
    size: Optional[int] = None
    item_count: Optional[int] = None


class AgentChatRequest(BaseModel):
    """에이전트 채팅 요청"""
    message: str = Field(..., description="사용자 메시지")
    session_id: Optional[str] = Field(None, description="세션 ID (없으면 새로 생성)")


class AgentChatResponse(BaseModel):
    """에이전트 채팅 응답"""
    message: str = Field(..., description="에이전트 응답 메시지")
    session_id: str = Field(..., description="세션 ID")
    search_results: Optional[dict] = Field(None, description="검색 결과 (파일/폴더 검색 시)")
    error: Optional[str] = Field(None, description="에러 메시지")
