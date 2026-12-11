"""Local immutable candidate bundles, explicit reviews and gated releases."""
import argparse
import copy
import difflib
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from build_dataset import read_lines, clean
from runtime_paths import ROOT

CHECKS=('current_validity','archive_visibility','materials_completeness','applicable_scope','conflicts_resolved')

def digest(data):
    return hashlib.sha256(data).hexdigest()

def encoded(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,indent=2).encode('utf-8')

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def atomic(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        temp.write_bytes(encoded(value))
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)

class Catalog:
    def __init__(self,root=ROOT):
        self.root=Path(root).resolve()
        self.home=self.root/'catalog'

    def local(self,path):
        result=(self.root/path).resolve()
        if not result.is_relative_to(self.root):
            raise ValueError('资料路径必须位于项目目录内')
        return result

    def relative(self,path):
        return path.relative_to(self.root).as_posix()

    def folder(self,candidate):
        if not re.fullmatch(r'[0-9a-f]{64}',candidate):
            raise ValueError('无效候选版本编号')
        return self.home/'candidates'/candidate

    def validate(self,docs,chunks):
        if not docs or not chunks or len({d['doc_id'] for d in docs})!=len(docs):
            raise ValueError('资料为空或文档编号重复')
        expected={}
        for doc in docs:
            if not re.fullmatch(r'[A-Z0-9_]{1,16}',doc['doc_id']):
                raise ValueError('文档编号不符合索引格式')
            from urllib.parse import urlparse
            url=urlparse(doc['source_url'])
            if url.scheme!='https' or not (url.hostname or '').endswith('.gov.cn') or url.username or url.password:
                raise ValueError('本入口仅接受HTTPS政府网站来源')
            path=self.local(doc['snapshot_path'])
            if digest(path.read_bytes())!=doc['snapshot_sha256']:
                raise ValueError('来源快照hash不一致：'+doc['doc_id'])
            lines=read_lines(path)
            for name in ('raw_source','provenance'):
                if doc.get(name+'_path') and digest(self.local(doc[name+'_path']).read_bytes())!=doc.get(name+'_sha256'):
                    raise ValueError('原文件或位置映射hash不一致')
            for section in doc['sections']:
                sid=doc['doc_id']+':'+section['kind']
                if sid in expected or section['section_id']!=sid or not re.fullmatch(r'[a-z_]{1,60}',section['kind']):
                    raise ValueError('章节编号重复或不一致')
                numbers=section['evidence_lines']
                if not numbers or any(type(n)!=int or n not in lines for n in numbers):
                    raise ValueError('无效证据行号')
                exact='\n'.join(clean(lines[n]) for n in numbers)
                if exact!=section['text'] or not exact or '已归档' in exact or '您访问的链接' in exact:
                    raise ValueError('章节与快照不一致或含页面杂项：'+sid)
                expected[sid]=(doc,section)
            for rule in doc.get('material_rules',[]):
                ev=rule['evidence']
                quote='\n'.join(lines[n] for n in range(ev['line_start'],ev['line_end']+1))
                if ev['source_id']!=doc['doc_id'] or ev['quote']!=quote or not quote or self.local(ev['snapshot_path']).read_bytes()!=path.read_bytes():
                    raise ValueError('材料规则的证据不一致')
        seen=set()
        if len({c['chunk_id'] for c in chunks})!=len(chunks):
            raise ValueError('分块编号重复')
        for c in chunks:
            sid=c['doc_id']+':'+c['section_kind']
            if sid not in expected or sid in seen:
                raise ValueError('分块章节缺失或重复')
            seen.add(sid)
            doc,section=expected[sid]
            if any(c[k]!=doc[k] for k in ('version_id','source_url','title','production_ready','review_state')) or c['text']!=section['text'] or c['evidence_lines']!=section['evidence_lines'] or c['heading']!=section['heading'] or c['city']!=doc['region']['city']:
                raise ValueError('分块与父文档不一致：'+sid)
        if seen!=set(expected):
            raise ValueError('存在未生成分块的章节')

    def import_bundle(self,documents,sections):
        docs=read(self.local(documents))
        chunks=[json.loads(s) for s in self.local(sections).read_text(encoding='utf-8').splitlines() if s.strip()]
        self.validate(docs,chunks)
        identity=digest(encoded(dict(documents=docs,sections=chunks)))
        folder=self.folder(identity)
        if (folder/'manifest.json').exists():
            self.load(identity)
            return identity
        # Exclusive folder reservation prevents concurrent imports from overwriting snapshots.
        folder.mkdir(parents=True,exist_ok=False)
        docs=copy.deepcopy(docs)
        files={}
        for doc in docs:
            target=folder/'evidence'/(doc['doc_id']+'.txt')
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(self.local(doc['snapshot_path']).read_bytes())
            doc['snapshot_path']=self.relative(target)
            for rule in doc.get('material_rules',[]):
                rule['evidence']['snapshot_path']=self.relative(target)
            files[self.relative(target)]=digest(target.read_bytes())
            for name in ('raw_source','provenance'):
                if doc.get(name+'_path'):
                    original=self.local(doc[name+'_path'])
                    attachment=folder/'evidence'/(doc['doc_id']+'_'+name+original.suffix)
                    attachment.write_bytes(original.read_bytes())
                    doc[name+'_path']=self.relative(attachment)
                    files[self.relative(attachment)]=digest(attachment.read_bytes())
        (folder/'documents.json').write_bytes(encoded(docs))
        (folder/'sections.jsonl').write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in chunks),encoding='utf-8')
        for name in ('documents.json','sections.jsonl'):
            files[self.relative(folder/name)]=digest((folder/name).read_bytes())
        self.validate(docs,chunks)
        atomic(folder/'manifest.json',dict(candidate_id=identity,created_at=datetime.now(timezone.utc).isoformat(),
               input_hashes=files,documents_path=self.relative(folder/'documents.json'),
               sections_path=self.relative(folder/'sections.jsonl')))
        return identity

    def load(self,candidate):
        folder=self.folder(candidate)
        manifest=read(folder/'manifest.json')
        if manifest['candidate_id']!=candidate:
            raise ValueError('候选标识不一致')
        for path,sha in manifest['input_hashes'].items():
            local=self.local(path)
            if not local.is_relative_to(folder) or digest(local.read_bytes())!=sha:
                raise ValueError('候选资料被修改，必须重新导入')
        for name in ('documents_path','sections_path'):
            if manifest[name] not in manifest['input_hashes']:
                raise ValueError('候选入口未绑定hash')
        docs=read(self.local(manifest['documents_path']))
        chunks=[json.loads(s) for s in self.local(manifest['sections_path']).read_text(encoding='utf-8').splitlines()]
        self.validate(docs,chunks)
        return manifest,docs,chunks

    def compare(self,candidate):
        _,docs,_=self.load(candidate)
        pointer=read(self.root/'run/active_index.json')
        path=self.local(pointer['documents_path'])
        # Snapshot both metadata and chapters, not just the vector corpus hash.
        old={d['doc_id']:d for d in read(path)}
        new={d['doc_id']:d for d in docs}
        changes=[]
        for did in sorted(old.keys()|new.keys()):
            before,after=old.get(did),new.get(did)
            if before is None or after is None:
                changes.append(dict(doc_id=did,kind='added' if before is None else 'removed'))
                continue
            metadata={k:dict(before=before.get(k),after=after.get(k)) for k in before.keys()|after.keys()
                      if k not in {'sections','snapshot_path','material_rules','raw_source_path','provenance_path'} and before.get(k)!=after.get(k)}
            # Paths only change when copied into the immutable bundle.
            rules=lambda d:[dict(r,evidence={k:v for k,v in r['evidence'].items() if k!='snapshot_path'}) for r in d.get('material_rules',[])]
            if rules(before)!=rules(after):
                metadata['material_rules']=dict(before=rules(before),after=rules(after))
            a={s['kind']:s for s in before['sections']}; b={s['kind']:s for s in after['sections']}
            for kind in sorted(a.keys()|b.keys()):
                if a.get(kind)!=b.get(kind):
                    changes.append(dict(doc_id=did,kind='section',section=kind,
                        diff='\n'.join(difflib.unified_diff(a.get(kind,{}).get('text','').splitlines(),b.get(kind,{}).get('text','').splitlines(),fromfile='active',tofile='candidate',lineterm='')),
                        before=a.get(kind),after=b.get(kind)))
            if metadata:
                changes.append(dict(doc_id=did,kind='metadata',fields=metadata))
        result=dict(candidate_id=candidate,baseline_documents_sha256=digest(path.read_bytes()),changes=changes)
        atomic(self.home/'reports'/(candidate+'.diff.json'),result)
        return result

    @staticmethod
    def blockers(doc):
        reasons=list(doc.get('blockers',[]))
        if doc.get('effective_status')!='verified_current': reasons.append('current_validity_unverified')
        if doc.get('archive_status')!='not_archived': reasons.append('archive_visibility_unverified')
        return sorted(set(reasons))

    def review(self,candidate,doc_id,decision,reviewer,note,checks=None):
        _,docs,_=self.load(candidate)
        doc=next((d for d in docs if d['doc_id']==doc_id),None)
        if doc is None or decision not in {'approve','reject'} or not reviewer.strip() or not note.strip():
            raise ValueError('需要有效文档、决定、审核人及说明')
        checks=checks or {}
        if decision=='approve' and (self.blockers(doc) or any(not isinstance(checks.get(k),str) or not checks[k].strip() for k in CHECKS)):
            raise ValueError('仍有资料阻断项，或五项审核依据未填写，不能通过')
        event=dict(candidate_id=candidate,manifest_sha256=digest((self.folder(candidate)/'manifest.json').read_bytes()),
                   doc_id=doc_id,decision=decision,reviewer=reviewer.strip(),note=note.strip(),checks=checks,
                   reviewed_at=datetime.now(timezone.utc).isoformat())
        # One exclusive event file per decision; a new decision never erases the old one.
        dest=self.home/'reviews'/candidate
        dest.mkdir(parents=True,exist_ok=True)
        with (dest/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')+'_'+uuid.uuid4().hex+'.json')).open('xb') as f:
            f.write(encoded(event))
        return event

    def status(self,candidate):
        _,docs,_=self.load(candidate)
        reviews={}
        for path in sorted((self.home/'reviews'/candidate).glob('*.json')):
            event=read(path)
            if event['candidate_id']!=candidate or event['manifest_sha256']!=digest((self.folder(candidate)/'manifest.json').read_bytes()):
                raise ValueError('审核记录未绑定当前资料包')
            reviews[event['doc_id']]=event
        rows=[]
        for d in docs:
            event=reviews.get(d['doc_id'])
            blocks=self.blockers(d)
            approved=bool(event and event['decision']=='approve' and not blocks and all(isinstance(event['checks'].get(k),str) and event['checks'][k].strip() for k in CHECKS))
            rows.append(dict(doc_id=d['doc_id'],title=d['title'],blockers=blocks,
                             decision=event['decision'] if event else 'pending',approved=approved))
        return dict(candidate_id=candidate,documents=rows,release_allowed=all(r['approved'] for r in rows))

    def release(self,candidate):
        status=self.status(candidate)
        if not status['release_allowed']:
            raise ValueError('发布被阻止：所有文档必须解除阻断项并逐一审核通过')
        manifest,docs,chunks=self.load(candidate)
        folder=self.home/'releases'/candidate
        if (folder/'release.json').exists():
            return self.verify_release(self.relative(folder/'release.json'))
        folder.mkdir(parents=True,exist_ok=False)
        for d in docs:
            d.update(production_ready=True,review_state='published')
        for c in chunks:
            c.update(production_ready=True,review_state='published')
        (folder/'documents.json').write_bytes(encoded(docs))
        (folder/'sections.jsonl').write_text(''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in chunks),encoding='utf-8')
        hashes=dict(manifest['input_hashes'])
        for path in [folder/'documents.json',folder/'sections.jsonl',self.folder(candidate)/'manifest.json',*(self.home/'reviews'/candidate).glob('*.json')]:
            hashes[self.relative(path)]=digest(path.read_bytes())
        result=dict(candidate_id=candidate,documents_path=self.relative(folder/'documents.json'),
                    sections_path=self.relative(folder/'sections.jsonl'),input_hashes=hashes,production_ready=True)
        atomic(folder/'release.json',result)
        return self.verify_release(self.relative(folder/'release.json'))

    def verify_release(self,path):
        path=self.local(path)
        release=read(path)
        if path!=self.home/'releases'/release['candidate_id']/'release.json' or not self.status(release['candidate_id'])['release_allowed']:
            raise ValueError('发布包位置或当前审核状态无效')
        for relative,sha in release['input_hashes'].items():
            if digest(self.local(relative).read_bytes())!=sha:
                raise ValueError('发布包hash校验失败')
        # Expected approved candidate determines the payload; self-declared hashes alone cannot publish other text.
        _,docs,chunks=self.load(release['candidate_id'])
        for row in docs+chunks:
            row.update(production_ready=True,review_state='published')
        if read(self.local(release['documents_path']))!=docs or [json.loads(s) for s in self.local(release['sections_path']).read_text(encoding='utf-8').splitlines()]!=chunks:
            raise ValueError('发布包与已审核内容不一致')
        return release

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    commands=parser.add_subparsers(dest='command',required=True)
    imp=commands.add_parser('import'); imp.add_argument('--documents',required=True); imp.add_argument('--sections',required=True)
    for name in ('diff','status','release'):
        commands.add_parser(name).add_argument('candidate')
    rev=commands.add_parser('review'); rev.add_argument('candidate'); rev.add_argument('--doc-id',required=True)
    rev.add_argument('--decision',choices=['approve','reject'],required=True); rev.add_argument('--reviewer',required=True)
    rev.add_argument('--note',required=True); rev.add_argument('--checks',help='五项审核依据JSON文件，值为依据说明')
    args=parser.parse_args(argv); catalog=Catalog()
    if args.command=='import': result=dict(candidate_id=catalog.import_bundle(args.documents,args.sections))
    elif args.command=='review': result=catalog.review(args.candidate,args.doc_id,args.decision,args.reviewer,args.note,read(Path(args.checks)) if args.checks else None)
    else: result=getattr(catalog,args.command if args.command!='diff' else 'compare')(args.candidate)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
