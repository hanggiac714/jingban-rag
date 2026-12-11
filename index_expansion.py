"""Build a separate combined development index; publish its pointer last."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()

import configparser
import hashlib
import gzip
import json
import os
from pathlib import Path
from build_dataset import read_lines,clean
from vector_experiment import COURSE,embeddings,model_identity
from settings import SETTINGS
from connections import milvus_connection

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def validate_documents(documents):
    if len({d['doc_id'] for d in documents})!=len(documents):
        raise ValueError('Duplicate document ID')
    for doc in documents:
        path=(ROOT/doc['snapshot_path']).resolve()
        if not path.is_relative_to(ROOT.resolve()) or sha(path)!=doc['snapshot_sha256']:
            raise ValueError('Source integrity failure: '+doc['doc_id'])
        lines=read_lines(path)
        for section in doc['sections']:
            text='\n'.join(clean(lines[n]) for n in section['evidence_lines'])
            if not text or text!=section['text'] or '已归档' in text or '您访问的链接' in text:
                raise ValueError('Section integrity failure: '+section['section_id'])

def encode_incrementally(chunks,texts,model_path,key):
    cache=ROOT/'cache'/('expanded_'+key[:16]+'.json.gz')
    if cache.exists():
        with gzip.open(cache,'rt',encoding='utf-8') as stream:
            return json.load(stream)
    known={}
    active=ROOT/'run/active_index.json'
    old_encoded=None
    if active.exists():
        old=json.loads(active.read_text(encoding='utf-8'))
        old_chunks_path=ROOT/old['sections_path']
        if old.get('model_fingerprint')==model_identity(model_path) and sha(old_chunks_path)==old['corpus_sha256']:
            old_key=hashlib.sha256(json.dumps({'corpus':old['corpus_sha256'],'model':old['model_fingerprint'],'format':'title heading section v1'},sort_keys=True).encode()).hexdigest()
            old_cache=ROOT/'cache'/('expanded_'+old_key[:16]+'.json.gz')
            if old_cache.exists():
                with gzip.open(old_cache,'rt',encoding='utf-8') as stream:
                    old_encoded=json.load(stream)
                previous=[json.loads(line) for line in old_chunks_path.read_text(encoding='utf-8').splitlines()]
                if len(previous)==len(old_encoded['documents']):
                    known={c['chunk_id']:(c['title']+' '+c['heading']+' '+c['text'],v) for c,v in zip(previous,old_encoded['documents'])}
    missing=[(i,text) for i,(c,text) in enumerate(zip(chunks,texts)) if c['chunk_id'] not in known or known[c['chunk_id']][0]!=text]
    if not known:
        return embeddings(texts,[],model_path,4,cache)
    print(f'Reusing {len(chunks)-len(missing)} unchanged vectors; encoding {len(missing)} new sections',flush=True)
    fresh=embeddings([text for _,text in missing],[],model_path,4,ROOT/'cache'/('expanded_partial_'+key[:16]+'.json.gz')) if missing else old_encoded
    by_position={i:v for (i,_),v in zip(missing,fresh['documents'])}
    result={k:v for k,v in fresh.items() if k!='documents'}
    result['documents']=[by_position[i] if i in by_position else known[c['chunk_id']][1] for i,c in enumerate(chunks)]
    result['max_input_tokens']=max(old_encoded['max_input_tokens'],fresh['max_input_tokens'])
    result['reused_document_vectors']=len(chunks)-len(missing)
    with gzip.open(cache,'wt',encoding='utf-8') as stream:
        json.dump(result,stream)
    return result

def main():
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group()
    source.add_argument('--release',help='经人工审核的catalog/releases/.../release.json')
    source.add_argument('--candidate',help='仅构建候选的独立开发索引，不允许切换活动指针')
    parser.add_argument('--activate',action='store_true',help='发布包建库成功后切换活动指针；不指定只构建待验收索引')
    args=parser.parse_args()
    if args.candidate and args.activate:
        parser.error('候选开发索引不能使用--activate，必须先完成正式审核发布流程')
    os.environ['HF_HUB_OFFLINE']='1'
    os.environ['TRANSFORMERS_OFFLINE']='1'
    base_docs=ROOT/'draft/documents.json'
    base_chunks=ROOT/'draft/sections.jsonl'
    extra_docs=ROOT/'candidates/identity/documents.json'
    extra_chunks=ROOT/'candidates/identity/sections.jsonl'
    document_inputs=[base_docs,extra_docs,ROOT/'candidates/outbound/documents.json']
    section_inputs=[base_chunks,extra_chunks,ROOT/'candidates/outbound/sections.jsonl']
    release=None; candidate_manifest=None
    if args.release:
        from catalog import Catalog
        release=Catalog().verify_release(args.release)
        docs=json.loads((ROOT/release['documents_path']).read_text(encoding='utf-8'))
        chunks=[json.loads(line) for line in (ROOT/release['sections_path']).read_text(encoding='utf-8').splitlines()]
    elif args.candidate:
        from catalog import Catalog
        candidate_manifest,docs,chunks=Catalog().load(args.candidate)
        for row in docs+chunks:
            row.update(production_ready=False,review_state='draft')
    else:
        docs=[d for path in document_inputs for d in json.loads(path.read_text(encoding='utf-8'))]
        chunks=[json.loads(line) for path in section_inputs for line in path.read_text(encoding='utf-8').splitlines()]
    validate_documents(docs)
    if len({c['chunk_id'] for c in chunks})!=len(chunks):
        raise ValueError('Duplicate chunk ID')
    payload=''.join(json.dumps(c,ensure_ascii=False)+'\n' for c in chunks).encode('utf-8')
    corpus_hash=hashlib.sha256(payload).hexdigest()
    folder=ROOT/'index'/('release_'+release['candidate_id'] if release else 'candidate_'+args.candidate if args.candidate else corpus_hash[:16])
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'documents.json').write_text(json.dumps(docs,ensure_ascii=False,indent=2),encoding='utf-8')
    (folder/'sections.jsonl').write_bytes(payload)
    model_path=SETTINGS.models_dir/'bge-m3'
    texts=[c['title']+' '+c['heading']+' '+c['text'] for c in chunks]
    key=hashlib.sha256(json.dumps({'corpus':corpus_hash,'model':model_identity(model_path),'format':'title heading section v1'},sort_keys=True).encode()).hexdigest()
    encoded=encode_incrementally(chunks,texts,model_path,key)
    from pymilvus import MilvusClient,DataType
    client=MilvusClient(**milvus_connection().kwargs(15))
    collection='beijing_guide_pilot_expanded_'+corpus_hash[:12]
    marker='beijing-expansion:'+key
    if client.has_collection(collection):
        if client.describe_collection(collection).get('description')!=marker:
            raise ValueError('Collection ownership marker mismatch')
    else:
        schema=client.create_schema(auto_id=False,enable_dynamic_field=False,description=marker)
        schema.add_field('id',DataType.VARCHAR,is_primary=True,max_length=128)
        schema.add_field('dense_vector',DataType.FLOAT_VECTOR,dim=len(encoded['documents'][0]['dense']))
        schema.add_field('sparse_vector',DataType.SPARSE_FLOAT_VECTOR)
        for name,size in [('doc_id',16),('section_id',100),('text',16000),('source_url',1024),('city',32),('corpus_hash',64)]:
            schema.add_field(name,DataType.VARCHAR,max_length=size)
        schema.add_field('production_ready',DataType.BOOL)
        index=client.prepare_index_params()
        index.add_index('dense_vector',index_type='FLAT',metric_type='IP')
        index.add_index('sparse_vector',index_type='SPARSE_INVERTED_INDEX',metric_type='IP',params={'drop_ratio_build':0.0})
        client.create_collection(collection_name=collection,schema=schema,index_params=index,consistency_level='Strong')
    rows=[{'id':c['chunk_id'],'dense_vector':v['dense'],'sparse_vector':{int(k):float(x) for k,x in v['sparse'].items()},
           'doc_id':c['doc_id'],'section_id':c['doc_id']+':'+c['section_kind'],'text':c['text'],
           'source_url':c['source_url'],'city':c['city'],'corpus_hash':corpus_hash,'production_ready':bool(release)}
          for c,v in zip(chunks,encoded['documents'])]
    client.upsert(collection_name=collection,data=rows)
    client.flush(collection_name=collection)
    client.load_collection(collection_name=collection)
    count=client.query(collection_name=collection,filter='',output_fields=['count(*)'])[0]['count(*)']
    if count!=len(chunks):
        raise ValueError('Index count mismatch')
    manifest={'collection':collection,'corpus_sha256':corpus_hash,'rows':count,'documents':len(docs),
              'documents_path':(folder/'documents.json').relative_to(ROOT).as_posix(),
              'sections_path':(folder/'sections.jsonl').relative_to(ROOT).as_posix(),
              'input_hashes':release['input_hashes'] if release else dict(candidate_manifest['input_hashes']) if candidate_manifest else {p.relative_to(ROOT).as_posix():sha(p) for p in document_inputs+section_inputs},
              'model_fingerprint':model_identity(model_path),'production_ready':bool(release)}
    if release:
        # Recheck decisions and immutable files after the potentially long embedding step.
        Catalog().verify_release(args.release)
        manifest['release_path']=args.release
    if candidate_manifest:
        Catalog().load(args.candidate)
        candidate_path=Catalog().folder(args.candidate)/'manifest.json'
        manifest['input_hashes'][candidate_path.relative_to(ROOT).as_posix()]=sha(candidate_path)
        manifest.update(candidate_id=args.candidate,purpose='candidate_development_validation')
    # Bind the exact files served by LiveRetriever, including metadata-only updates.
    for path in [folder/'documents.json',folder/'sections.jsonl']:
        manifest['input_hashes'][path.relative_to(ROOT).as_posix()]=sha(path)
    (folder/'index_manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    # Only switch the active pointer once all documents are indexed and counted.
    activate=not args.candidate and (not release or args.activate)
    if activate:
        from catalog import atomic
        old=ROOT/'run/active_index.json'
        if old.exists():
            history=ROOT/'run/index_history'
            atomic(history/(hashlib.sha256(old.read_bytes()).hexdigest()+'.json'),json.loads(old.read_text(encoding='utf-8')))
        atomic(old,manifest)
    client.close()
    print(json.dumps({'collection':collection,'documents':len(docs),'sections':count,
                     'activated':activate,'manifest':str(folder/'index_manifest.json')},ensure_ascii=False),flush=True)

if __name__=='__main__':
    main()
