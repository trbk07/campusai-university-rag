import json
from pathlib import Path

import pytest

from scripts.evaluation.summarize_uet_native import digest, load_segments, summarize


def fixture(root):
    bank = root / 'benchmarks/uet'
    bank.mkdir(parents=True)
    (bank / 'development.gold.jsonl').write_text('\n'.join(json.dumps(dict(
        id=i, group='methods', answerable=True, evidence=[dict(chunk_id='correct', span='fact')]))
        for i in ('a', 'b')), encoding='utf8')
    folder = root / 'segment'
    (folder / 'videos').mkdir(parents=True)
    (folder / 'videos/recording.json').write_text(json.dumps(dict(frames=[], error=None)), encoding='utf8')
    receipt = dict(kind='frozen_native_development_cohort', cohort='baseline20',
        case_turns=[dict(id='a'), dict(id='b')], bank_commitment_sha256='bank',
        runtime_environment={'CAMPUSAI_MULTI_PROVIDER': 'false'}, runtime_sha256={'runtime.py': 'same'},
        responses=[dict(case_id='a', http_status=503, response={'error':'provider_unavailable'},
            elapsed_seconds=2, pipeline=dict(provider_attempts=[dict(error_type='LLMProviderError')],
                timings={}, routing_and_retrieval=dict(result=dict(evidence=[
                    dict(chunk_id='wrong', content='fact')])), generation=dict(packed_input=dict(
                        evidence=[dict(id=1, content='fact')]))))])
    path = folder / 'results.json'
    path.write_text(json.dumps(receipt), encoding='utf8')
    return path, receipt


def test_missing_turns_and_provider_failures_stay_visible_and_wrong_rows_do_not_pass(tmp_path):
    path, _ = fixture(tmp_path)
    result = summarize(tmp_path, path)
    assert result['expected_turns'] == 2 and result['collected_turns'] == 1
    assert result['final_accuracy'] is None and result['provider_failures'] == 1
    assert result['http_status_counts'] == {'503': 1, 'NOT_RUN': 1}
    assert result['rows'][0]['strict_recall_at_5'] is False
    assert result['rows'][0]['packed_evidence_complete'] is False


def test_lineage_tampering_and_mixed_candidates_are_rejected(tmp_path):
    parent, receipt = fixture(tmp_path)
    journal = tmp_path / 'journal.sqlite3'
    journal.write_bytes(b'journal')
    child = tmp_path / 'child.json'
    receipt['continuation'] = dict(results_path=str(parent.relative_to(tmp_path)),
        results_sha256=digest(parent), journal_path='journal.sqlite3', journal_sha256=digest(journal))
    receipt['runtime_sha256'] = {'runtime.py': 'different-candidate'}
    child.write_text(json.dumps(receipt), encoding='utf8')
    with pytest.raises(ValueError, match='cannot_be_pooled'):
        summarize(tmp_path, child)
    journal.write_bytes(b'changed')
    with pytest.raises(ValueError, match='journal_changed'):
        load_segments(tmp_path, child)
