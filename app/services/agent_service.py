"""에이전트 서비스 - Google Gemini API를 사용한 파일 관리 에이전트 (최적화 버전)"""

import os
import uuid
import logging
import asyncio
import json
from typing import Dict, Any, List, Optional
from datetime import datetime, timedelta

from sqlalchemy.orm import Session
from app.db.models import ChatSession, ChatMessage

# 로깅 설정
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# --- gRPC DNS 오류 우회 (Mac c-ares 버그) ---
os.environ["GRPC_DNS_RESOLVER"] = "native"

# --- API 라이브러리 로드 ---
try:
    from google import genai
    from google.genai import types
    USE_NEW_API = True
except ImportError:
    import google.generativeai as genai
    USE_NEW_API = False
    import warnings
    warnings.filterwarnings("ignore", category=FutureWarning, message=".*google.generativeai.*")

from app.services.mcp_functions import (
    browse_files,
    search_files,
    search_directories,
    list_files_for_deletion,
    confirm_delete_file,
)
from app.services.file_service import FileService

# --- MCP 함수 스키마 (변경 없음) ---
MCP_FUNCTIONS = [
    {
        "name": "browse_files",
        "description": "지정된 경로의 파일 및 디렉토리를 탐색합니다. 경로를 모를 땐 빈 문자열을 사용하세요.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "탐색할 경로"}},
            "required": ["path"]
        }
    },
    {
        "name": "search_files",
        "description": "파일명에 검색어가 포함된 파일들을 찾습니다.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "검색할 파일명 키워드"}},
            "required": ["query"]
        }
    },
    {
        "name": "search_directories",
        "description": "폴더명에 검색어가 포함된 폴더들을 찾습니다.",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "검색할 폴더명 키워드"}},
            "required": ["query"]
        }
    },
    {
        "name": "list_files_for_deletion",
        "description": "삭제할 파일 정보를 조회합니다. 실제 삭제 전 반드시 이 함수로 정보를 확인해야 합니다.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "삭제할 파일 경로"}},
            "required": ["path"]
        }
    },
    {
        "name": "confirm_delete_file",
        "description": "파일을 실제로 삭제합니다. 사용자 승인 후에만 호출하세요.",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "삭제할 파일 경로"}},
            "required": ["path"]
        }
    }
]

class AgentService:
    """에이전트 서비스 클래스"""
    
    def __init__(self, file_service: FileService):
        self.file_service = file_service
        
        # API Key 설정
        self.api_key = os.getenv("GEMINI_API_KEY")
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY 환경 변수가 필요합니다.")

        # [중요] 모델명을 'gemini-1.5-flash'로 하드코딩하여 API 호출 낭비를 막습니다.
        # 무료 티어 제공량: 15 RPM (분당 15회) / 1,500 RPD (일일 1500회)
        self.model_name = "gemini-1.5-flash"
        
        # Tools 설정
        self.tools_config = self._setup_tools()

        # System Instruction 설정
        self.system_instruction = (
            "You are a helpful AI file management assistant. "
            "When the user asks 'what did I say before?' or refers to previous context, "
            "you MUST look at the conversation history and NOT the current message itself. "
            "The last message in the list is the current user input, so look at the message BEFORE that."
        )

        # 클라이언트 초기화
        if USE_NEW_API:
            self.client = genai.Client(api_key=self.api_key)
            self.model = None
        else:
            genai.configure(api_key=self.api_key)
            self.client = None
            # 구버전 호환성을 위한 모델 객체 미리 생성
            self.model = genai.GenerativeModel(
                model_name=self.model_name,
                tools=self.tools_config
            )

    def _setup_tools(self):
        """Tool 설정을 API 버전에 맞게 변환"""
        function_declarations = []
        for func in MCP_FUNCTIONS:
            function_declarations.append({
                "name": func["name"],
                "description": func["description"],
                "parameters": func["parameters"]
            })
        
        # API 버전에 따른 리턴 형식 통일
        return [{"function_declarations": function_declarations}]

    def _get_or_create_session(self, db: Session, session_id: Optional[str] = None) -> str:
        if session_id:
            session = db.query(ChatSession).filter(ChatSession.id == session_id).first()
            if session:
                session.last_accessed = datetime.utcnow()
                db.commit()
                return session_id
        
        new_sid = str(uuid.uuid4())
        new_session = ChatSession(id=new_sid)
        db.add(new_session)
        db.commit()
        return new_sid

    def _load_history_from_db(self, db: Session, session_id: str) -> List[Dict[str, Any]]:
        messages = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.timestamp).all()
        history = []
        for msg in messages:
            history.append({
                "role": msg.role,
                "parts": msg.content
            })
        return history

    def get_chat_history(self, db: Session, session_id: str) -> List[Dict[str, Any]]:
        """DB에서 전체 대화 내역을 가져옵니다. (프론트엔드용)"""
        messages = db.query(ChatMessage).filter(ChatMessage.session_id == session_id).order_by(ChatMessage.timestamp).all()
        result = []
        for msg in messages:
            text_content = ""
            for part in msg.content:
                if "text" in part:
                    text_content += part["text"]
                elif "function_call" in part:
                    pass
            
            if text_content.strip():
                if msg.role == "user" and text_content.startswith("함수 '") and "실행 결과:" in text_content:
                    continue
                if msg.role == "model" and text_content.startswith("Called function:"):
                    continue
                    
                result.append({
                    "role": "assistant" if msg.role == "model" else "user",
                    "content": text_content
                })
        return result

    def _save_message_to_db(self, db: Session, session_id: str, role: str, parts: List[Dict[str, Any]]):
        new_msg = ChatMessage(
            session_id=session_id,
            role=role,
            content=parts
        )
        db.add(new_msg)
        db.commit()

    def _execute_function(self, function_name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        """실제 함수 실행 로직"""
        try:
            logger.info(f"Executing Function: {function_name} | Args: {arguments}")
            
            if function_name == "browse_files":
                return browse_files(arguments.get("path", ""), self.file_service)
            elif function_name == "search_files":
                return search_files(arguments.get("query", ""), self.file_service)
            elif function_name == "search_directories":
                return search_directories(arguments.get("query", ""), self.file_service)
            elif function_name == "list_files_for_deletion":
                return list_files_for_deletion(arguments.get("path", ""), self.file_service)
            elif function_name == "confirm_delete_file":
                return confirm_delete_file(arguments.get("path", ""), self.file_service)
            else:
                return {"error": f"알 수 없는 함수입니다: {function_name}"}
        except Exception as e:
            logger.error(f"함수 실행 에러: {e}")
            return {"error": str(e)}

    async def _get_available_models_sorted(self) -> List[str]:
        """
        [핵심 수정] API에서 조회된 실제 모델 목록을 '우선순위 순서대로 정렬'하여 반환합니다.
        이제 없는 모델(1.5-flash)을 호출해서 404가 나는 일이 사라집니다.
        """
        # 이미 조회해둔 리스트가 있다면 재사용
        if hasattr(self, 'cached_model_candidates') and self.cached_model_candidates:
            return self.cached_model_candidates

        logger.info("API에서 사용 가능한 모델 목록을 조회하여 최적화된 순서를 생성합니다...")
        
        available_raw = []
        
        # 1. API에서 '실제 존재하는' 모델 수집
        try:
            if USE_NEW_API:
                for m in self.client.models.list():
                    name = getattr(m, 'name', '') or ''
                    if "gemini" in name.lower():
                        clean_name = name.replace("models/", "")
                        available_raw.append(clean_name)
            else:
                for m in genai.list_models():
                    if "generateContent" in getattr(m, 'supported_generation_methods', []):
                        clean_name = m.name.replace("models/", "")
                        available_raw.append(clean_name)
        except Exception as e:
            logger.error(f"모델 목록 조회 실패: {e}")
            # 조회 실패 시, 로그에서 확인된 '확실한 모델'들을 하드코딩 백업으로 사용
            available_raw = [
                "gemini-2.0-flash-exp", "gemini-2.0-flash", "gemini-flash-latest",
                "gemini-1.5-flash", "gemini-1.5-flash-latest"
            ]

        logger.info(f"발견된 모델 수: {len(available_raw)}개")

        # 2. 우리가 선호하는 순서 (성능/속도/안정성 고려)
        # 로그에 2.5와 2.0이 많으므로 이를 우선순위에 둡니다.
        priority_map = [
            "gemini-2.0-flash-exp",      # 1순위: 빠르지만 429 가능성 높음
            "gemini-2.0-flash",          # 2순위: 안정적인 2.0
            "gemini-flash-latest",       # 3순위: 구글이 추천하는 최신 Flash 별칭
            "gemini-2.5-flash",          # 4순위: 최신 2.5 (있다면)
            "gemini-1.5-flash",          # 5순위: 구버전
            "gemini-1.5-flash-latest",
            "gemini-1.5-pro",
        ]

        sorted_candidates = []

        # (A) 선호 모델 중 실제 목록에 있는 것 먼저 담기
        for pref in priority_map:
            if pref in available_raw:
                sorted_candidates.append(pref)
        
        # (B) 나머지 'flash'가 들어간 모델들 담기 (혹시 선호 목록에 빠진 신규 모델 대비)
        for model in available_raw:
            if "flash" in model.lower() and model not in sorted_candidates:
                sorted_candidates.append(model)
        
        # (C) 그래도 남은 것들 (Pro 등)
        for model in available_raw:
            if model not in sorted_candidates:
                sorted_candidates.append(model)

        if not sorted_candidates:
            # 정말 아무것도 없으면 기본값
            sorted_candidates = ["gemini-flash-latest"]

        logger.info(f"최종 시도 후보군: {sorted_candidates}")
        
        self.cached_model_candidates = sorted_candidates
        return sorted_candidates

    async def _call_gemini_api_with_retry(self, contents: Any, config: Any = None, history: List = None) -> Any:
        """
        Gemini API 호출 (스마트 모델 스위칭 + 429 Retry)
        """
        # 1. 사용할 모델 후보군 가져오기 (실제 API 기반)
        candidates = await self._get_available_models_sorted()
        
        max_retries_per_model = 2  # 모델당 재시도 횟수 (429일 때)
        initial_delay = 1.0
        last_error = None

        # 2. 후보군 순회 (하나라도 성공하면 리턴)
        for model_name in candidates:
            self.model_name = model_name
            
            # 모델당 재시도 루프
            for attempt in range(max_retries_per_model + 1):
                try:
                    # 로그 너무 많이 찍히면 주석 처리
                    # logger.info(f"API 호출 시도: {model_name} (Attempt {attempt+1})")

                    if USE_NEW_API:
                        return self.client.models.generate_content(
                            model=model_name, 
                            contents=contents,
                            config=config
                        )
                    else:
                        # Old API 대응
                        if not self.model or self.model.model_name != f"models/{model_name}":
                            self.model = genai.GenerativeModel(
                                model_name=model_name,
                                tools=self.tools_config
                            )
                        if history is not None:
                            chat = self.model.start_chat(history=history)
                            return chat.send_message(contents)
                        else:
                            return self.model.generate_content(contents)

                except Exception as e:
                    last_error = e
                    error_str = str(e).lower()
                    
                    # [CASE 1] 404 Not Found (모델이 갑자기 사라짐?) -> 즉시 다음 모델로
                    if "404" in error_str and ("not found" in error_str or "supported" in error_str):
                        logger.warning(f"❌ 모델 '{model_name}' 404 에러. 다음 후보로 이동.")
                        break # 현재 모델 루프 중단 -> 다음 candidate로

                    # [CASE 2] 429 Quota Exceeded -> 잠시 대기 후 재시도
                    if "429" in error_str or "quota" in error_str or "resource_exhausted" in error_str:
                        if attempt < max_retries_per_model:
                            delay = initial_delay * (2 ** attempt)
                            logger.warning(f"⏳ 할당량 초과({model_name}). {delay}초 대기...")
                            await asyncio.sleep(delay)
                            continue
                        else:
                            logger.warning(f"🚫 모델 '{model_name}' 할당량 소진. 다른 모델을 찾아봅니다.")
                            break # 재시도 끝 -> 다음 candidate로
                    
                    # 그 외 에러 (500 등)
                    logger.error(f"API 호출 에러({model_name}): {e}")
                    # 500번대 에러는 일시적일 수 있으니 재시도 할 수도 있지만, 
                    # 여기서는 안전하게 다음 모델로 넘어가도록 break
                    break 

        # 모든 후보가 실패했을 때
        error_msg = "모든 Gemini 모델 후보 연결에 실패했습니다."
        if last_error:
            error_msg += f" (마지막 에러: {str(last_error)})"
        
        logger.error(error_msg)
        raise ValueError(error_msg)
        
        # 모든 후보 실패
        raise ValueError("모든 Gemini 모델 후보 연결에 실패했습니다. API 키나 네트워크를 확인해주세요.")

    def _parse_arguments(self, function_call_obj) -> Dict[str, Any]:
        """함수 인자 파싱 (안전장치 포함)"""
        args_dict = {}
        try:
            if hasattr(function_call_obj, "args"):
                raw_args = function_call_obj.args
                
                if isinstance(raw_args, dict):
                    args_dict = raw_args
                else:
                    try:
                        args_dict = dict(raw_args)
                    except (TypeError, ValueError):
                        if hasattr(raw_args, "__dict__"): 
                            args_dict = dict(raw_args.__dict__)
            
            # JSON 문자열로 들어온 경우 처리
            if not args_dict and hasattr(function_call_obj, "args"):
                import json
                try:
                    args_str = str(function_call_obj.args)
                    if args_str.strip().startswith('{'):
                         args_dict = json.loads(args_str)
                except:
                    pass
        except Exception as e:
            logger.warning(f"인자 파싱 경고: {e}")
        return args_dict

    def _try_parse_fake_function_call(self, text: str) -> Optional[tuple]:
        """
        모델이 텍스트로 'Called function: ...' 형태를 출력했을 때 이를 감지하고 파싱합니다.
        Returns: (func_name, func_args) or None
        """
        try:
            import re
            import ast
            
            # 패턴: "Called function: search_files with args: {'query': 'test'}"
            pattern = r"Called function: (\w+) with args: (\{.*\})"
            match = re.search(pattern, text)
            
            if match:
                func_name = match.group(1)
                args_str = match.group(2)
                
                # 안전한 평가를 위해 ast.literal_eval 사용
                # 하지만 JSON이 아닐 수도 있으므로 주의
                try:
                    func_args = ast.literal_eval(args_str)
                    if isinstance(func_args, dict):
                        return func_name, func_args
                except:
                    # JSON 파싱 시도
                    try:
                        func_args = json.loads(args_str.replace("'", '"'))
                        return func_name, func_args
                    except:
                        pass
                        
            return None
        except Exception as e:
            logger.warning(f"Fake function call parsing failed: {e}")
            return None

    async def process_message(self, db: Session, message: str, session_id: Optional[str] = None) -> Dict[str, Any]:
        """사용자 메시지 처리 메인 로직"""
        session_id = self._get_or_create_session(db, session_id)
        
        history = self._load_history_from_db(db, session_id)
        current_message = message
        function_results_summary = []
        
        first_turn = True
        
        try:
            # 최대 5턴까지만 허용 (무한 루프 방지)
            for _ in range(5):
                # 1. API 호출
                if USE_NEW_API:
                    contents = []
                    for h in history:
                        role = h["role"]
                        part_text = h["parts"][0].get("text", "") if h["parts"] else ""
                        if part_text:
                            contents.append(types.Content(role=role, parts=[types.Part(text=part_text)]))
                    
                    if first_turn:
                        self._save_message_to_db(db, session_id, "user", [{"text": message}])
                        history.append({"role": "user", "parts": [{"text": message}]})
                        first_turn = False
                        
                        contents.append(types.Content(role="user", parts=[types.Part(text=message)]))
                    else:
                        pass 

                    config = types.GenerateContentConfig(
                        tools=self.tools_config,
                        system_instruction=self.system_instruction
                    )
                    response = await self._call_gemini_api_with_retry(contents=contents, config=config)
                    
                else:
                    if first_turn:
                        self._save_message_to_db(db, session_id, "user", [{"text": message}])
                        first_turn = False
                        msg_to_send = message
                    else:
                        msg_to_send = current_message
                        
                    response = await self._call_gemini_api_with_retry(contents=msg_to_send, history=history)

                # 2. 응답 검증
                candidates = response.candidates
                if not candidates:
                    raise ValueError("API 응답에 내용이 없습니다.")
                
                content = candidates[0].content
                parts = content.parts
                
                func_call_part = None
                response_text_acc = ""
                
                for p in parts:
                    if hasattr(p, "text") and p.text:
                        response_text_acc += p.text
                    
                    if not func_call_part:
                        if hasattr(p, "function_call") and p.function_call:
                            func_call_part = p
                
                # 3. 함수 호출 여부 확인
                if func_call_part:
                    func_call = func_call_part.function_call
                    func_name = func_call.name
                    func_args = self._parse_arguments(func_call)
                    
                    if response_text_acc.strip():
                        self._save_message_to_db(db, session_id, "model", [{"text": response_text_acc}])
                        history.append({"role": "model", "parts": [{"text": response_text_acc}]})
                    
                    self._save_message_to_db(db, session_id, "model", [{"text": f"Called function: {func_name} with args: {func_args}"}])
                    history.append({"role": "model", "parts": [{"text": f"Called function: {func_name} with args: {func_args}"}]})
                    
                    result = self._execute_function(func_name, func_args)
                    
                    function_results_summary.append({
                        "function_name": func_name,
                        "result": result
                    })
                    
                    result_json = json.dumps(result, ensure_ascii=False)
                    
                    result_msg = f"함수 '{func_name}' 실행 결과: {result_json}."
                    self._save_message_to_db(db, session_id, "user", [{"text": result_msg}])
                    history.append({"role": "user", "parts": [{"text": result_msg}]})
                    
                    current_message = result_msg
                    continue 

                else:
                    # --- [경로 B] 최종 텍스트 응답 ---
                    response_text = response_text_acc
                    
                    # [Fallback] 모델이 도구 호출 대신 텍스트로 로그를 출력한 경우 감지
                    fake_call = self._try_parse_fake_function_call(response_text)
                    if fake_call:
                        func_name, func_args = fake_call
                        logger.warning(f"⚠️ Fake function call detected: {func_name} | Args: {func_args}")
                        
                        # DB에 저장 (모델이 말한 것으로)
                        self._save_message_to_db(db, session_id, "model", [{"text": response_text}])
                        history.append({"role": "model", "parts": [{"text": response_text}]})
                        
                        # 함수 실행 로직 재사용
                        result = self._execute_function(func_name, func_args)
                        function_results_summary.append({
                            "function_name": func_name,
                            "result": result
                        })
                        
                        result_json = json.dumps(result, ensure_ascii=False)
                        result_msg = f"함수 '{func_name}' 실행 결과: {result_json}."
                        
                        self._save_message_to_db(db, session_id, "user", [{"text": result_msg}])
                        history.append({"role": "user", "parts": [{"text": result_msg}]})
                        
                        current_message = result_msg
                        continue # 루프 계속 진행

                    self._save_message_to_db(db, session_id, "model", [{"text": response_text}])
                    
                    response_data = {
                        "message": response_text,
                        "session_id": session_id
                    }
                    
                    for res in function_results_summary:
                        if res["function_name"] in ["search_files", "search_directories"]:
                            r = res["result"]
                            if r.get("success") and (r.get("files") or r.get("directories")):
                                response_data["search_results"] = {
                                    "type": "files" if "files" in res["function_name"] else "directories",
                                    "items": r.get("files") or r.get("directories", [])
                                }
                    
                    return response_data

            return {"error": "처리 횟수 초과 (루프 감지)", "session_id": session_id}

        except Exception as e:
            logger.error(f"Agent Error: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {
                "error": "죄송합니다. 처리 중 오류가 발생했습니다.",
                "details": str(e),
                "session_id": session_id
            }