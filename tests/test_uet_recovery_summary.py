"""Offline accounting tests; no provider, frozen questions or held-out access."""
import json
import sys

import pytest

from scripts.evaluation import score_uet_recovery as scorer


def test_latency_summary_filters_invalid_values_and_interpolates():
    result = scorer.latency_summary([0, 10, 20, None, True, -1, float('nan'), float('inf')])
    assert result['n'] == 3
    assert result['p50_seconds'] == 10
    assert result['p95_seconds'] == 19
    assert result['maximum_seconds'] == 20
    assert scorer.latency_summary([])['p95_seconds'] is None


def _fixture(tmp_path, monkeypatch, count=12):
    bank = tmp_path / 'benchmarks/uet/recovery'
    bank.mkdir(parents=True)
    questions, gold, responses = [], [], []
    for index in range(count):
        question = f'Synthetic accounting question {index}'
        questions.append(dict(id=str(index), question=question, cohort='G2',
                              source_development_id=f'synthetic-{index}', answerable=True, group='fixture'))
        gold.append(dict(id=str(index), evidence=[]))
        responses.append(dict(request=dict(question=question), http_status=200,
            elapsed_seconds=index + 1, response=dict(status='answered', answer=dict(answer='fixture')),
            pipeline=dict(provider_attempts=[{}, {}] if index == 0 else [{}],
                          generation_attempts=[{}, {}] if index == 0 else [{}],
                          routing_and_retrieval=dict(elapsed_seconds=.1))))
    for name, rows in [('development.questions.jsonl', questions), ('development.gold.jsonl', gold)]:
        (bank / name).write_text(''.join(json.dumps(row)+'\n' for row in rows), encoding='utf-8')
    outputs = tmp_path / '.local_artifacts'
    for name, status, records in [('uet-recovery-v33-g2-20261129-s1', 'COLLECTED_NOT_SCORED', responses),
                                  ('uet-recovery-v33-g2-20261129-s1-retry2', 'FAILED', []),
                                  ('uet-recovery-g2-20261129-s1', 'COLLECTED_NOT_SCORED', responses)]:
        path = outputs / name
        path.mkdir(parents=True)
        (path / 'results.json').write_text(json.dumps(dict(status=status, responses=records)), encoding='utf-8')
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, 'argv', ['summary', '--cohort', 'G2', '--output', 'summary.json'])


def test_v33_summary_separates_calls_repairs_and_historical_paths(tmp_path, monkeypatch):
    _fixture(tmp_path, monkeypatch)
    scorer.main()
    result = json.loads((tmp_path / 'summary.json').read_text())
    assert result['total_questions'] == 12
    assert result['total_provider_calls'] == 13
    assert result['repair_rate'] == dict(repaired_questions=1, total_questions=12)
    assert result['server_end_to_end_latency']['p50_seconds'] == 6.5
    assert result['retrieval_service_latency']['n'] == 12
    assert result['semantic_accuracy_scored'] is False


def test_partial_cohort_cannot_be_reported_as_full12(tmp_path, monkeypatch):
    _fixture(tmp_path, monkeypatch, count=11)
    with pytest.raises(ValueError, match='incomplete_or_repeated'):
        scorer.main()
    assert not (tmp_path / 'summary.json').exists()
