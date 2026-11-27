"""Offline semantic-review accounting for captured real RAG traces.

Receipts must bind a frozen trace. A filename/page match is never a retrieval
hit: the reviewer supplies source-owned chunk alternatives for each required
fact, after reading their contents. No model, app or network is invoked here.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path


def retrieval_hits(results, groups, k):
    """All required fact groups, including every required source, must hit."""
    present = {(r['doc_id'], r['chunk_id']) for r in results[:k]}
    return bool(groups) and all(any((g['doc_id'], ident) in present for ident in g['alternatives']) for g in groups)


def score(bank, records, receipts):
    indexed = {(r['case_id'], r['turn']): r for r in records}
    reviews = {(r['case_id'], r['turn']): r for r in receipts}
    rows = []
    for case in bank:
        import re
        questions = [re.sub(r'^\[L\d+\]\s*', '', q.strip()) for q in case['input'].split(' || ')]
        expected = [re.sub(r'^\[L\d+\]\s*', '', q.strip()) for q in case['expected'].split(' || ')]
        for turn, (question, gold) in enumerate(zip(questions, expected), 1):
            key = case['id'], turn
            record = indexed.get(key, {})
            review = reviews.get(key)
            if review is None: raise ValueError('every_turn_requires_offline_review')
            if record and record['request']['question'] != question: raise ValueError('question_binding_mismatch')
            events = (record.get('trace') or {}).get('events', [])
            retrieved = next((e for e in events if e['event'] == 'pre_generation_retrieval'), None)
            results = retrieved['results'] if retrieved else []
            if retrieved:
                if [r['effective_rank'] for r in results] != list(range(1, len(results)+1)):
                    raise ValueError('unverified_retrieval_order')
                first_generation = next((e for e in events if e['event'] == 'generation_request'), None)
                if first_generation and retrieved['monotonic_ns'] >= first_generation['monotonic_ns']:
                    raise ValueError('retrieval_captured_after_generation')
            groups = review['required_evidence_groups']
            available = {(r['doc_id'], r['chunk_id']) for r in results}
            for group in groups:
                if not isinstance(group['alternatives'], list) or not all((group['doc_id'], ident) in available for ident in group['alternatives']):
                    raise ValueError('review_evidence_not_in_captured_retrieval')
            response = record.get('response', {})
            answer = response.get('answer', {})
            correct = review['answer_correct']
            if correct not in {'Y', 'N', 'GOLD_REVIEW'}: raise ValueError('invalid_offline_verdict')
            if correct == 'Y' and (not answer.get('answer') or record.get('http_status') != 200):
                raise ValueError('missing_or_failed_answer_cannot_pass')
            hits = {k: retrieval_hits(results, groups, k) for k in (1, 3, 5)}
            rows.append(dict(case_id=case['id'], turn=turn, question=question, expected_answer=gold,
                final_answer=answer.get('answer'), answer_correct=correct, retrieval_positive=review['retrieval_positive'],
                gold_review=case.get('gold_status') == 'gold_review_required', recall_hits=hits,
                captured_top5=results[:5], required_evidence_groups=groups,
                citations=answer.get('citations', []), failure_stage=review['failure_stage'],
                review_notes=review['notes'], elapsed_seconds=record.get('elapsed_seconds'),
                http_status=record.get('http_status'), stage_timings=(record.get('trace') or {}).get('stages_ms', {})))
    valid = [r for r in rows if r['answer_correct'] != 'GOLD_REVIEW']
    positive = [r for r in rows if r['retrieval_positive']]
    positive_valid = [r for r in positive if r['answer_correct'] != 'GOLD_REVIEW']
    conditional = [r for r in positive_valid if r['recall_hits'][5]]
    ratio = lambda n, d: 100*n/d if d else None
    pass_cases = sum(all(r['answer_correct'] == 'Y' for r in valid if r['case_id'] == ident)
                     for ident in {r['case_id'] for r in valid})
    per_source_at_k = {k: defaultdict(lambda: [0, 0]) for k in (1, 3, 5)}
    for row in positive_valid:
        groups = row['required_evidence_groups']
        for doc in {g['doc_id'] for g in groups}:
            selected = [g for g in groups if g['doc_id'] == doc]
            for k in (1, 3, 5):
                per_source_at_k[k][doc][1] += 1
                per_source_at_k[k][doc][0] += retrieval_hits(row['captured_top5'], selected, k)
    metrics = dict(turns=len(rows), counts=dict(Counter(r['answer_correct'] for r in rows)),
        generation_accuracy=dict(correct=sum(r['answer_correct']=='Y' for r in valid), denominator=len(valid),
                                 percent=ratio(sum(r['answer_correct']=='Y' for r in valid),len(valid))),
        recall_nominal={str(k):dict(hits=sum(r['recall_hits'][k] for r in positive), denominator=len(positive),
            percent=ratio(sum(r['recall_hits'][k] for r in positive),len(positive))) for k in (1,3,5)},
        recall_excluding_gold_review={str(k):dict(hits=sum(r['recall_hits'][k] for r in positive_valid), denominator=len(positive_valid),
            percent=ratio(sum(r['recall_hits'][k] for r in positive_valid),len(positive_valid))) for k in (1,3,5)},
        conditional_generation_accuracy=dict(correct=sum(r['answer_correct']=='Y' for r in conditional), denominator=len(conditional),
            percent=ratio(sum(r['answer_correct']=='Y' for r in conditional),len(conditional))),
        strict_case_accuracy=dict(correct=pass_cases,denominator=len({r['case_id'] for r in valid}),
            percent=ratio(pass_cases,len({r['case_id'] for r in valid}))),
        per_source_recall_at_5=dict(per_source_at_k[5]),
        per_source_recall_at_k={str(k): dict(value) for k,value in per_source_at_k.items()},
        review_kind='SOURCE_REVIEWED_DEVELOPMENT_NOT_INDEPENDENT_HOLDOUT')
    return rows, metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bank', type=Path, required=True)
    parser.add_argument('--trace', type=Path, required=True)
    parser.add_argument('--reviews', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    packet = json.loads(args.reviews.read_text(encoding='utf-8'))
    if hashlib.sha256(args.trace.read_bytes()).hexdigest() != packet['trace_sha256']:
        raise ValueError('review_trace_binding_mismatch')
    bank = [json.loads(s) for s in args.bank.read_text(encoding='utf-8-sig').splitlines() if s.strip()]
    records = [json.loads(s) for s in args.trace.read_text(encoding='utf-8').splitlines() if s.strip()]
    rows, metrics = score(bank, records, packet['reviews'])
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output/'metrics.json').write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding='utf-8')
    with (args.output/'results.csv').open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(v, ensure_ascii=False) if isinstance(v,(dict,list)) else v for k,v in row.items()})
    print(json.dumps(metrics))


if __name__ == '__main__': main()
