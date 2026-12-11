"""Pairwise failure analysis and a small verified input archive for current_v1."""
from runtime_paths import configure_runtime,ROOT
configure_runtime()
import json,zipfile
from catalog import atomic,digest
from evaluate_current import HOME,load_inputs,verify_freeze

def build():
    m,_,cases=load_inputs();f=verify_freeze(m)
    report=json.loads((HOME/'development_vectors.json').read_text(encoding='utf-8'))
    dev={c['case_id']:c for c in cases if c['split']=='development'}
    methods=report['methods']['global'];dense={r['case_id']:r for r in methods['dense']['details']};hybrid={r['case_id']:r for r in methods['hybrid']['details']}
    rows=[]
    for cid,c in dev.items():
        if dense[cid]['metrics']['5']['all_evidence'] and hybrid[cid]['metrics']['5']['all_evidence']:continue
        rows.append(dict(case_id=cid,question=c['question'],required_evidence_groups=c['required_evidence_groups'],dense_top10=dense[cid]['retrieved_section_ids'],hybrid_top10=hybrid[cid]['retrieved_section_ids'],hybrid_missing_groups_at5=[g for g in c['required_evidence_groups'] if not set(g).intersection(hybrid[cid]['retrieved_section_ids'][:5])],hybrid_missing_groups_at10=[g for g in c['required_evidence_groups'] if not set(g).intersection(hybrid[cid]['retrieved_section_ids'])]))
    pair=dict(dense_complete_hybrid_incomplete=sum(dense[c]['metrics']['5']['all_evidence']>hybrid[c]['metrics']['5']['all_evidence'] for c in dev),hybrid_complete_dense_incomplete=sum(dense[c]['metrics']['5']['all_evidence']<hybrid[c]['metrics']['5']['all_evidence'] for c in dev),both_incomplete=sum(not dense[c]['metrics']['5']['all_evidence'] and not hybrid[c]['metrics']['5']['all_evidence'] for c in dev))
    summary=dict(independent_evaluation=False,case_count=len(dev),freeze_sha256=digest((HOME/'freeze.json').read_bytes()),report_sha256=digest((HOME/'development_vectors.json').read_bytes()),paired_all_evidence_at5=pair,failures=rows,online_strategy_changed=False,reserve_evaluated=False)
    atomic(HOME/'analysis.json',summary)
    archive=HOME/'frozen_inputs.zip'
    if not archive.exists():
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for path in sorted(set(f['hashes'])|{'evaluation/current_v1/freeze.json','runtime_paths.py','catalog.py'}):z.write(ROOT/path,path)
    with zipfile.ZipFile(archive) as z:
        if any(digest(z.read(path))!=expected for path,expected in f['hashes'].items()):raise ValueError('Archived frozen input mismatch')
    atomic(HOME/'archive_manifest.json',dict(sha256=digest(archive.read_bytes()),frozen_files_verified=len(f['hashes']),extra_runtime_files=['runtime_paths.py','catalog.py'],note='Extra runtime files are archived for convenience, not retroactively claimed in original freeze. Model weights, credentials and external environment are not bundled.'))
    print(dict(cases=len(dev),paired=pair,archived_frozen_inputs_verified=True,reserve_evaluated=False))

if __name__=='__main__':build()
