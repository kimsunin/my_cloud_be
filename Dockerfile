# Backend Dockerfile for Production

# Python 3.11 slim 이미지 사용 (경량화)
FROM python:3.11-slim

# 작업 디렉토리 설정
WORKDIR /app

# 시스템 패키지 업데이트 및 필수 패키지 설치
RUN apt-get update && apt-get install -y \
    gcc \
    default-libmysqlclient-dev \
    pkg-config \
    && rm -rf /var/lib/apt/lists/*

# Python 의존성 파일 복사
COPY requirements.txt .

# Python 패키지 설치
RUN pip install --no-cache-dir -r requirements.txt

# 애플리케이션 코드 복사
COPY . .

# 클라우드 스토리지 디렉토리 생성
RUN mkdir -p cloud_storage

# 포트 노출
EXPOSE 8000

# 헬스체크 (선택사항)
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import requests; requests.get('http://localhost:8000/')" || exit 1

# Uvicorn으로 FastAPI 실행
# --host 0.0.0.0: 모든 인터페이스에서 접근 가능
# --port 8000: 포트 설정
# --workers: CPU 코어 수에 따라 조정 (기본 1)
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]



