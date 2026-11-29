"""Score retained development ranks against explicit reviewed source-witness judgments."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path

from scripts.evaluation.metrics import complete_recall, rank_scores


def score_mode(rank_rows, reviews, mode):
    answers, latencies, details = [], [], []
    for row in rank_rows:
        review=reviews[row['id']]
        values=row['modes'][mode]
        ranked=values['ranked_ids']
        if len(ranked) != len(set(ranked)):
            raise ValueError('duplicate_ablation_rank')
        latencies.append(values['elapsed_seconds'])
        judgments=review['judgments']
        if any(k not in judgments for k in ranked):
            raise ValueError('unjudged_retrieved_chunk')
        required=set(review['required_units'])
        if review['answerable'] and not required:
            raise ValueError('answerable_evidence_units_required')
        if any(not set(j['units']) <= required or (j['units'] and j['grade'] != 2) for j in judgments.values()):
            raise ValueError('invalid_source_witness_units')
        if not review['answerable']:
            details.append(dict(id=row['id'],answerable=False,retrieved_records=len(ranked)))
            continue
        support=[dict(units=judgments[k]['units']) for k in ranked]
        recall={str(k):complete_recall(required,support,k) for k in (1,5,10)}
        qrels={k:j['grade'] for k,j in judgments.items()}
        mrr=rank_scores(ranked,qrels,10)['reciprocal_rank_at_k']
        ndcg=rank_scores(ranked,qrels,5)['ndcg_at_k']
        packed=values.get('packed_ids')
        packing=(complete_recall(required,[dict(units=judgments[k]['units']) for k in packed],len(packed))
                 if packed is not None else None)
        detail=dict(id=row['id'],answerable=True,group=review['group'],strict_recall=recall,
                    reciprocal_rank_at_10=mrr,ndcg_at_5=ndcg,packed_complete=packing)
        details.append(detail);answers.append(detail)
    if any(not math.isfinite(t) or t < 0 for t in latencies):
        raise ValueError('invalid_observed_latency')
    latencies.sort()
    n=len(answers)
    return dict(answerable_turns=n,
                strict_recall_at_k={str(k):dict(passed=sum(r['strict_recall'][str(k)] for r in answers),total=n) for k in (1,5,10)},
                mrr_at_10=sum(r['reciprocal_rank_at_10'] for r in answers)/n if n else None,
                ndcg_at_5=sum(r['ndcg_at_5'] for r in answers)/n if n else None,
                packed_complete=(dict(passed=sum(r['packed_complete'] for r in answers),total=n)
                                 if mode=='serving_hybrid8' else None),
                timing=dict(observed=len(latencies),p50_seconds=latencies[math.ceil(len(latencies)*.5)-1],
                            p95_seconds=latencies[math.ceil(len(latencies)*.95)-1],maximum_seconds=max(latencies)),
                groups={group:dict(recall_at_5_passed=sum(r['strict_recall']['5'] for r in answers if r['group']==group),
                                   total=sum(r['group']==group for r in answers)) for group in sorted({r['group'] for r in answers})},
                results=details)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path('benchmarks/uet/results/ablation'))
    parser.add_argument('--index',type=Path,required=True)
    args=parser.parse_args()
    paths={n:args.root/n for n in ('raw-rankings.json','qrels.json')}
    raw=json.loads(paths['raw-rankings.json'].read_text(encoding='utf-8'))
    qrels=json.loads(paths['qrels.json'].read_text(encoding='utf-8'))
    if qrels['raw_rankings_sha256'] != sha256(paths['raw-rankings.json'].read_bytes()).hexdigest():
        raise ValueError('reviewed_raw_rankings_changed')
    items={i['chunk_id']:i for i in json.loads((args.index/'dense.json').read_text(encoding='utf-8'))['items']}
    reviews={r['id']:r for r in qrels['results']}
    if len(reviews)!=len(raw['results']) or set(reviews)!={r['id'] for r in raw['results']}:
        raise ValueError('missing_ablation_judgments')
    for review in reviews.values():
        for key,judgment in review['judgments'].items():
            if judgment['content_sha256'] != sha256(items[key]['content'].encode()).hexdigest():
                raise ValueError('reviewed_source_content_changed')
    receipt=dict(kind='uet_development_retrieval_ablation_scores',provider_requests=0,holdout_queries_executed=0,
                 corpus_hash=raw['corpus_hash'],turns=raw['turns'],
                 inputs_sha256={name:sha256(path.read_bytes()).hexdigest() for name,path in paths.items()},
                 modes={mode:score_mode(raw['results'],reviews,mode) for mode in raw['results'][0]['modes']},
                 interpretation='Development retrieval only; no semantic answer accuracy or final test gate. R@10 for serving_hybrid8 uses at most eight retrieved records. MRR counts reviewed partial/full relevance; strict recall requires every complete witness unit. Absence turns are excluded from evidence-recall/ranking denominators, not counted as correct answers.',
                 reranker=raw['protocol']['reranker'])
    with (args.root/'scores.json').open('x',encoding='utf-8') as stream:
        stream.write(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:{n:v[n] for n in ('strict_recall_at_k','mrr_at_10','ndcg_at_5','packed_complete','timing')} for k,v in receipt['modes'].items()}))


if __name__=='__main__':
    main()
