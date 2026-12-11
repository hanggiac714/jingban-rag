"""Read-only live retriever for the content-addressed Milvus pilot collection."""
import configparser
import hashlib
import json
import os
import threading
from pathlib import Path
from settings import SETTINGS
from telemetry import span,mark
from connections import milvus_connection

ROOT = Path(__file__).resolve().parent
COURSE = SETTINGS.course_root

class LiveRetriever:
    def __init__(self,manifest_path=None):
        active=ROOT/'run/active_index.json'
        selected=(ROOT/manifest_path).resolve() if manifest_path else (active if active.exists() else ROOT/'evaluation/vector_report.json')
        if not selected.resolve().is_relative_to(ROOT.resolve()): raise ValueError('索引清单路径必须位于项目目录内')
        report=json.loads(selected.read_text(encoding='utf-8'))
        if report.get('candidate_id'):
            from catalog import Catalog
            Catalog().load(report['candidate_id'])
            if report.get('production_ready'): raise ValueError('候选开发索引不能声明为已发布')
        if report.get('release_path'):
            from catalog import Catalog
            Catalog().verify_release(report['release_path'])
        docs_path=(ROOT/report.get('documents_path','draft/documents.json')).resolve()
        chunks_path=(ROOT/report.get('sections_path','draft/sections.jsonl')).resolve()
        if not docs_path.is_relative_to(ROOT.resolve()) or not chunks_path.is_relative_to(ROOT.resolve()):
            raise RuntimeError('Invalid index path')
        for relative,expected in report.get('input_hashes',{}).items():
            path=(ROOT/relative).resolve()
            if not path.is_relative_to(ROOT.resolve()) or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:
                raise RuntimeError('资料发生变化，请重建索引。')
        self.documents = {d['doc_id']:d for d in json.loads(docs_path.read_text(encoding='utf-8'))}
        self.chunks = {c['doc_id']+':'+c['section_kind']:c for c in map(json.loads,chunks_path.read_text(encoding='utf-8').splitlines())}
        self.corpus_hash = hashlib.sha256(chunks_path.read_bytes()).hexdigest()
        if report['corpus_sha256'] != self.corpus_hash:
            raise RuntimeError('资料已更新，需要先重建向量开发集合。')
        self.collection = report['collection']
        if not self.collection.startswith('beijing_guide_pilot_'):
            raise RuntimeError('不是本项目开发集合。')
        self.connection_settings=milvus_connection()
        self.uri = self.connection_settings.uri
        self.database = self.connection_settings.database
        self.client = None
        self.model = None
        self.lock = threading.RLock()
        self.retrieval_mode = SETTINGS.retrieval_mode

    def connect(self):
        if self.client is None:
            from pymilvus import MilvusClient
            client = MilvusClient(**self.connection_settings.kwargs(8))
            if not client.has_collection(self.collection,timeout=8):
                client.close()
                raise RuntimeError('开发集合不存在，请先运行向量入库实验。')
            self.client = client
        return self.client

    def has_published_data(self):
        return any(d['production_ready'] and d['effective_status']=='verified_current'
                   and d['review_state']=='published' and d['archive_status']=='not_archived'
                   for d in self.documents.values())

    def check_ready(self):
        """A cached gRPC client is not proof that the server is still reachable."""
        with self.lock:
            try:
                client = self.connect()
                if not client.has_collection(self.collection,timeout=5):
                    raise RuntimeError('开发集合尚未就绪。')
                return True
            except Exception:
                old_client, self.client = self.client, None
                if old_client is not None:
                    try:
                        old_client.close()
                    except Exception:
                        pass
                raise

    def _load_model(self):
        if self.model is None:
            os.environ['HF_HUB_OFFLINE'] = '1'
            os.environ['TRANSFORMERS_OFFLINE'] = '1'
            os.environ['TOKENIZERS_PARALLELISM'] = 'false'
            import torch
            from FlagEmbedding import BGEM3FlagModel
            torch.set_num_threads(4)
            device = 'cuda:0' if torch.cuda.is_available() else 'cpu'
            self.model = BGEM3FlagModel(str(SETTINGS.models_dir/'bge-m3'),devices=device,
                                       use_fp16=False,batch_size=1,query_max_length=2048,
                                       return_colbert_vecs=False)
        return self.model

    def _source(self, row, number):
        section_id = row['section_id']
        local = self.chunks.get(section_id)
        if not local or local['text'] != row['text'] or local['doc_id'] != row['doc_id']:
            raise RuntimeError('向量库文本与本地证据版本不一致。')
        doc = self.documents[row['doc_id']]
        return {'source_id':f'S{number}', 'doc_id':doc['doc_id'], 'section_id':section_id,
                'section_kind':local['section_kind'],'heading':local['heading'],
                'title':doc['title'],'text':row['text'],'url':doc['source_url'],
                'page_date':doc['page_display_date'],'review_state':doc['review_state'],
                'snapshot_path':doc['snapshot_path'],'evidence_lines':local['evidence_lines'],
                'version_id':doc['version_id']}

    def _direct_sections(self,client,doc_id,kinds,include_drafts):
        required=list(dict.fromkeys(doc_id+':'+kind for kind in kinds))
        expr='doc_id == '+json.dumps(doc_id)+' and corpus_hash == '+json.dumps(self.corpus_hash)+' and section_id in '+json.dumps(required)
        if not include_drafts:expr+=' and production_ready == true'
        rows=client.query(collection_name=self.collection,filter=expr,output_fields=['doc_id','section_id','text','source_url'],timeout=10)
        ids=[r['section_id'] for r in rows]
        if len(ids)!=len(set(ids)) or set(ids)!=set(required) or any(r['doc_id']!=doc_id for r in rows):
            raise RuntimeError('索引章节缺失或重复，请检查资料版本。')
        rows.sort(key=lambda r:required.index(r['section_id']))
        return [self._source(row,i+1) for i,row in enumerate(rows)]

    def retrieve(self,query,doc_id,kinds,include_drafts=False):
        with span('retrieval',policy=getattr(self,'retrieval_mode','hybrid'),doc_id=doc_id,kinds=kinds):
            return self._retrieve(query,doc_id,kinds,include_drafts)

    def _retrieve(self,query,doc_id,kinds,include_drafts=False):
        if doc_id not in self.documents:
            raise ValueError('Unknown document')
        if not include_drafts:
            doc=self.documents[doc_id]
            if not (doc['production_ready'] and doc['effective_status']=='verified_current'
                    and doc['review_state']=='published' and doc['archive_status']=='not_archived'):
                return []
        with self.lock:
            client = self.connect()
            # Only explicit, known structured fields use the optional fast path.
            # Unknown/empty fields keep the existing semantic retrieval path.
            if self.retrieval_mode=='direct_fields' and kinds and all(doc_id+':'+kind in self.chunks for kind in kinds):
                with span('direct_fetch',doc_id=doc_id,kinds=kinds) as event:
                    result=self._direct_sections(client,doc_id,kinds,include_drafts)
                    event['count']=len(result);return result
            if self.retrieval_mode=='direct_fields':mark('retrieval_fallback',reason='fields_unknown_or_empty')
            with span('embedding_model_load',cached=self.model is not None):model = self._load_model()
            if len(model.tokenizer.encode(query))>2048:
                raise ValueError('问题过长，请简化后重试。')
            with span('query_encoding'):
                encoded = model.encode_queries([query],batch_size=1,max_length=2048,
                                                return_dense=True,return_sparse=True,return_colbert_vecs=False)
            from pymilvus import AnnSearchRequest, WeightedRanker
            expr = f'doc_id == {json.dumps(doc_id)} and corpus_hash == "{self.corpus_hash}"'
            if not include_drafts:
                expr += ' and production_ready == true'
            fields = ['doc_id','section_id','text','source_url']
            reqs = [
                AnnSearchRequest([encoded['dense_vecs'][0].tolist()],'dense_vector',
                                 {'metric_type':'IP','params':{}},10,expr=expr),
                AnnSearchRequest([{int(k):float(v) for k,v in encoded['lexical_weights'][0].items()}],
                                 'sparse_vector',{'metric_type':'IP','params':{}},10,expr=expr),
            ]
            with span('hybrid_search',doc_id=doc_id) as event:
                hits = client.hybrid_search(collection_name=self.collection,reqs=reqs,
                                             ranker=WeightedRanker(0.7,0.3),limit=6,
                                             output_fields=fields,timeout=15)[0]
                event['count']=len(hits)
            rows = [h['entity'] for h in hits]
            present = {r['section_id'] for r in rows}
            # User-requested fields, not test labels, determine supplementary fetches.
            required = [doc_id+':'+kind for kind in kinds if doc_id+':'+kind in self.chunks]
            missing = [sid for sid in required if sid not in present]
            if missing:
                with span('field_backfill',requested_count=len(missing)) as event:
                    supplement = client.query(collection_name=self.collection,
                                               filter=expr+' and section_id in '+json.dumps(missing),
                                               output_fields=fields,timeout=10)
                    event['count']=len(supplement)
                rows.extend(supplement)
            if kinds:
                rows = [r for r in rows if r['section_id'] in required]
                rows.sort(key=lambda r:required.index(r['section_id']))
            unique = {r['section_id']:r for r in rows}
            return [self._source(row,i+1) for i,row in enumerate(unique.values())]

    def review_sources(self,doc_id):
        doc = self.documents[doc_id]
        section = next(s for s in doc['sections'] if s['kind']=='eligibility')
        return [
            {'source_id':'R1','title':doc['title'],'url':doc['source_url'],
             'text':section['text'],'page_date':doc['page_display_date'],'review_state':'draft'},
            {'source_id':'R2','title':'朝阳区正式事项页（受理条件待交叉核对）',
             'url':'https://banshi.beijing.gov.cn/pubtask/task/1/110105000000/64efe2fd-dc2c-4be2-b830-a732483368a8.html',
             'text':'请对照该事项页的受理条件与主题指南，相关差异尚未解决。',
             'snapshot_path':'evidence/CROSSCHECK1.txt','evidence_lines':[38,98],
             'review_state':'needs_review'},
        ]
