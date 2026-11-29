"""The diagnostic harness must preserve actual values/failures and isolate traces."""
import json
import sqlite3
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from campusai.llm import client
from campusai.rag.uet_answer import answer_uet
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from scripts.evaluation.check_uet_native_ui import load_cohort, remaining_cohort, stop_for_service_error
from scripts.release.native_journal import question_digest
from scripts.evaluation.uet_native_observation import observed_request, observe_pipeline


def test_observation_preserves_answer_and_records_actual_rank_pack_draft():
    item = {'chunk_id': 'row', 'page': 10, 'heading_path': ['Tuition'],
            'content': 'CN1: 44.000.000 đồng',
            'metadata': {'admission_year': 2026, 'topic': 'tuition', 'status': 'official',
                         'canonical_url': 'https://uet.vnu.edu.vn/source.pdf'}}
    bm25, dense = BM25Index([item]), DenseIndex()
    dense.build([item])
    llm = client.GeminiClient('test-credential-never-record', model='test')
    draft = {'claims': [{'text': item['content'], 'support': [
        {'id': 1, 'quote': item['content']}]}], 'qualifications': [], 'missing_information': False}
    try:
        with patch.object(llm, 'generate', return_value=SimpleNamespace(text=json.dumps(draft))):
            expected = answer_uet('Học phí CN1 2026', bm25, dense, llm)
            with observe_pipeline(), observed_request() as trace:
                actual = answer_uet('Học phí CN1 2026', bm25, dense, llm)
        assert actual == expected
        assert [r['stage'] for r in trace['retriever_calls']] == ['bm25', 'dense', 'fusion']
        assert trace['routing_and_retrieval']['result']['evidence'] == [item]
        assert trace['generation']['packed_input']['evidence'][0]['content'] == item['content']
        assert trace['generation']['result'] == draft
        assert trace['validation']['result'][0][0] == item['content']
        assert 'test-credential' not in json.dumps(trace)
        with observed_request() as second:
            assert second['provider_attempts'] == [] and 'generation' not in second
    finally:
        llm.close()


def test_transport_failure_is_not_retried_or_swallowed_or_logged_with_credentials():
    failure = client.LLMProviderError('sensitive-credential')
    calls = []

    def fail(*args, **kwargs):
        calls.append(1)
        raise failure

    with patch.object(client, '_request_json', fail), observe_pipeline(), observed_request() as trace:
        with pytest.raises(client.LLMProviderError) as caught:
            client._request_json(object())
    assert caught.value is failure and len(calls) == 1
    assert trace['provider_attempts'][0]['error_type'] == 'LLMProviderError'
    assert 'sensitive-credential' not in json.dumps(trace)


def test_only_committed_whole_development_cohort_is_loaded():
    case = load_cohort(Path(__file__).resolve().parents[1], 'baseline20')
    assert len(case['turns']) == 20
    assert sum(not q['reset'] for q in case['turns']) == 2
    assert all('required_facts' not in q for q in case['turns'])
    with pytest.raises(KeyError):
        load_cohort(Path(__file__).resolve().parents[1], 'holdout')


def test_continuation_keeps_failure_locked_and_refuses_candidate_drift_or_partial_history(tmp_path):
    production = tmp_path / 'runtime.py'
    production.write_text('unchanged', encoding='utf8')
    case = {'cohort': 'baseline20', 'bank_commitment_sha256': 'bank', 'turns': [
        {'question': 'first', 'reset': True}, {'question': 'second', 'reset': True}]}
    result = {**case, 'case_turns': case['turns'], 'status': 'STOPPED_SERVICE_ERROR',
              'runtime_sha256': {'runtime.py': sha256(production.read_bytes()).hexdigest(),
                                'scripts/evaluation/check_uet_native_ui.py': 'old-harness'}}
    result_path, journal_path = tmp_path / 'results.json', tmp_path / 'attempts.sqlite3'
    result_path.write_text(json.dumps(result), encoding='utf8')
    with sqlite3.connect(journal_path) as db:
        db.execute('CREATE TABLE attempts(digest TEXT,turn INTEGER,status TEXT)')
        db.execute('INSERT INTO attempts VALUES(?,1,?)', (question_digest('first'), 'failed'))
    remaining, prior, lineage = remaining_cohort(tmp_path, case, result_path, journal_path)
    assert remaining == [case['turns'][1]] and prior == [question_digest('first')]
    assert lineage['production_candidate_unchanged']
    production.write_text('changed', encoding='utf8')
    with pytest.raises(ValueError, match='candidate_changed'):
        remaining_cohort(tmp_path, case, result_path, journal_path)
    production.write_text('unchanged', encoding='utf8')
    case['turns'][1]['reset'] = False
    result['case_turns'] = case['turns']
    result_path.write_text(json.dumps(result), encoding='utf8')
    with pytest.raises(ValueError, match='interrupted_conversation'):
        remaining_cohort(tmp_path, case, result_path, journal_path)


def test_continue_after_observed_validation_failure_but_stop_on_service_failure():
    record = dict(http_status=503, pipeline=dict(validation={'error_type': 'LLMResponseError'},
        generation={'result': {'claims': []}}, provider_attempts=[{'result': {}}]))
    assert stop_for_service_error(record) is False
    record['pipeline']['provider_attempts'][0] = {'error_type': 'LLMProviderError'}
    assert stop_for_service_error(record) is True
    record['pipeline']['provider_attempts'] = []
    assert stop_for_service_error(record) is True
    record['http_status'] = 200
    assert stop_for_service_error(record) is False
