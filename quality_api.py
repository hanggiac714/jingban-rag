"""Read-only feedback review over persisted answer and evidence snapshots."""
import logging,uuid
from typing import Literal
from fastapi import APIRouter,HTTPException,Query

def quality_router(repository):
    router=APIRouter(prefix='/api/quality',tags=['问答反馈复核'])
    def read(method,*args):
        if repository is None:raise HTTPException(503,'反馈复核需要MySQL持久化存储。')
        try:return getattr(repository,method)(*args)
        except KeyError:raise HTTPException(404,'未找到这条反馈。')
        except Exception as exc:
            logging.getLogger('beijing-guide').error('Feedback review unavailable: %s',type(exc).__name__)
            raise HTTPException(503,'反馈记录暂时不可用，请稍后重试。')

    @router.get('/feedback')
    def listing(rating:Literal['all','helpful','unhelpful']='unhelpful',offset:int=Query(0,ge=0,le=10000),limit:int=Query(20,ge=1,le=50)):
        return read('feedback_page',rating,offset,limit)

    @router.get('/feedback/{turn_id}')
    def detail(turn_id:uuid.UUID):return read('feedback_detail',str(turn_id))

    return router
