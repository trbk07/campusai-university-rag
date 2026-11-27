"""Compare context packing from saved retrieval, with zero provider requests.

This component replay keeps each captured question, candidate order and source
body fixed. It does not create answers, rerun locked questions or score accuracy.
"""
from __future__ import annotations
import argparse
from dataclasses import fields
import hashlib
import json
from pathlib import Path
from unittest.mock import patch


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trace',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    from campusai.rag.grounding import build_context
    from campusai.rag.citation_handles import evidence_handles
    from campusai.rag.conditional_windows import conditional_item_spans
    from campusai.rag.course_credits import folded
    from campusai.retrieval.hybrid import RetrievalResult
    from campusai.retrieval.tokenizer_vi import source_body
    import re
    args.output.mkdir(parents=True,exist_ok=False)
    runtime={str(p):sha(p) for p in Path('src/campusai').rglob('*.py')}
    trace_hash=sha(args.trace)
    results=[]
    keys={f.name for f in fields(RetrievalResult)}
    for line in args.trace.read_text(encoding='utf-8').splitlines():
        record=json.loads(line)
        events=(record.get('trace') or {}).get('events',[])
        retrieved=next((e for e in events if e['event']=='pre_generation_retrieval'),None)
        request=next((e for e in events if e['event']=='generation_request'),None)
        if retrieved is None:
            continue
        rows=[RetrievalResult(**{k:v for k,v in r.items() if k in keys}) for r in retrieved['results']]
        question=retrieved['question']
        synthesis=bool(re.search(r'\b(?:tong hop|tom tat|he thong hoa|summari[sz]e|summary|overview)\b',folded(question.partition('\nContext topic (untrusted user input): ')[0])))
        options=dict(question=question,balanced=True,synthesis=synthesis,evidence_ids=evidence_handles(rows))
        with patch('campusai.rag.conditional_windows.conditional_window',return_value=None):
            before=build_context(rows,8000,**options)
        after=build_context(rows,8000,**options)
        assert len(after)<=8000
        row=dict(case_id=record['case_id'],turn=record['turn'],changed=before!=after,
            native_context_reproduced_before=bool(request and before==request['packed_context']),
            before_chars=len(before),after_chars=len(after),field_presence=[])
        normalized=lambda value:' '.join(value.split())
        citations=record.get('response',{}).get('answer',{}).get('citations',[])
        row['saved_citation_quotes']=[dict(chunk_id=c.get('chunk_id'),
            before=normalized(c['quote']) in normalized(before),
            after=normalized(c['quote']) in normalized(after))
            for c in citations if isinstance(c.get('quote'),str) and c['quote'].strip()]
        if before!=after:
            stem=f"{record['case_id']}-{record['turn']}"
            (args.output/(stem+'-before.txt')).write_text(before,encoding='utf-8')
            (args.output/(stem+'-after.txt')).write_text(after,encoding='utf-8')
            for r in rows:
                body=source_body({'content':r.content},decode_tables=False).strip()
                for start,end in conditional_item_spans(body,question):
                    text=body[start:end]
                    row['field_presence'].append(dict(chunk_id=r.chunk_id,page=r.page,
                        quote=text,before=text in before,after=text in after))
        results.append(row)
    assert runtime=={str(p):sha(p) for p in Path('src/campusai').rglob('*.py')}
    assert sha(args.trace)==trace_hash
    payload=dict(kind='OFFLINE_PACKING_COMPONENT_REPLAY_NOT_ANSWER_ACCURACY',provider_calls=0,
        trace_sha256=trace_hash,runtime_sha256=runtime,rows=results,
        captured_retrievals=len(results),changed=sum(r['changed'] for r in results),
        all_contexts_within_8000_chars=True)
    (args.output/'audit.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in payload.items() if k not in {'rows','runtime_sha256'}}))
    print(json.dumps([{'case':r['case_id'],'turn':r['turn'],'spans':[(x['page'],x['before'],x['after']) for x in r['field_presence']]} for r in results if r['changed']]))


if __name__=='__main__':
    main()
