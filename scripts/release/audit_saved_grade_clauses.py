"""Isolate literal letter-grade clause proof on retained first drafts."""
import argparse,copy,hashlib,json
from contextlib import ExitStack
from dataclasses import fields
from pathlib import Path
from unittest.mock import patch


def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    from campusai.rag import grade_clauses
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.source_options import source_options
    from campusai.retrieval.hybrid import RetrievalResult
    runtime={str(p):sha(p) for p in Path('src/campusai').rglob('*.py')}
    trace_hash=sha(args.trace);rows=[]
    for record in map(json.loads,args.trace.read_text(encoding='utf-8').splitlines()):
        events=(record.get('trace') or {}).get('events',[])
        retrieval=next((e for e in events if e['event']=='pre_generation_retrieval'),None)
        draft=next((e['payload'] for e in events if e['event']=='provider_draft'),None)
        if retrieval is None or draft is None:continue
        results=[RetrievalResult(**{k:v for k,v in r.items() if k in {f.name for f in fields(RetrievalResult)}})
                 for r in retrieval['results']]
        class Frozen:
            calls=0
            def generate_json(self,*a,**kw):
                self.calls+=1;assert self.calls==1
                return copy.deepcopy(draft)
        outcomes={}
        for label in ['before','after']:
            with ExitStack() as stack:
                if label=='before':stack.enter_context(patch.object(grade_clauses,'assignment_support',return_value=None))
                if (record['trace'].get('context_resolution') or {}).get('source_choice_required'):
                    stack.enter_context(source_options())
                generator=GroundedAnswerGenerator(Frozen(),source_citations=True,compact_citation_ids=True,
                    balanced_context=True,max_context_chars=8000,repair_invalid_answers=False)
                outcomes[label]=generator.answer(retrieval['question'],results,record['request'].get('language','vi')).to_dict()
        rows.append(dict(case_id=record['case_id'],turn=record['turn'],arm=record.get('arm'),
                         changed=outcomes['before']!=outcomes['after'],**outcomes))
    assert trace_hash==sha(args.trace)
    assert runtime=={str(p):sha(p) for p in Path('src/campusai').rglob('*.py')}
    payload=dict(kind='OFFLINE_GRADE_CLAUSE_COMPONENT_REPLAY_NOT_ACCURACY',provider_calls=0,
        trace_sha256=trace_hash,runtime_sha256=runtime,replayed=len(rows),changed=sum(r['changed'] for r in rows),rows=rows)
    with args.output.open('x',encoding='utf-8') as f:json.dump(payload,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(replayed=len(rows),changed=payload['changed'],provider_calls=0,
        changes=[dict(case=r['case_id'],turn=r['turn'],before_abstained=r['before']['abstained'],
                      after_abstained=r['after']['abstained']) for r in rows if r['changed']])))


if __name__=='__main__':main()
