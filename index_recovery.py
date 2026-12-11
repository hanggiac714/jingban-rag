"""Preview and explicitly apply a validated index-pointer recovery; no Milvus writes."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import argparse,json,configparser,socket
from pathlib import Path
from datetime import datetime,timezone
from catalog import Catalog,atomic,digest
from settings import SETTINGS
from supplemental_evidence import load_sources
from vector_experiment import model_identity
from connections import milvus_connection

REGISTRIES=('identity','outbound','beijing_locations','hk_locations','outbound_materials','residence_flow','overseas','outbound_online_v2')
CODE=('index_recovery.py','dialogue.py','live_retriever.py','server.py','settings.py','connections.py','outbound_parts.py','residence_parts.py','material_display.py','supplemental_evidence.py','config/project.ini')

def fingerprint(value):return digest(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode())

def serving():
    with socket.socket() as s:
        s.settimeout(.5);return s.connect_ex(('127.0.0.1',SETTINGS.port))==0

def connect():
    from pymilvus import MilvusClient
    return MilvusClient(**milvus_connection().kwargs(10))

class Recovery:
    def __init__(self,root=ROOT,client_factory=connect,model_probe=None,service_probe=serving,registries=REGISTRIES):
        self.root=Path(root).resolve();self.catalog=Catalog(self.root);self.client_factory=client_factory
        self.model_probe=model_probe or (lambda:model_identity(SETTINGS.models_dir/'bge-m3'))
        self.service_probe=service_probe;self.registries=registries

    def local(self,path):return self.catalog.local(path)
    def read(self,path):return json.loads(self.local(path).read_text(encoding='utf-8'))

    def dependencies(self):
        paths={p for p in CODE if self.local(p).exists()}
        for name in self.registries:
            paths.add(f'review/{name}/sources.json')
            paths.update(s['snapshot_path'] for s in load_sources(self.root/'review'/name,root=self.root))
        return {p:digest(self.local(p).read_bytes()) for p in sorted(paths)}

    def validate(self,target,allow_drafts):
        path=self.local(target);relative=path.relative_to(self.root)
        if not (relative.parent==Path('run/index_history') or (relative.name=='index_manifest.json' and relative.parts[0]=='index')):
            raise ValueError('Target must be a saved index/history manifest')
        m=self.read(relative)
        if m.get('candidate_id'):raise ValueError('Unreleased candidate index cannot be activated')
        if not m.get('production_ready') and not allow_drafts:raise ValueError('Draft target needs explicit include-drafts')
        for p,h in m['input_hashes'].items():
            if digest(self.local(p).read_bytes())!=h:raise ValueError('Target inputs changed')
        docs=self.read(m['documents_path']);raw=self.local(m['sections_path']).read_bytes()
        chunks=[json.loads(l) for l in raw.decode('utf-8').splitlines()]
        if digest(raw)!=m['corpus_sha256']:raise ValueError('Target corpus mismatch')
        self.catalog.validate(docs,chunks)
        if len(docs)!=m['documents'] or len(chunks)!=m['rows']:raise ValueError('Target counts mismatch')
        if m.get('production_ready'):
            release=self.catalog.verify_release(m['release_path'])
            if release['documents_path']!=m['documents_path'] or release['sections_path']!=m['sections_path']:raise ValueError('Target is not the verified release payload')
            if any(not d['production_ready'] or d['review_state']!='published' or d['effective_status']!='verified_current' or d['archive_status']!='not_archived' for d in docs):raise ValueError('Target publication flags invalid')
        current_model=self.model_probe()
        if current_model!=m['model_fingerprint']:raise ValueError('Target embedding model differs')
        if m['collection']!='beijing_guide_pilot_expanded_'+m['corpus_sha256'][:12]:raise ValueError('Unexpected target collection identity')
        key=digest(json.dumps(dict(corpus=m['corpus_sha256'],model=current_model,format='title heading section v1'),sort_keys=True).encode())
        marker='beijing-expansion:'+key;client=self.client_factory()
        try:
            if not client.has_collection(m['collection'],timeout=10):raise ValueError('Target collection missing')
            if client.describe_collection(m['collection'],timeout=10).get('description')!=marker:raise ValueError('Target collection ownership mismatch')
            count=client.query(collection_name=m['collection'],filter='',output_fields=['count(*)'],timeout=15,consistency_level='Strong')[0]['count(*)']
            if count!=len(chunks):raise ValueError('Target collection row count mismatch')
            fields=['id','doc_id','section_id','text','source_url','city','corpus_hash','production_ready']
            for start in range(0,len(chunks),128):
                batch=chunks[start:start+128];expected={c['chunk_id']:dict(id=c['chunk_id'],doc_id=c['doc_id'],section_id=c['doc_id']+':'+c['section_kind'],text=c['text'],source_url=c['source_url'],city=c['city'],corpus_hash=m['corpus_sha256'],production_ready=bool(m.get('production_ready'))) for c in batch}
                rows=client.query(collection_name=m['collection'],filter='id in '+json.dumps(list(expected)),output_fields=fields,limit=len(batch)+1,timeout=15,consistency_level='Strong')
                if len(rows)!=len(expected) or {r.get('id') for r in rows}!=set(expected):raise ValueError('Target row identities mismatch')
                if any(any(r.get(k)!=expected[r['id']][k] for k in fields) for r in rows):raise ValueError('Target row content or publication mismatch')
        finally:client.close()
        # Capture exact immutable payloads even for old manifests that did not bind them.
        files={str(relative).replace('\\','/'):digest(path.read_bytes())}
        for p in [m['documents_path'],m['sections_path'],*m['input_hashes'],*(d['snapshot_path'] for d in docs)]:files[p]=digest(self.local(p).read_bytes())
        return dict(manifest=m,documents=docs,files=files,remote=dict(collection=m['collection'],validated_rows=len(chunks),ownership_verified=True,all_text_rows_matched=True))

    def prepare(self,target,allow_drafts=False):
        before=self.local('run/active_index.json').read_bytes();active=json.loads(before)
        checked=self.validate(target,allow_drafts)
        if active==checked['manifest']:raise ValueError('Target is already active')
        if active.get('production_ready') and not checked['manifest'].get('production_ready'):raise ValueError('Cannot downgrade published pointer to draft')
        current_docs=self.read(active['documents_path']);deps=self.dependencies()
        if self.local('run/active_index.json').read_bytes()!=before:raise ValueError('Active pointer changed during planning')
        old={d['doc_id'] for d in current_docs};new={d['doc_id'] for d in checked['documents']}
        plan=dict(schema_version=1,created_at=datetime.now(timezone.utc).isoformat(),active_pointer_sha256=digest(before),target_path=self.local(target).relative_to(self.root).as_posix(),target_manifest=checked['manifest'],target_files=checked['files'],dependencies=deps,allow_drafts=allow_drafts,coverage=dict(before_documents=len(old),after_documents=len(new),removed_doc_ids=sorted(old-new),added_doc_ids=sorted(new-old)),remote=checked['remote'],scope='Index pointer only; code, scoped references and historical MySQL turns are not rolled back',restart_required=True)
        return dict(plan=plan,plan_sha256=fingerprint(plan))

    def apply(self,wrapper):
        plan=wrapper['plan']
        if wrapper.get('plan_sha256')!=fingerprint(plan) or plan.get('schema_version')!=1:raise ValueError('Recovery plan changed')
        if self.service_probe():raise ValueError('Stop the configured local API before applying recovery')
        lock=self.local('run/index_recovery.lock');lock.parent.mkdir(parents=True,exist_ok=True)
        with lock.open('x',encoding='utf-8') as handle:handle.write(wrapper['plan_sha256'])
        try:
            active=self.local('run/active_index.json');before=active.read_bytes()
            if digest(before)!=plan['active_pointer_sha256']:raise ValueError('Stale recovery plan: active pointer changed')
            if self.dependencies()!=plan['dependencies']:raise ValueError('Recovery dependencies changed')
            target=self.validate(plan['target_path'],plan['allow_drafts'])
            if target['manifest']!=plan['target_manifest'] or target['files']!=plan['target_files']:raise ValueError('Recovery target changed')
            if json.loads(before).get('production_ready') and not target['manifest'].get('production_ready'):raise ValueError('Cannot downgrade published pointer to draft')
            if active.read_bytes()!=before or self.dependencies()!=plan['dependencies']:raise ValueError('Inputs changed during recovery validation')
            history='run/index_history/'+digest(before)+'.json';backup=self.local(history)
            if backup.exists() and self.read(history)!=json.loads(before):raise ValueError('Conflicting history backup')
            if not backup.exists():atomic(backup,json.loads(before))
            receipt=dict(plan_sha256=wrapper['plan_sha256'],before_sha256=digest(before),target_manifest_sha256=fingerprint(target['manifest']),backup_path=history,restart_required=True,scope=plan['scope'])
            # Save intent before commit. A crash can be resolved against pointer/plan hashes.
            receipt_path=self.local('run/index_recovery_receipts/'+wrapper['plan_sha256']+'.json')
            atomic(receipt_path,dict(receipt,status='prepared'))
            atomic(active,target['manifest'])
            receipt.update(status='pointer_committed',after_sha256=digest(active.read_bytes()))
            atomic(receipt_path,receipt)
            return receipt
        finally:lock.unlink(missing_ok=True)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='action',required=True)
    plan=sub.add_parser('plan');plan.add_argument('--target',required=True);plan.add_argument('--plan',required=True);plan.add_argument('--include-drafts',action='store_true')
    apply=sub.add_parser('apply');apply.add_argument('--plan',required=True)
    a=p.parse_args(argv);recovery=Recovery()
    if a.action=='plan':
        output=recovery.local(a.plan);output.parent.mkdir(parents=True,exist_ok=True)
        if output.exists():raise FileExistsError('Keep original recovery plan')
        result=recovery.prepare(a.target,a.include_drafts)
        with output.open('x',encoding='utf-8') as stream:json.dump(result,stream,ensure_ascii=False,indent=2)
        print(json.dumps(dict(plan=a.plan,coverage=result['plan']['coverage'],remote=result['plan']['remote'],pointer_changed=False),ensure_ascii=False))
    else:print(json.dumps(recovery.apply(recovery.read(a.plan)),ensure_ascii=False))
    return 0

if __name__=='__main__':raise SystemExit(main())
