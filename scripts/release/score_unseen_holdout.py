"""Offline accounting of a frozen unseen-source bank and source review receipts.

Never calls the app/provider. Parts may contain disjoint first attempts from the
same frozen candidate; duplicate attempts or changed candidates are rejected.
Missing/interrupted turns stay in the original denominator.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import argparse
import csv
import hashlib
import json
from pathlib import Path
import statistics


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ranked(record):
    events=(record.get('trace') or {}).get('events',[])
    captures=[e for e in events if e['event']=='pre_generation_retrieval']
    if len(captures)>1:raise ValueError('ambiguous_retrieval_capture')
    if not captures:return []
    capture=captures[0];results=capture['results']
    if [r['effective_rank'] for r in results]!=list(range(1,len(results)+1)):
        raise ValueError('unverified_retrieval_order')
    generation=next((e for e in events if e['event']=='generation_request'),None)
    if generation and capture['monotonic_ns']>=generation['monotonic_ns']:
        raise ValueError('retrieval_after_generation')
    return results


def hit(results,groups,k):
    present={(r['doc_id'],r['chunk_id']) for r in results[:k]}
    return bool(groups) and all(any(s and all((g['doc_id'],i) in present for i in s)
        for s in g['support_sets']) for g in groups)


def ratio(n,d):
    return {'correct':n,'denominator':d,'percent':100*n/d if d else None}


def score(gold,records,reviews):
    keys=[(r['case_id'],r['turn']) for r in records]
    if len(set(keys))!=len(keys):raise ValueError('duplicate_prediction')
    index=dict(zip(keys,records));review={(r['case_id'],r['turn']):r for r in reviews}
    expected={(c['id'],i) for c in gold['cases'] for i in range(1,len(c['turns'])+1)}
    if set(review)!=expected or len(review)!=len(reviews) or not set(index)<=expected:
        raise ValueError('incomplete_or_extra_review')
    rows=[];source=defaultdict(lambda:{k:[0,0] for k in (1,3,5)})
    for case in gold['cases']:
        for turn,t in enumerate(case['turns'],1):
            key=case['id'],turn;r=index.get(key,{});v=review[key]
            if r and r['request']['question']!=t['question']:raise ValueError('question_binding_mismatch')
            results=ranked(r);groups=v['source_groups']
            needed=[(g['doc'],g['fact']) for g in t['source_groups']]
            if [(g['doc'],g['fact']) for g in groups]!=needed:raise ValueError('changed_source_requirements')
            present={(e['doc_id'],e['chunk_id']) for e in results}
            for g in groups:
                if g['doc_id']!=gold['source_aliases'][g['doc']]:raise ValueError('wrong_source_owner')
                for s in g['support_sets']:
                    if not s or not all((g['doc_id'],i) in present for i in s):raise ValueError('unobserved_support')
            response=r.get('response',{});answer=response.get('answer',{})
            if type(v['answer_correct']) is not bool or type(v['semantic_citation']) is not bool:
                raise ValueError('invalid_review_verdict')
            usable=bool(r.get('http_status')==200 and answer.get('answer') and not response.get('provider_status'))
            if (v['answer_correct'] or v['semantic_citation']) and not usable:
                raise ValueError('failed_or_missing_turn_cannot_pass')
            if v['semantic_citation'] and not answer.get('citations'):raise ValueError('no_citation_cannot_pass')
            citation_support=v['citation_support']
            if (len(citation_support)!=len(answer.get('citations',[]))
                    or any(type(x) is not bool for x in citation_support)):
                raise ValueError('incomplete_citation_review')
            positive=t.get('retrieval_positive',True)
            hits={k:hit(results,groups,k) for k in (1,3,5)}
            for doc in {g['doc'] for g in groups}:
                own=[g for g in groups if g['doc']==doc]
                for k in (1,3,5):
                    source[doc][k][0]+=hit(results,own,k);source[doc][k][1]+=1
            rows.append(dict(case_id=case['id'],turn=turn,group=case['group'],
                question=t['question'],final_answer=answer.get('answer'),answer_correct=v['answer_correct'],
                semantic_citation=v['semantic_citation'],retrieval_positive=positive,
                citation_support=citation_support,
                recall_hits=hits,required_source_groups=groups,critical_hallucinations=v['critical_hallucinations'],
                failure_stage=v['failure_stage'],notes=v['notes'],citations=answer.get('citations',[]),
                provider_status=response.get('provider_status'),http_status=r.get('http_status'),
                elapsed_seconds=r.get('elapsed_seconds'),stages_ms=(r.get('trace') or {}).get('stages_ms',{})))
    positive=[r for r in rows if r['retrieval_positive']]
    conditional=[r for r in positive if r['recall_hits'][5]]
    ctx=[r for r in rows if r['group']=='CTX'];ids={r['case_id'] for r in ctx}
    durations=sorted(r['elapsed_seconds'] for r in rows if r['elapsed_seconds'] is not None)
    metrics=dict(candidate=gold['candidate'],turns=len(rows),observed_turns=len(records),
        answer_accuracy=ratio(sum(r['answer_correct'] for r in rows),len(rows)),
        recall={str(k):ratio(sum(r['recall_hits'][k] for r in positive),len(positive)) for k in (1,3,5)},
        conditional_generation_accuracy=ratio(sum(r['answer_correct'] for r in conditional),len(conditional)),
        semantic_citation_coverage=ratio(sum(r['semantic_citation'] for r in positive),len(positive)),
        emitted_citation_precision=ratio(sum(sum(r['citation_support']) for r in rows),sum(len(r['citation_support']) for r in rows)),
        per_source_recall={d:{str(k):ratio(*v) for k,v in value.items()} for d,value in source.items()},
        by_group={g:ratio(sum(r['answer_correct'] for r in rows if r['group']==g),sum(r['group']==g for r in rows)) for g in sorted({r['group'] for r in rows})},
        multi_turn_conversations=ratio(sum(all(r['answer_correct'] for r in ctx if r['case_id']==i) for i in ids),len(ids)),
        critical_hallucinations=sum(r['critical_hallucinations'] for r in rows),
        provider_error_turns=sum(bool(r['provider_status']) for r in rows),missing_turns=len(rows)-len(records),
        failure_stages=dict(Counter(r['failure_stage'] for r in rows if not r['answer_correct'])),
        latency_seconds={'observed':len(durations),'p50':statistics.median(durations) if durations else None,
            'p95_nearest_rank':durations[min(len(durations)-1,int(__import__('math').ceil(.95*len(durations)))-1)] if durations else None},
        review_kind=gold['review_kind'],ocr_extraction_accuracy='NOT VERIFIED',
        production_cross_user_leakage='NOT VERIFIED')
    return rows,metrics


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,required=True);a=p.parse_args();root=a.root
    freeze=json.loads((root/'freeze.json').read_text('utf-8'))
    for name,value in freeze['artifact_sha256'].items():
        if sha(name)!=value:raise ValueError('frozen_artifact_changed')
    packet=json.loads((root/'reviews.json').read_text('utf-8'));records=[];candidate=None
    for name,value in packet['trace_parts_sha256'].items():
        path=root/name
        if sha(path)!=value:raise ValueError('review_trace_binding_mismatch')
        manifest=json.loads((path.parent/'manifest.json').read_text('utf-8'))
        now=manifest['runtime_files_sha256']
        if candidate is not None and now!=candidate:raise ValueError('candidate_mixing')
        candidate=now
        records.extend(json.loads(s) for s in path.read_text('utf-8').splitlines() if s.strip())
    gold=json.loads((root/'gold.json').read_text('utf-8'))
    pin=json.loads(Path('evaluation/campusai-fix-iteration/offline-v89-state.json').read_text('utf-8'))
    if candidate!=pin['runtime_files_sha256']:raise ValueError('candidate_pin_mismatch')
    rows,metrics=score(gold,records,packet['reviews'])
    (root/'metrics.json').write_text(json.dumps(metrics,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    with (root/'results.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader()
        for r in rows:writer.writerow({k:json.dumps(v,ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in r.items()})
    print(json.dumps(metrics,ensure_ascii=False))


if __name__=='__main__':main()
