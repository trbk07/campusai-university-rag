"""Summarize one unchanged development cohort, including stopped segments.

No inference or automatic semantic scoring. Gold is loaded only after saved
predictions; never import this module into serving or use it for held-out tuning.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from scripts.evaluation.assemble_bank import read_rows


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def load_segments(root, leaf):
    segments, seen = [], set()
    path = leaf.resolve()
    while True:
        if not path.is_relative_to(root) or path in seen:
            raise ValueError('invalid_native_lineage')
        seen.add(path)
        result = json.loads(path.read_text(encoding='utf8'))
        segments.append((path, result))
        parent = result.get('continuation')
        if not parent:
            break
        path = root / parent['results_path']
        if digest(path) != parent['results_sha256']:
            raise ValueError('native_parent_results_changed')
        if digest(root / parent['journal_path']) != parent['journal_sha256']:
            raise ValueError('native_parent_journal_changed')
    segments.reverse()
    return segments


def summarize(root, leaf):
    segments = load_segments(root, leaf)
    first = segments[0][1]
    if first.get('kind') != 'frozen_native_development_cohort':
        raise ValueError('development_cohort_required')
    production = lambda r: {Path(k).as_posix(): v for k, v in r['runtime_sha256'].items()
                          if Path(k).as_posix() != 'scripts/evaluation/check_uet_native_ui.py'}
    gold = {r['id']: r for r in read_rows(root / 'benchmarks/uet/development.gold.jsonl')}
    expected, observed, recordings = first['case_turns'], {}, []
    for path, result in segments:
        if (production(result) != production(first) or result['case_turns'] != expected
                or result['runtime_environment'] != first['runtime_environment']
                or result['bank_commitment_sha256'] != first['bank_commitment_sha256']):
            raise ValueError('native_candidates_or_cohorts_cannot_be_pooled')
        for response in result['responses']:
            identity = response['case_id']
            if identity in observed:
                raise ValueError('native_question_repeated')
            observed[identity] = response
        recording = path.parent / 'videos/recording.json'
        metadata = json.loads(recording.read_text(encoding='utf8'))
        recordings.append({**{k: v for k, v in metadata.items() if k != 'frames'},
                           'local_path': str(recording.with_name('web-session.mp4').relative_to(root)),
                           'manifest_sha256': digest(recording)})
    rows = []
    for case in expected:
        identity = case['id']
        reference = gold[identity]
        response = observed.get(identity)
        row = dict(id=identity, group=reference['group'], answerable=reference['answerable'],
                   collection_status='NOT_RUN', semantic_verdict='NOT_SCORED')
        if response:
            pipeline = response['pipeline']
            retrieved = pipeline.get('routing_and_retrieval', {}).get('result', {}).get('evidence', [])
            packed = pipeline.get('generation', {}).get('packed_input', {}).get('evidence', [])
            packed_records = [r for r in retrieved if any(r['content'] == p['content'] for p in packed)]
            def contains(evidence, spans):
                return all(any(r['chunk_id'] == e['chunk_id'] and e['span'] in r['content']
                               for r in evidence) for e in spans)
            row.update(collection_status='COLLECTED', http_status=response['http_status'],
                       response=response['response'], elapsed_seconds=response['elapsed_seconds'],
                       provider_attempts=len(pipeline['provider_attempts']),
                       provider_failures=sum('error_type' in p for p in pipeline['provider_attempts']),
                       generation_error=pipeline.get('generation', {}).get('error_type'),
                       validation_error=pipeline.get('validation', {}).get('error_type'),
                       raw_draft=pipeline.get('generation', {}).get('result'),
                       strict_recall_at_5=contains(retrieved[:5], reference['evidence']) if reference['answerable'] else None,
                       packed_evidence_complete=contains(packed_records, reference['evidence']) if reference['answerable'] else None,
                       timings=pipeline['timings'])
        rows.append(row)
    return dict(kind='partial_native_development_cohort_summary', cohort=first['cohort'],
                expected_turns=len(expected), collected_turns=len(observed),
                unattempted_turns=len(expected)-len(observed), final_accuracy=None,
                reason='Same-agent development diagnostic; semantic scoring separate; incomplete collection stays in denominator.',
                provider_attempts=sum(r.get('provider_attempts', 0) for r in rows),
                provider_failures=sum(r.get('provider_failures', 0) for r in rows),
                http_status_counts=dict(Counter(str(r.get('http_status', 'NOT_RUN')) for r in rows)),
                production_files_sha256=production(first),
                bank_commitment_sha256=first['bank_commitment_sha256'],
                segments=[dict(path=str(p.relative_to(root)), sha256=digest(p)) for p, _ in segments],
                recordings=recordings, rows=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--leaf', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = summarize(Path.cwd().resolve(), args.leaf)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf8') as stream:
        stream.write(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({k:result[k] for k in ('expected_turns','collected_turns','unattempted_turns','provider_attempts','provider_failures')}))


if __name__ == '__main__':
    main()
