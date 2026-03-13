from fastapi import FastAPI, APIRouter
from fastapi.middleware.cors import CORSMiddleware

from app.api import router_browse, router_download, router_upload, router_delete, router_content, router_auth, router_agent
from app.core.config import get_settings
from app.db.database import init_db

settings = get_settings()

app = FastAPI(
    title=settings.app_title,
    description=settings.app_description,
    version=settings.app_version,
    redirect_slashes=False,  # trailing slash 자동 리다이렉트 비활성화
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "Content-Length"],  # 브라우저가 접근할 수 있는 헤더
)

# 데이터베이스 초기화
@app.on_event("startup")
async def startup_event():
    """애플리케이션 시작 시 데이터베이스를 초기화합니다."""
    try:
        init_db()
    except Exception:
        pass  # 데이터베이스 없이도 파일 시스템 기능은 작동

# 라우터 등록
app.include_router(router_auth.router, prefix="/auth", tags=["Authentication"])
app.include_router(router_browse.router, prefix="/browse", tags=["Browse"])
app.include_router(router_download.router, prefix="/download", tags=["Download"])
# app.include_router(router_upload.router, prefix="/upload", tags=["Upload"])
app.include_router(router_upload.router, tags=["Upload"])
app.include_router(router_delete.router, prefix="/delete", tags=["Delete"])
app.include_router(router_content.router, prefix="/content", tags=["Content"])
app.include_router(router_agent.router, prefix="/agent", tags=["Agent"])


@app.get("/")
async def root():
    """루트 엔드포인트"""
    return {
        "message": settings.app_title,
        "description": settings.app_description,
        "version": settings.app_version,
    }

