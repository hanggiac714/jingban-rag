"""Review views, auditable metadata revisions and staged-index activation."""
import copy
import hashlib
import json
import threading
import subprocess
import sys
import uuid
from datetime import datetime,timezone
from catalog import Catalog,CHECKS,read,atomic,digest
from runtime_paths import ROOT

class ReviewManager:
    def __init__(self,root=ROOT,launcher=None):
        self.root=root
        self.catalog=Catalog(root)
        self.lock=threading.RLock()
        self.launcher=launcher or self._launch

    def listing(self):
        rows=[]
        active=read(self.root/'run/active_index.json')
        for path in sorted((self.catalog.home/'candidates').glob('*/manifest.json'),key=lambda p:p.stat().st_mtime_ns,reverse=True):
            try:
                state=self.catalog.status(path.parent.name)
                manifest=read(path)
                rows.append(dict(candidate_id=path.parent.name,created_at=manifest['created_at'],
                    documents=len(state['documents']),approved=sum(d['approved'] for d in state['documents']),
                    rejected=sum(d['decision']=='reject' for d in state['documents']),release_allowed=state['release_allowed'],
                    active_pointer=active.get('release_path')=='catalog/releases/'+path.parent.name+'/release.json'))
            except Exception:
                rows.append(dict(candidate_id=path.parent.name,error='资料完整性检查失败，禁止审核发布'))
        return rows

    def detail(self,candidate):
        manifest,docs,_=self.catalog.load(candidate)
        baseline=self.root/'run/active_index.json'
        diff=self.catalog.compare(candidate)
        for change in diff['changes']:
            if change['kind']=='section':
                a,b=change.get('before') or {},change.get('after') or {}
                change['change_type']='text' if a.get('text')!=b.get('text') else 'position_or_heading'
        history=[read(p) for p in sorted((self.catalog.home/'reviews'/candidate).glob('*.json'))]
        from verification_evidence import load_verification
        verification={}
        for doc in docs:
            try: verification[doc['doc_id']]=load_verification(doc,self.root)
            except (ValueError,KeyError,OSError):
                verification[doc['doc_id']]=dict(error='核验依据完整性检查失败，不能使用本记录',grants_approval=False)
        return dict(candidate_id=candidate,created_at=manifest['created_at'],documents=docs,status=self.catalog.status(candidate),
                    diff=diff,history=history,checks=list(CHECKS),active_pointer_sha256=digest(baseline.read_bytes()),
                    jobs=self.jobs(candidate),active=read(baseline),verification=verification)

    def revise(self,candidate,doc_id,reviewer,note,resolutions,checks,confirmed=False):
        with self.lock:
            _,docs,chunks=self.catalog.load(candidate)
            doc=next((d for d in docs if d['doc_id']==doc_id),None)
            if doc is None: raise ValueError('未知文档')
            blocks=self.catalog.blockers(doc)
            if not confirmed or not reviewer.strip() or not note.strip() or any(not isinstance(resolutions.get(b),str) or not resolutions[b].strip() for b in blocks):
                raise ValueError('须明确确认核验结论，并为每个阻断项填写实际核验依据')
            if any(not isinstance(checks.get(k),str) or not checks[k].strip() for k in CHECKS):
                raise ValueError('五项审核依据必须填写')
            if not blocks: raise ValueError('该文档没有待解除的阻断项，请直接审核')
            doc.update(blockers=[],effective_status='verified_current',archive_status='not_archived',
                       production_ready=False,review_state='draft')
            doc['verification_record']=dict(parent_candidate=candidate,reviewer=reviewer.strip(),note=note.strip(),
                resolutions=resolutions,checks=checks,checked_at=datetime.now(timezone.utc).isoformat())
            for c in chunks:
                if c['doc_id']==doc_id: c.update(production_ready=False,review_state='draft')
            folder=self.root/'imports'/'verification'/uuid.uuid4().hex
            folder.mkdir(parents=True)
            atomic(folder/'documents.json',docs)
            (folder/'sections.jsonl').write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in chunks),encoding='utf-8')
            new=self.catalog.import_bundle(folder.relative_to(self.root)/'documents.json',folder.relative_to(self.root)/'sections.jsonl')
            return dict(candidate_id=new,parent_candidate=candidate,approved=False,message='已派生新候选；核验修订不等于审核通过，新候选须重新审核')

    def job_path(self,job_id):
        return self.root/'run/review_jobs'/(str(uuid.UUID(job_id))+'.json')

    def jobs(self,candidate=None):
        result=[]
        for path in sorted((self.root/'run/review_jobs').glob('*.json'),reverse=True):
            row=read(path)
            if candidate is None or row['candidate_id']==candidate: result.append(row)
        return result

    def _launch(self,job_id):
        flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
        subprocess.Popen([sys.executable,'-X','utf8',str(ROOT/'review_build_worker.py'),job_id],
                         cwd=self.root,creationflags=flags,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)

    def build(self,candidate):
        with self.lock:
            self.catalog.release(candidate)  # Always enforce the same gate as the CLI.
            if any(j['state'] in {'queued','running'} for j in self.jobs()):
                raise ValueError('已有构建任务，请等待完成；异常中断任务需确认进程停止后处理')
            job=dict(job_id=str(uuid.uuid4()),candidate_id=candidate,state='queued',
                     created_at=datetime.now(timezone.utc).isoformat(),message='等待构建；不会切换活动索引')
            atomic(self.job_path(job['job_id']),job)
            try: self.launcher(job['job_id'])
            except Exception:
                job.update(state='failed',message='构建进程启动失败，未切换活动索引')
                atomic(self.job_path(job['job_id']),job)
                raise ValueError(job['message']) from None
            return job

    def staged(self,candidate):
        release_path='catalog/releases/'+candidate+'/release.json'
        release=self.catalog.verify_release(release_path)
        path=self.root/'index'/('release_'+candidate)/'index_manifest.json'
        report=read(path)
        if report.get('release_path')!=release_path or not report.get('production_ready'):
            raise ValueError('待发布索引与发布包不一致')
        for relative,sha in report['input_hashes'].items():
            if digest(self.catalog.local(relative).read_bytes())!=sha: raise ValueError('索引文件完整性检查失败')
        docs=self.catalog.local(report['documents_path']); chunks=self.catalog.local(report['sections_path'])
        if read(docs)!=read(self.catalog.local(release['documents_path'])) or chunks.read_bytes()!=self.catalog.local(release['sections_path']).read_bytes():
            raise ValueError('索引内容不是已审核发布包')
        if report['corpus_sha256']!=digest(chunks.read_bytes()) or report['collection']!='beijing_guide_pilot_expanded_'+report['corpus_sha256'][:12]:
            raise ValueError('集合或语料标识不一致')
        rows=[json.loads(s) for s in chunks.read_text(encoding='utf-8').splitlines()]
        if report['rows']!=len(rows) or report['documents']!=len(read(docs)):
            raise ValueError('索引统计不一致')
        for p in (docs,chunks):
            if report['input_hashes'].get(p.relative_to(self.root).as_posix())!=digest(p.read_bytes()):
                raise ValueError('服务快照未绑定hash')
        return report

    def activate(self,candidate,expected_active_sha256,confirmed=False,client=None):
        with self.lock:
            if not confirmed: raise ValueError('请明确确认切换活动索引')
            active=self.root/'run/active_index.json'
            if digest(active.read_bytes())!=expected_active_sha256: raise ValueError('活动版本已变化，请刷新页面重新比较')
            if any(j['state'] in {'queued','running'} for j in self.jobs()): raise ValueError('构建进行中，不能切换')
            if not any(j['state']=='succeeded' for j in self.jobs(candidate)): raise ValueError('尚无成功的构建任务')
            report=self.staged(candidate)
            owned=client is None
            if owned:
                import configparser
                from settings import SETTINGS
                from pymilvus import MilvusClient
                from connections import milvus_connection
                client=MilvusClient(**milvus_connection().kwargs(10))
            try:
                key=digest(json.dumps({'corpus':report['corpus_sha256'],'model':report['model_fingerprint'],'format':'title heading section v1'},sort_keys=True).encode())
                if not client.has_collection(report['collection']) or client.describe_collection(report['collection']).get('description')!='beijing-expansion:'+key:
                    raise ValueError('Milvus集合不存在或所有权校验失败')
                count=client.query(collection_name=report['collection'],filter='',output_fields=['count(*)'])[0]['count(*)']
                if count!=report['rows']: raise ValueError('Milvus实际行数不一致')
                # Recheck after network operations before changing the pointer.
                self.staged(candidate)
                if digest(active.read_bytes())!=expected_active_sha256: raise ValueError('活动版本已变化，请刷新')
                atomic(self.root/'run/index_history'/(expected_active_sha256+'.json'),read(active))
                atomic(active,report)
                return dict(activated=True,collection=report['collection'],requires_restart=True,
                            message='活动指针已切换；正在运行的服务仍使用旧快照，重启后生效。正式模式请不带--include-drafts启动。')
            finally:
                if owned: client.close()
