"""Rank metrics with AND-between evidence groups and OR-within each group."""
def score_groups(cases,rankings,ks=(1,3,5)):
    if not cases or len(cases)!=len(rankings):raise ValueError('One ranking is required per nonempty case')
    if any(not c['required_evidence_groups'] or any(not g for g in c['required_evidence_groups']) for c in cases):raise ValueError('Empty evidence groups')
    details=[]
    for case,hits in zip(cases,rankings):
        ids=[h['section_id'] for h in hits]
        if len(ids)!=len(set(ids)):raise ValueError('Duplicate ranked section')
        groups=[set(g) for g in case['required_evidence_groups']]
        row=dict(case_id=case['case_id'],retrieved_section_ids=ids,required_evidence_groups=case['required_evidence_groups'],metrics={})
        for k in ks:
            if k<1:raise ValueError('K must be positive')
            covered=sum(bool(g.intersection(ids[:k])) for g in groups)
            first=next((i+1 for i,s in enumerate(ids[:k]) if any(s in g for g in groups)),None)
            row['metrics'][str(k)]=dict(hit=float(covered>0),recall=covered/len(groups),mrr=1/first if first else 0.,all_evidence=float(covered==len(groups)))
        details.append(row)
    return dict(case_count=len(cases),at_k={str(k):{name:sum(r['metrics'][str(k)][name] for r in details)/len(details) for name in ['hit','recall','mrr','all_evidence']} for k in ks},details=details)
