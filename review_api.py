import logging
from typing import Literal
from fastapi import APIRouter,HTTPException
from pydantic import BaseModel,ConfigDict,Field
from review_management import ReviewManager

class ReviewRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    doc_id:str=Field(min_length=1,max_length=16)
    decision:Literal['approve','reject']
    reviewer:str=Field(min_length=1,max_length=100)
    note:str=Field(min_length=1,max_length=4000)
    checks:dict[str,str]=Field(default_factory=dict)

class RevisionRequest(ReviewRequest):
    resolutions:dict[str,str]=Field(default_factory=dict)
    confirmed:bool=False

class ActivateRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    expected_active_sha256:str=Field(pattern='^[a-f0-9]{64}$')
    confirmed:bool=False

def review_router(manager=None):
    manager=manager or ReviewManager()
    router=APIRouter(prefix='/api/reviews',tags=['资料审核'])
    def run(fn,*args,**kwargs):
        try: return fn(*args,**kwargs)
        except FileNotFoundError: raise HTTPException(404,'候选或构建文件不存在') from None
        except (ValueError,KeyError) as exc: raise HTTPException(409,str(exc)) from None
        except Exception as exc:
            logging.getLogger('beijing-guide').error('Review operation failed: %s',type(exc).__name__)
            raise HTTPException(503,'操作未完成，请检查依赖或本机日志；未确认发布成功') from None
    @router.get('')
    def listing(): return run(manager.listing)
    @router.get('/{candidate}')
    def detail(candidate:str): return run(manager.detail,candidate)
    @router.post('/{candidate}/decision')
    def decision(candidate:str,body:ReviewRequest):
        with manager.lock:
            return run(manager.catalog.review,candidate,**body.model_dump())
    @router.post('/{candidate}/revision')
    def revise(candidate:str,body:RevisionRequest):
        data=body.model_dump(); data.pop('decision')
        return run(manager.revise,candidate,**data)
    @router.post('/{candidate}/build')
    def build(candidate:str): return run(manager.build,candidate)
    @router.post('/{candidate}/activate')
    def activate(candidate:str,body:ActivateRequest): return run(manager.activate,candidate,**body.model_dump())
    return router
