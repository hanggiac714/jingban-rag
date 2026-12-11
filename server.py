"""Local API with optional durable MySQL sessions and transactional turns."""
from runtime_paths import configure_runtime
configure_runtime()

import argparse
import logging
import threading
import time
import uuid
import copy
from dataclasses import dataclass, field

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, field_validator

from dialogue import Conversation, DialogueEngine
from llm_client import ModelResponseError
from settings import SETTINGS
from mysql_store import StorageConflict
from telemetry import capture,span,failure_snapshot
from runtime_identity import PROCESS_CODE

logger = logging.getLogger('beijing-guide')

@dataclass
class Session:
    session_id: str
    last_access: float
    conversation: Conversation = field(default_factory=Conversation)
    lock: threading.Lock = field(default_factory=threading.Lock)
    revision: int = 0
    results: dict = field(default_factory=dict)

class SessionStore:
    def __init__(self, max_sessions=200, ttl=3600, clock=None,repository=None):
        self.sessions = {}
        self.repository=repository
        self.max_sessions, self.ttl, self.clock = max_sessions, ttl, clock or (time.time if repository else time.monotonic)
        self.lock = threading.Lock()

    def get(self,session_id=None,creation_key=None):
        with self.lock:
            now = self.clock()
            expired = [sid for sid,s in self.sessions.items() if now-s.last_access>self.ttl and not s.lock.locked()]
            for sid in expired:
                del self.sessions[sid]
            if session_id is not None:
                session = self.sessions.get(session_id)
                if not session:
                    if not self.repository: raise KeyError(session_id)
                    state,revision,expiry=self.repository.load_session(session_id,now)
                    self._capacity()
                    session=Session(session_id,now,conversation=state,revision=revision)
                    self.sessions[session_id]=session
            else:
                sid=str(uuid.uuid5(uuid.NAMESPACE_URL,'beijing-guide:'+creation_key)) if creation_key else str(uuid.uuid4())
                session=self.sessions.get(sid)
                if session is None:
                    self._capacity()
                    if self.repository:
                        state,revision,expiry=self.repository.create_session(sid,now,self.ttl)
                        session=Session(sid,now,conversation=state,revision=revision)
                    else: session=Session(sid,now)
                    self.sessions[sid]=session
            session.last_access = now
            return session

    def _capacity(self):
        if len(self.sessions)<self.max_sessions: return
        candidates=[s for s in self.sessions.values() if not s.lock.locked()]
        if not self.repository or not candidates: raise OverflowError('Session capacity reached')
        oldest=min(candidates,key=lambda s:s.last_access)
        del self.sessions[oldest.session_id]

    def refresh(self,session):
        if self.repository:
            state,revision,expiry=self.repository.load_session(session.session_id,self.clock())
            session.conversation,session.revision=state,revision

    def cached_result(self,session,request_id,message):
        if self.repository: return self.repository.cached_result(session.session_id,request_id,message)
        cached=session.results.get(request_id)
        if cached and cached['message']!=message: raise StorageConflict('同一请求编号不能用于不同问题')
        return cached['response'] if cached else None

    def saved_result(self,session,request_id):
        if self.repository:return self.repository.saved_result(session.session_id,request_id)
        cached=session.results.get(request_id)
        return copy.deepcopy(cached['response']) if cached else None

    def commit(self,session,state,message,result):
        if self.repository:
            result,state,revision=self.repository.save_turn(session.session_id,session.revision,state,message,result,self.clock(),self.ttl)
            session.revision=revision
        else:
            session.results[result['request_id']]=dict(message=message,response=copy.deepcopy(result),feedback=None)
            if len(session.results)>100: session.results.pop(next(iter(session.results)))
        session.conversation=state
        session.last_access=self.clock()
        return result

    def list_turns(self,session):
        if self.repository: return self.repository.list_turns(session.session_id)
        return list(session.results.values())

    def feedback(self,session,turn_id,rating,comment):
        if self.repository: return self.repository.save_feedback(session.session_id,turn_id,rating,comment)
        if turn_id not in session.results: raise KeyError(turn_id)
        session.results[turn_id]['feedback']=dict(rating=rating,comment=comment)

class ChatRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    message: str = Field(min_length=1,max_length=1500)
    session_id: uuid.UUID | None = None
    request_id: uuid.UUID = Field(default_factory=uuid.uuid4)

    @field_validator('message')
    @classmethod
    def strip_message(cls,value):
        if not value.strip():
            raise ValueError('问题不能为空')
        return value.strip()

class FeedbackRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    session_id: uuid.UUID
    turn_id: uuid.UUID
    rating: str
    comment: str = Field(default='',max_length=2000)

    @field_validator('rating')
    @classmethod
    def valid_rating(cls,value):
        if value not in {'helpful','unhelpful'}: raise ValueError('反馈值无效')
        return value

def create_app(engine=None,include_drafts=False,repository=None):
    app = FastAPI(title='北京证件办事助手（开发版）',version='0.1.0')
    web_root=Path(__file__).resolve().parent/'web'
    app.mount('/assets',StaticFiles(directory=web_root),name='assets')
    from import_api import import_router
    app.include_router(import_router())
    from review_api import review_router
    app.include_router(review_router())

    @app.get('/reviews',include_in_schema=False)
    def review_page():
        return FileResponse(web_root/'reviews.html',media_type='text/html',headers={'Cache-Control':'no-store'})

    @app.get('/imports',include_in_schema=False)
    def import_page():
        return FileResponse(web_root/'imports.html',media_type='text/html',headers={'Cache-Control':'no-store'})
    if repository is None and engine is None and SETTINGS.session_backend=='mysql':
        from mysql_store import MySQLRepository
        repository=MySQLRepository()
    app.state.sessions = SessionStore(repository=repository)
    app.state.engine = engine
    from quality_api import quality_router
    app.include_router(quality_router(repository))

    @app.get('/quality',include_in_schema=False)
    def quality_page():
        return FileResponse(web_root/'quality.html',media_type='text/html',headers={'Cache-Control':'no-store'})
    engine_lock = threading.Lock()

    def get_engine():
        with engine_lock:
            if app.state.engine is None:
                from llm_client import JSONModelClient
                from live_retriever import LiveRetriever
                app.state.engine = DialogueEngine(JSONModelClient(),LiveRetriever(),include_drafts=include_drafts)
            return app.state.engine

    def session_for(sid,creation_key=None):
        try:
            return app.state.sessions.get(sid,creation_key)
        except KeyError:
            raise HTTPException(404,'会话不存在或已过期，请不带session_id开始新会话。')
        except OverflowError:
            raise HTTPException(503,'当前会话较多，请稍后再试。')
        except Exception as exc:
            logger.error('Session storage failure: %s',type(exc).__name__)
            raise HTTPException(503,'会话存储暂时不可用，请稍后重试。')

    @app.get('/')
    def index():
        return {'service':'北京证件办事助手','docs':'/docs','chat_endpoint':'/api/chat','chat_ui':'/chat'}

    @app.get('/chat',include_in_schema=False)
    def chat_page():
        return FileResponse(web_root/'index.html',media_type='text/html',headers={'Cache-Control':'no-store'})

    @app.get('/knowledge',include_in_schema=False)
    def knowledge_page():
        return FileResponse(web_root/'knowledge.html',media_type='text/html',headers={'Cache-Control':'no-store'})

    @app.get('/api/knowledge')
    def knowledge_metadata():
        try:
            from knowledge_status import document_status
            current=get_engine()
            result=document_status(current.retriever,current.include_drafts)
            return JSONResponse(result,headers={'Cache-Control':'no-store'})
        except Exception as exc:
            logger.error('Knowledge metadata failure: %s',type(exc).__name__)
            raise HTTPException(503,'当前资料清单暂时无法读取，请稍后重试。') from None

    @app.get('/health')
    def health():
        try:
            current = get_engine()
            if repository: repository.check_ready()
            if hasattr(current.retriever,'check_ready'):
                current.retriever.check_ready()
            else:
                current.retriever.connect()
            return {'status':'ok','data_mode':'draft' if current.include_drafts else 'published',
                    'model':getattr(current.model,'model','injected'),
                    'knowledge_documents':len(getattr(current.retriever,'documents',{})),
                    'knowledge_sections':len(getattr(current.retriever,'chunks',{})),
                    'loaded_collection':getattr(current.retriever,'collection',None),
                    'session_storage':'mysql' if repository else 'memory','vector_model_loaded':getattr(current.retriever,'model',None) is not None,
                    'retrieval_mode':getattr(current.retriever,'retrieval_mode','hybrid'),
                    'runtime_identity':PROCESS_CODE.status()}
        except Exception as exc:
            logger.error('Health dependency failure: %s',type(exc).__name__)
            raise HTTPException(503,'服务依赖尚未就绪，请检查模型配置、Milvus和会话存储。')

    @app.post('/api/chat')
    def chat(request:ChatRequest):
        request_id=str(request.request_id)
        session = session_for(str(request.session_id) if request.session_id else None,request_id)
        with session.lock:
            trace=None
            try:
                app.state.sessions.refresh(session)
                cached=app.state.sessions.cached_result(session,request_id,request.message)
                if cached: return cached
                state=copy.deepcopy(session.conversation)
                with capture(request_id) as trace:
                    with span('dialogue'):
                        current=get_engine()
                        result=current.respond(state,request.message)
                diagnostics=trace.snapshot()
                response=dict(result,session_id=session.session_id,request_id=request_id,turn_id=request_id,
                              retrieval_policy=getattr(getattr(current,'retriever',None),'retrieval_mode','hybrid'),telemetry=diagnostics)
                return app.state.sessions.commit(session,state,request.message,response)
            except StorageConflict as exc:
                raise HTTPException(409,dict(session_id=session.session_id,request_id=request_id,message=str(exc),telemetry=failure_snapshot(trace,exc)))
            except KeyError:
                raise HTTPException(404,'会话不存在或已过期，请开始新会话。')
            except ModelResponseError as exc:
                logger.error('Structured model response rejected: %s',type(exc).__name__)
                raise HTTPException(502,{'session_id':session.session_id,'request_id':request_id,'message':str(exc),'telemetry':failure_snapshot(trace,exc)})
            except ImportError as exc:
                logger.error('Local model import failure: %s',str(exc))
                raise HTTPException(503,{'session_id':session.session_id,'request_id':request_id,'message':'本地检索模型暂未加载成功，请使用同一请求重试。','telemetry':failure_snapshot(trace,exc)})
            except Exception as exc:
                logger.error('Chat dependency failure: %s',type(exc).__name__)
                raise HTTPException(503,{'session_id':session.session_id,'request_id':request_id,'message':'暂时未能完成或保存回答，请使用同一请求重试。','telemetry':failure_snapshot(trace,exc)})

    @app.get('/api/requests/{request_id}')
    def request_status(request_id:uuid.UUID,session_id:uuid.UUID|None=None):
        key=str(request_id)
        sid=str(session_id) if session_id else str(uuid.uuid5(uuid.NAMESPACE_URL,'beijing-guide:'+key))
        headers={'Cache-Control':'no-store'}
        # An explicit session lookup never creates a session or invokes the engine.
        try:session=session_for(sid)
        except HTTPException as exc:
            raise HTTPException(exc.status_code,exc.detail,headers=headers) from None
        if not session.lock.acquire(blocking=False):
            return JSONResponse(dict(status='session_busy',session_id=sid,request_id=key),status_code=202,headers=headers)
        try:
            app.state.sessions.refresh(session)
            result=app.state.sessions.saved_result(session,key)
            if result is None:
                return JSONResponse(dict(status='not_saved',session_id=sid,request_id=key),status_code=202,headers=headers)
            return JSONResponse(dict(status='saved',session_id=sid,request_id=key,response=result),headers=headers)
        except KeyError:
            raise HTTPException(404,'会话不存在或已过期，未确认原请求结果。',headers=headers) from None
        except Exception as exc:
            logger.error('Request recovery failure: %s',type(exc).__name__)
            raise HTTPException(503,'暂时无法查询原请求结果，请稍后重试。',headers=headers) from None
        finally:session.lock.release()

    @app.get('/api/sessions/{session_id}')
    def get_session(session_id:uuid.UUID):
        session = session_for(str(session_id))
        with session.lock:
            try:
                app.state.sessions.refresh(session)
                return {'session_id':session.session_id,'history':session.conversation.history,
                        'confirmed_conditions':session.conversation.facts,'pending_question':session.conversation.pending_slot,
                        'turns':app.state.sessions.list_turns(session),'history_limit':100,
                        'session_storage':'mysql' if repository else 'memory'}
            except KeyError: raise HTTPException(404,'会话已过期，请开始新会话。')
            except Exception as exc:
                logger.error('Session restore failure: %s',type(exc).__name__)
                raise HTTPException(503,'历史记录暂时不可用，请稍后重试。')

    @app.post('/api/feedback')
    def feedback(request:FeedbackRequest):
        session=session_for(str(request.session_id))
        with session.lock:
            try:
                app.state.sessions.refresh(session)
                app.state.sessions.feedback(session,str(request.turn_id),request.rating,request.comment.strip())
                return dict(saved=True,rating=request.rating)
            except KeyError: raise HTTPException(404,'未找到本会话的对话记录。')
            except Exception as exc:
                logger.error('Feedback storage failure: %s',type(exc).__name__)
                raise HTTPException(503,'反馈未能保存，请稍后重试。')

    return app

app = create_app()

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include-drafts',action='store_true',help='explicitly enable source-reading of unverified development drafts')
    parser.add_argument('--port',type=int,default=SETTINGS.port)
    args = parser.parse_args()
    import uvicorn
    uvicorn.run(create_app(include_drafts=args.include_drafts),host='127.0.0.1',port=args.port)
