import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path

from scripts.evaluation.metrics import complete_recall,summarize


def read_jsonl(path):
    path=Path(path)
    data=gzip.decompress(path.read_bytes()).decode('utf-8') if path.suffix=='.gz' else path.read_text('utf-8')
    return [json.loads(line) for line in data.splitlines() if line.strip()]


def indexed(rows):
    result={row['id']:row for row in rows}
    if len(result)!=len(rows):raise ValueError('duplicate_scoring_identity')
    return result


def score(records,questions,gold,reviews,trace_name='trace.jsonl.gz'):
    actual,expected,judged=indexed(records),indexed(gold),indexed(reviews)
    if set(actual)!=set(expected) or set(actual)!=set(judged) or set(actual)!=set(indexed(questions)):
        raise ValueError('scoring_bank_identity_mismatch')
    output=[];ordered=[]
    for question in questions:
        ident=question['id'];record=actual[ident];review=judged[ident];reference=expected[ident]
        if (record['request']['question']!=question['question'] or record['turn']!=question['turn']
                or record['conversation_id']!=question['conversation_id']):
            raise ValueError('question_or_session_changed')
        if review['answerable']!=reference['answerable'] or review['group']!=reference['group']:
            raise ValueError('review_scope_changed')
        events=[event for event in record['events'] if event['event']=='pre_generation_retrieval']
        if len(events)>1:raise ValueError('ambiguous_pre_generation_order')
        results=events[0]['results'][:5] if events else []
        if review['retrieval_verified']:
            if [r['chunk_id'] for r in review['ranked_support']]!=[r['chunk_id'] for r in results]:
                raise ValueError('reviewed_rank_order_mismatch')
            for witness,result in zip(review['ranked_support'],results):
                if witness['units'] and witness.get('content_sha256')!=hashlib.sha256(result['content'].encode()).hexdigest():
                    raise ValueError('reviewed_witness_content_changed')
            stages=record.get('trace',{}).get('stage_calls',{})
            if not events and ('stage_calls' not in record.get('trace',{})
                    or any('retriev' in name and count for name,count in stages.items())):
                raise ValueError('missing_pre_generation_rank_evidence')
        final=record['response'].get('answer') or {};citations=final.get('citations',[])
        if len(citations)!=len(review['citations']):raise ValueError('citation_review_count_mismatch')
        ordered.append({**review,'latency_seconds':record['elapsed_seconds']})
        retrieved=('N/A' if not review['answerable'] else 'NOT VERIFIED' if not review['retrieval_verified'] else
            'Y' if complete_recall(review['required_units'],review['ranked_support'],5) else 'N')
        refs=[dict(rank=i,chunk_id=c['chunk_id'],doc_id=c['doc_id'],page=c['page'],
            page_range=c.get('metadata',{}).get('page_range'),score=c.get('score'),
            content_sha256=hashlib.sha256(c['content'].encode()).hexdigest()) for i,c in enumerate(results,1)]
        reason=(final.get('abstention_reason') or record['response'].get('document_info',{}).get('kind')
            or ('published_incomplete_or_wrong' if review['answer_correct'] is False else ''))
        output.append(dict(ID=ident,Group=review['group'],ConversationID=record['conversation_id'],Turn=record['turn'],
            Question=question['question'],ExpectedAnswer=reference['reference_answer'],
            Top5RetrievedChunkRefs=json.dumps(refs,ensure_ascii=False),CorrectChunkRetrieved=retrieved,
            ActualFinalAnswer=final.get('answer'),FinalAnswerCorrect={True:'Y',False:'N',None:'NOT VERIFIED'}[review['answer_correct']],
            ActualCitations=json.dumps(citations,ensure_ascii=False),LatencySeconds=record['elapsed_seconds'],
            FailureReason=(review.get('note','')+' Observed final: '+reason if not review['answer_correct'] else ''),
            TraceFile=trace_name))
    return summarize(ordered),output


def main():
    parser=argparse.ArgumentParser()
    for name in ('trace','questions','gold','reviews','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args()
    metrics,rows=score(read_jsonl(args.trace),read_jsonl(args.questions),read_jsonl(args.gold),
        json.loads(args.reviews.read_text('utf-8')),args.trace.name)
    args.output.mkdir(parents=True,exist_ok=False)
    (args.output/'metrics.json').write_text(json.dumps(metrics,indent=2)+'\n','utf-8',newline='\n')
    with (args.output/'results.csv').open('w',encoding='utf-8',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]),lineterminator='\n');writer.writeheader();writer.writerows(rows)
    receipt=dict(kind='OFFLINE_SAVED_BANK_SCORING',provider_calls=0,automatic_semantic_judging=False,
        input_sha256={name:hashlib.sha256(getattr(args,name).read_bytes()).hexdigest() for name in ('trace','questions','gold','reviews')},
        output_sha256={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in args.output.iterdir()})
    (args.output/'scoring.json').write_text(json.dumps(receipt,indent=2)+'\n','utf-8',newline='\n')
    print(json.dumps(dict(turns=len(rows),answer_accuracy=metrics['answer_accuracy'],provider_calls=0)))


if __name__=='__main__':main()
