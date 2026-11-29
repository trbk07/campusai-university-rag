"""Verify and commit source-bound UET bank files before any predictions."""
import argparse
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path

from campusai.retrieval.dense_index import DenseIndex
from scripts.evaluation.assemble_bank import assemble_uet, read_rows
from scripts.evaluation.collect_browser_bank import validate_questions


GROUPS = {
    'development': dict(programmes=13, methods=17, scores=13, tuition_scholarships=10,
                        procedures=10, followup=7, absence=10),
    'holdout': dict(programmes=7, methods=8, scores=7, tuition_scholarships=5,
                    procedures=5, followup=3, absence=5),
}


def file_hash(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def verify_bank(root, index_path):
    seed = json.loads((root / 'bank_seed.json').read_text(encoding='utf-8'))
    index = DenseIndex.load(index_path / 'dense.json')
    if seed['corpus_hash'] != index.manifest['corpus_hash']:
        raise ValueError('uet_bank_corpus_mismatch')
    questions, gold = assemble_uet(seed, index.items)
    summaries = {}
    for split, groups in GROUPS.items():
        expected_q = [q for q, g in zip(questions, gold) if g['split'] == split]
        expected_g = [g for g in gold if g['split'] == split]
        if (read_rows(root / (split + '.questions.jsonl')) != expected_q
                or read_rows(root / (split + '.gold.jsonl')) != expected_g):
            raise ValueError('assembled_uet_bank_changed')
        if Counter(g['group'] for g in expected_g) != groups:
            raise ValueError('uet_bank_group_count_mismatch')
        validate_questions(expected_q, expected_q[0]['selected_sources'])
        summaries[split] = dict(turns=len(expected_q), conversations=len({q['conversation_id'] for q in expected_q}),
                                answerable=sum(g['answerable'] for g in expected_g), groups=groups,
                                critical=sum(g['critical'] for g in expected_g),
                                version_sensitive=sum(g['version_sensitive'] for g in expected_g))
    if summaries['holdout']['critical'] < 10 or summaries['holdout']['version_sensitive'] < 5:
        raise ValueError('uet_bank_critical_or_version_coverage_missing')
    files = ['bank_seed.json', 'development.questions.jsonl', 'development.gold.jsonl',
             'holdout.questions.jsonl', 'holdout.gold.jsonl', 'native_cohorts.json', 'bank_lock_preflight.json']
    return dict(kind='uet_80_40_bank_commitment', corpus_hash=index.manifest['corpus_hash'],
                files_sha256={name: file_hash(root / name) for name in files}, splits=summaries,
                index_files_sha256={name: file_hash(index_path / name) for name in ('dense.json', 'bm25.json', 'sources.json')},
                source_sha256=sorted({i['metadata']['source_sha256'] for i in index.items}),
                reviewer=seed['reviewer'], provider_requests=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=Path('benchmarks/uet'))
    parser.add_argument('--index', type=Path, required=True)
    args = parser.parse_args()
    receipt = verify_bank(args.root, args.index)
    path = args.root / 'bank_commitment.json'
    if path.exists():
        frozen = json.loads(path.read_text(encoding='utf-8'))
        if any(frozen[k] != value for k, value in receipt.items()):
            raise ValueError('frozen_uet_bank_changed')
        print('Frozen UET bank verified; zero provider requests.')
        return
    receipt.update(frozen_at_utc=datetime.now(timezone.utc).isoformat(), frozen=True,
                   isolation='Same agent source review/authoring/scoring; held-out question set, not blind.',
                   source_review='Previously audited source rows/pages plus physical page 1 reviewed before freeze.',
                   candidate_frozen=False)
    with path.open('x', encoding='utf-8') as stream:
        stream.write(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'frozen': True, 'turns': 120, 'provider_requests': 0, 'candidate_frozen': False}))


if __name__ == '__main__':
    main()
