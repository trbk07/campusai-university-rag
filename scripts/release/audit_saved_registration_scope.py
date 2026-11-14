"""Offline registration routing/retrieval diagnostic on an immutable saved index.

Uses BM25 only and never creates a model/provider client. Not native accuracy.
"""
from __future__ import annotations
import argparse
import hashlib
import inspect
import json
from pathlib import Path
import sys


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root', type=Path, required=True)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--index', type=Path, required=True)
    parser.add_argument('--case-id', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args=parser.parse_args()
    root=args.source_root.resolve()
    sys.path.insert(0,str(root/'src'))
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.retrieval.institution_scope import resolve_institution_request
    from campusai.rag.service import retrieval_query
    from campusai.rag.regulation_facts import regulation_request, deterministic_regulation_fact
    from campusai.rag.source_windows import registration_evidence
    records=[json.loads(line) for line in args.trace.read_text(encoding='utf-8').splitlines()]
    record=next(r for r in records if r['case_id']==args.case_id)
    request=record['request']
    paths=[args.index/ident/'bm25.json' for ident in request['doc_ids']]
    hashes={str(p):sha(p) for p in paths}
    docs=[{'doc_id':p.parent.name,'items':json.loads(p.read_text(encoding='utf-8'))['items']} for p in paths]
    scope=resolve_institution_request(request['question'],docs,request.get('history',[]))
    if scope.needs_clarification or not scope.doc_ids:
        raise ValueError('identity_unresolved_without_provider')
    topic_projection = 'documents' in inspect.signature(retrieval_query).parameters
    query=retrieval_query(scope.question,documents=docs) if topic_projection else retrieval_query(scope.question)
    retriever=HybridRetriever(args.index,query_cache_size=0)
    results=retriever.search(query,sorted(scope.doc_ids),mode='bm25')
    fields=registration_evidence(scope.question,[d for d in docs if d['doc_id'] in scope.doc_ids])
    answer=deterministic_regulation_fact(scope.question,results,request.get('language','vi'))
    loaded={}
    for name,module in tuple(sys.modules.items()):
        if (name=='campusai' or name.startswith('campusai.')) and getattr(module,'__file__',None):
            path=Path(module.__file__).resolve()
            if not path.is_relative_to(root/'src'):
                raise ValueError('foreign_module')
            loaded[str(path.relative_to(root))]=sha(path)
    assert hashes=={str(p):sha(p) for p in paths}
    output={'kind':'OFFLINE_COMPONENT_DIAGNOSTIC_NOT_NATIVE_ACCURACY','live_provider_calls':0,
        'trace_sha256':sha(args.trace),'index_sha256':hashes,'runtime_sha256':loaded,
        'case_id':args.case_id,'raw_question':request['question'],'effective_question':scope.question,
        'retrieval_query':query,'source_topic_projection_supported':topic_projection,'selected_doc_ids':sorted(scope.doc_ids),'regulation_request':regulation_request(scope.question),
        'bm25_results':[r.to_dict() for r in results],'source_field_results':[r.to_dict() for r in fields],
        'deterministic_answer':answer.to_dict() if answer else None}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    with args.output.open('x',encoding='utf-8') as handle:
        json.dump(output,handle,ensure_ascii=False,indent=2)
        handle.write('\n')
    print(json.dumps({'case_id':args.case_id,'top_pages':[r.page for r in results],
        'field_pages':[r.page for r in fields],'deterministic_answer':answer is not None,'provider_calls':0}))


if __name__=='__main__':
    main()
