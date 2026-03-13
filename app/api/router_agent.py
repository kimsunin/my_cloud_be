"""에이전트 API 라우터"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.dependencies import get_file_service
from app.db.database import get_db
from app.services.file_service import FileService
from app.services.agent_service import AgentService
from app.schemas.agent_schema import AgentChatRequest, AgentChatResponse

router = APIRouter()


def get_agent_service(file_service: FileService = Depends(get_file_service)) -> AgentService:
    """AgentService 인스턴스를 제공합니다."""
    return AgentService(file_service)


@router.get("/history/{session_id}", response_model=List[dict])
async def get_history(
    session_id: str,
    agent_service: AgentService = Depends(get_agent_service),
    db: Session = Depends(get_db)
):
    """
    특정 세션의 대화 내역을 조회합니다.
    """
    try:
        return agent_service.get_chat_history(db, session_id)
    except Exception as e:
        import logging
        logging.error(f"히스토리 조회 실패: {e}")
        raise HTTPException(status_code=500, detail="대화 내역을 불러오는데 실패했습니다.")


@router.post("/chat", response_model=AgentChatResponse)
async def chat_with_agent(
    request: AgentChatRequest,
    agent_service: AgentService = Depends(get_agent_service),
    db: Session = Depends(get_db)
):
    """
    에이전트와 대화합니다.
    
    Args:
        request: 채팅 요청 (메시지, 세션 ID)
        agent_service: AgentService 인스턴스
        db: 데이터베이스 세션
        
    Returns:
        에이전트 응답
    """
    try:
        result = await agent_service.process_message(
            db=db,
            message=request.message,
            session_id=request.session_id
        )
        
        if "error" in result:
            error_msg = result["error"]
            # 디버그 정보가 있으면 로그에 기록
            if "debug" in result and result["debug"]:
                import logging
                logging.error(f"에이전트 에러 디버그: {result['debug']}")
            raise HTTPException(status_code=500, detail=error_msg)
        
        return AgentChatResponse(
            message=result.get("message", ""),
            session_id=result.get("session_id", ""),
            search_results=result.get("search_results"),
            error=result.get("error")
        )
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        import logging
        import traceback
        logging.error(f"에이전트 처리 중 예상치 못한 오류: {str(e)}\n{traceback.format_exc()}")
        raise HTTPException(status_code=500, detail=f"에이전트 처리 중 오류: {str(e)}")
