"""Replay frozen provider payloads through current grounding, never a live LLM.

Counterfactual component diagnostics are not new model predictions or scores.
"""
import argparse
from contextlib import nullcontext
import copy
from dataclasses import fields
import hashlib
import json
from pathlib import Path
import sys


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace',type=Path,required=True)
    parser.add_argument('--case-id',action='append',required=True)
    parser.add_argument('--source-root',type=Path)
    parser.add_argument('--first-draft-only',action='store_true')
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.source_root:sys.path.insert(0,str(args.source_root.resolve()/'src'))
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.source_options import source_options
    from campusai.rag.observation import observe
    from campusai.rag.cache import GROUNDING_POLICY_VERSION
    from campusai.retrieval.hybrid import RetrievalResult
    out=args.output.resolve()
    if not out.is_relative_to(Path.cwd().resolve()):raise ValueError('output_outside_workspace')
    out.mkdir(parents=True,exist_ok=False)
    records=[json.loads(line) for line in args.trace.read_text('utf-8').splitlines()]
    diagnostics=[]
    for record in records:
        if record['case_id'] not in args.case_id:continue
        saved=record['trace']['events']
        retrieval=next(e for e in saved if e['event']=='pre_generation_retrieval')
        drafts=[e['payload'] for e in saved if e['event']=='provider_draft']
        requests=[e['prompt'] for e in saved if e['event']=='generation_request']
        valid_keys={f.name for f in fields(RetrievalResult)}
        rows=[RetrievalResult(**{k:v for k,v in row.items() if k in valid_keys}) for row in retrieval['results']]
        assert {r.doc_id for r in rows}<=set(record['request']['doc_ids'])

        class SavedPayload:
            calls=0
            prompt_matches=[]

            def generate_json(self,prompt,**kwargs):
                index=self.calls
                if index>=len(drafts):raise RuntimeError('No additional payload; live repair forbidden')
                self.prompt_matches.append(prompt==requests[index]);self.calls+=1
                return copy.deepcopy(drafts[index])

        provider=SavedPayload();events=[];attempts=[]
        generator=GroundedAnswerGenerator(provider,max_context_chars=8000,balanced_context=True,
            source_citations=True,compact_citation_ids=True,repair_invalid_answers=not args.first_draft_only,
            diagnostic_hook=attempts.append)
        unassigned=bool((record['trace'].get('context_resolution') or {}).get('source_choice_required'))
        with source_options() if unassigned else nullcontext():
            with observe(events.append):
                answer=generator.answer(retrieval['question'],rows,record['request'].get('language','vi'))
        diagnostics.append(dict(case_id=record['case_id'],turn=record['turn'],
            source_options_requested=unassigned,saved_payloads_consumed=provider.calls,
            prompt_matches_native=provider.prompt_matches,answer=answer.to_dict(),events=events,attempts=attempts))
    assert {r['case_id'] for r in diagnostics}==set(args.case_id)
    packet=dict(kind='SAVED_PAYLOAD_COMPONENT_REPLAY_NOT_NATIVE_ANSWER_ACCURACY',
        live_provider_calls=0,first_draft_only=args.first_draft_only,policy=GROUNDING_POLICY_VERSION,
        trace_sha256=hashlib.sha256(args.trace.read_bytes()).hexdigest(),diagnostics=diagnostics)
    (out/'replay.json').write_text(json.dumps(packet,ensure_ascii=False,indent=2)+'\n','utf-8')
    print(json.dumps(dict(policy=GROUNDING_POLICY_VERSION,live_provider_calls=0,
        cases=[dict(case_id=d['case_id'],turn=d['turn'],saved_payloads=d['saved_payloads_consumed'],
                    prompt_matches=d['prompt_matches_native'],abstained=d['answer']['abstained']) for d in diagnostics])))


if __name__=='__main__':main()
