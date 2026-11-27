"""Frozen-draft page-locator comparison; no live provider or new retrieval."""
import argparse,copy,hashlib,json
from dataclasses import fields
from pathlib import Path
from contextlib import nullcontext


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace',type=Path,required=True)
    parser.add_argument('--store',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--all-saved-drafts',action='store_true')
    args=parser.parse_args()
    from campusai.rag.document_scope import RegisteredDocumentScopeReader
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.source_options import source_options
    from campusai.retrieval.hybrid import RetrievalResult
    reader=RegisteredDocumentScopeReader(args.store)
    before_files={str(p):sha(p) for p in args.store.rglob('*') if p.is_file()}
    runtime={str(p):sha(p) for p in Path('src/campusai').rglob('*.py')}
    trace_hash=sha(args.trace);rows=[]
    for record in map(json.loads,args.trace.read_text(encoding='utf-8').splitlines()):
        events=(record.get('trace') or {}).get('events',[])
        retrieval=next((e for e in events if e['event']=='pre_generation_retrieval'),None)
        drafts=[e['payload'] for e in events if e['event']=='provider_draft']
        draft=drafts[0] if drafts else None
        if retrieval is None or draft is None:continue
        results=[RetrievalResult(**{k:v for k,v in r.items() if k in {f.name for f in fields(RetrievalResult)}})
                 for r in retrieval['results']]
        bound=reader.bind_citation_pages(results);outcomes={};prompts=[]
        class Frozen:
            calls=0
            def generate_json(self,*a,**kw):
                index=self.calls;self.calls+=1
                assert self.calls<=len(drafts) if args.all_saved_drafts else self.calls==1
                return copy.deepcopy(drafts[index] if args.all_saved_drafts else draft)
        for name,sources in [('before',results),('after',bound)]:
            generator=GroundedAnswerGenerator(Frozen(),source_citations=True,compact_citation_ids=True,
                balanced_context=True,max_context_chars=8000,repair_invalid_answers=args.all_saved_drafts)
            prompts.append(generator.prompt(retrieval['question'],sources,record['request'].get('language','vi')))
            unassigned=(record['trace'].get('context_resolution') or {}).get('source_choice_required')
            with source_options() if unassigned else nullcontext():
                answer=generator.answer(retrieval['question'],sources,record['request'].get('language','vi'))
            outcomes[name]=answer.to_dict()
        assert prompts[0]==prompts[1],'page windows leaked into prompt'
        rows.append(dict(case_id=record['case_id'],turn=record['turn'],
            changed=outcomes['before']!=outcomes['after'],**outcomes))
    assert before_files=={str(p):sha(p) for p in args.store.rglob('*') if p.is_file()}
    assert runtime=={str(p):sha(p) for p in Path('src/campusai').rglob('*.py')}
    assert trace_hash==sha(args.trace)
    payload=dict(kind='OFFLINE_CITATION_PAGE_COMPONENT_REPLAY_NOT_ACCURACY',provider_calls=0,
        all_saved_drafts=args.all_saved_drafts,
        trace_sha256=trace_hash,source_files_sha256=before_files,runtime_sha256=runtime,
        prompts_unchanged=True,rows=rows,replayed=len(rows),changed=sum(r['changed'] for r in rows))
    with args.output.open('x',encoding='utf-8') as f:json.dump(payload,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(replayed=len(rows),changed=payload['changed'],provider_calls=0,
        changes=[dict(case=r['case_id'],turn=r['turn'],before_abstained=r['before']['abstained'],
                      after_abstained=r['after']['abstained'],
                      before_pages=[c['page'] for c in r['before']['citations']],
                      after_pages=[c['page'] for c in r['after']['citations']]) for r in rows if r['changed']])))


if __name__=='__main__':main()
