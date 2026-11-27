"""Isolate annual arithmetic proof on saved first drafts; no live inference."""
import argparse
import copy
from contextlib import ExitStack
from dataclasses import fields
import hashlib
import json
from pathlib import Path
from unittest.mock import patch


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--experiment',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    from campusai.rag import registration_totals
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.source_options import source_options
    from campusai.retrieval.hybrid import RetrievalResult
    from campusai.request_timings import capture_request
    runtime={str(p):sha(p) for p in Path('src/campusai').rglob('*.py')}
    hashes={};records=[]
    for path in sorted(args.experiment.glob('native*/trace.jsonl')):
        hashes[str(path)]=sha(path)
        for row in map(json.loads,path.read_text(encoding='utf-8').splitlines()):
            events=(row.get('trace') or {}).get('events',[])
            retrieval=next((e for e in events if e['event']=='pre_generation_retrieval'),None)
            draft=next((e['payload'] for e in events if e['event']=='provider_draft'),None)
            if retrieval is None or draft is None:continue
            sources=[RetrievalResult(**{k:v for k,v in item.items() if k in
                {f.name for f in fields(RetrievalResult)}}) for item in retrieval['results']]
            class Frozen:
                calls=0
                def generate_json(self,*a,**kw):
                    self.calls+=1
                    assert self.calls==1,'live repair forbidden'
                    return copy.deepcopy(draft)
            outcomes={}
            for enabled,label in [(False,'before'),(True,'after')]:
                with ExitStack() as stack:
                    if not enabled:
                        stack.enter_context(patch.object(registration_totals,'claim_support',return_value=None))
                        stack.enter_context(patch.object(registration_totals,'application_view',return_value=None))
                    if (row['trace'].get('context_resolution') or {}).get('source_choice_required'):
                        stack.enter_context(source_options())
                    client=Frozen()
                    generator=GroundedAnswerGenerator(client,max_context_chars=8000,
                        source_citations=True,compact_citation_ids=True,balanced_context=True,
                        repair_invalid_answers=False)
                    with capture_request() as timing:
                        answer=generator.answer(retrieval['question'],sources,row['request'].get('language','vi'))
                    outcomes[label]={'answer':answer.to_dict(),'stages':list(timing['stage_calls'])}
            records.append(dict(case_id=row['case_id'],turn=row['turn'],arm=row.get('arm'),
                phase=row.get('phase'),trace=str(path),changed=outcomes['before']['answer']!=outcomes['after']['answer'],**outcomes))
    assert runtime=={str(p):sha(p) for p in Path('src/campusai').rglob('*.py')}
    assert all(sha(Path(p))==h for p,h in hashes.items())
    payload=dict(kind='OFFLINE_ARITHMETIC_COMPONENT_REPLAY_NOT_ACCURACY',provider_calls=0,
        comparison='same runtime with annual proof disabled/enabled; first draft only',
        runtime_sha256=runtime,trace_sha256=hashes,replayed=len(records),
        changed=sum(r['changed'] for r in records),rows=records)
    with args.output.open('x',encoding='utf-8') as handle:json.dump(payload,handle,ensure_ascii=False,indent=2)
    print(json.dumps(dict(replayed=len(records),changed=payload['changed'],provider_calls=0,
        changes=[dict(case_id=r['case_id'],arm=r['arm'],turn=r['turn'],before=r['before']['answer']['abstained'],
                      after=r['after']['answer']['abstained']) for r in records if r['changed']])))


if __name__=='__main__':main()
