"""Local import-management endpoints. They never approve or publish data."""
import logging
import threading
from fastapi import APIRouter,HTTPException,Request,Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel,ConfigDict,Field
from document_import import ImportWorkspace,MAX_BYTES,fetch_page

logger=logging.getLogger('beijing-guide')

class WebRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    url:str=Field(min_length=10,max_length=2048)

class PrepareRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    doc_id:str=Field(min_length=1,max_length=16)
    title:str=Field(min_length=1,max_length=300)
    source_url:str=Field(min_length=10,max_length=2048)
    confirmed:bool=False
    page_date:str|None=Field(default=None,max_length=10)
    exclude_blocks:list[int]=Field(default_factory=list,max_length=6000)

class SourceCheckRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    source_url:str|None=Field(default=None,max_length=2048)

def import_router(workspace=None):
    router=APIRouter(prefix='/api/imports',tags=['资料导入'])
    workspace=workspace or ImportWorkspace()
    slots=threading.BoundedSemaphore(2)
    def bounded(operation,*args,**kwargs):
        if not slots.acquire(blocking=False): raise HTTPException(429,'正在解析其他资料，请稍后重试')
        try:
            return operation(*args,**kwargs)
        except (ValueError,KeyError) as exc:
            raise HTTPException(422,str(exc)) from None
        except FileNotFoundError:
            raise HTTPException(404,'解析记录不存在或相关资料已移除') from None
        except HTTPException: raise
        except Exception as exc:
            logger.error('Document import failed: %s',type(exc).__name__)
            raise HTTPException(422,'文件无法解析或保存，请检查格式、是否损坏及D盘可用空间') from None
        finally: slots.release()

    @router.post('/file')
    async def parse_file(request:Request,filename:str=Query(min_length=1,max_length=200)):
        if request.headers.get('content-type','').split(';')[0]!='application/octet-stream':
            raise HTTPException(415,'文件上传需要application/octet-stream')
        chunks=[]; size=0
        async for chunk in request.stream():
            size+=len(chunk)
            if size>MAX_BYTES: raise HTTPException(413,'文件不能超过12MB')
            chunks.append(chunk)
        return await run_in_threadpool(bounded,workspace.parse,b''.join(chunks),filename)

    @router.post('/web')
    def parse_web(request:WebRequest):
        def operation():
            raw,url=fetch_page(request.url)
            return workspace.parse(raw,'official-page.html',source_url=url)
        return bounded(operation)

    @router.get('/{preview_id}')
    def preview(preview_id:str): return bounded(workspace.load,preview_id)

    @router.post('/{preview_id}/source-check')
    def source_check(preview_id:str,request:SourceCheckRequest):
        def operation():
            from source_match import check_source
            parsed=workspace.load(preview_id)
            return check_source(workspace.root,parsed['source_sha256'],request.source_url or None)
        return bounded(operation)

    @router.post('/{preview_id}/candidate')
    def prepare(preview_id:str,request:PrepareRequest):
        return bounded(workspace.prepare,preview_id,**request.model_dump())

    return router
