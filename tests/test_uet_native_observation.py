"""The diagnostic harness must preserve actual values/failures and isolate traces."""
import json
import sqlite3
from hashlib import sha256
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch
from zipfile import ZipFile

import pytest

from campusai.llm import client
from campusai.rag import uet_answer
from campusai.rag.uet_answer import answer_uet
from campusai.rag.uet_nlu import understand_turn_with_llm
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from scripts.evaluation.check_uet_native_ui import (
    bind_runtime_index, browser_history_matches, load_cohort, remaining_cohort, stop_for_service_error,
)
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


def test_observer_retains_distinct_concurrent_ranked_evidence_lists(monkeypatch):
    first_running = Event()
    release_first = Event()

    def collect(question, *args, **kwargs):
        if question == 'first':
            first_running.set()
            if not release_first.wait(5):
                raise TimeoutError('fixture did not release first retrieval')
        return {'evidence': [{'chunk_id': question + '-top'}, {'chunk_id': question + '-second'}]}

    monkeypatch.setattr(uet_answer, 'collect_uet_evidence', collect)
    with observe_pipeline(), observed_request() as trace:
        with uet_answer.ThreadPoolExecutor(max_workers=2) as pool:
            first = pool.submit(uet_answer.collect_uet_evidence, 'first')
            try:
                assert first_running.wait(5)
                second = pool.submit(uet_answer.collect_uet_evidence, 'second').result(5)
            finally:
                release_first.set()
            assert first.result(5)['evidence'][0]['chunk_id'] == 'first-top'
    completed_first, completed_last = trace['routing_and_retrieval_attempts']
    assert completed_first['result'] == second
    assert completed_last['result']['evidence'] == [
        {'chunk_id': 'first-top'}, {'chunk_id': 'first-second'},
    ]
    assert (completed_last['started_monotonic_ns'] < completed_first['started_monotonic_ns']
            <= completed_first['completed_monotonic_ns'] <= completed_last['completed_monotonic_ns'])
    assert trace['routing_and_retrieval'] == completed_last


def test_browser_capture_requires_latest_in_session_user_turn_and_clean_reset():
    current = {'role': 'user', 'content': 'current session'}
    foreign = {'role': 'user', 'content': 'another session'}
    assistant = {'role': 'assistant', 'content': 'response'}
    assert browser_history_matches({'history': []}, [])
    assert browser_history_matches({'history': [current, assistant]}, ['trimmed', 'current session'])
    assert not browser_history_matches({'history': [current, assistant]}, [])
    assert not browser_history_matches({'history': [], 'last_turn_meta': {'year': 2026}}, [])
    assert not browser_history_matches({'history': [foreign, current]}, ['current session'])
    assert not browser_history_matches({'history': [assistant]}, ['current session'])


def test_observer_preserves_multiline_semantic_prompt_and_keeps_token_denominators(monkeypatch):
    result = {'intent_mode': 'banter', 'conversational_reply': 'Bạn cứ làm từng bước.', 'language': 'vi'}
    monkeypatch.setattr(client.GeminiClient, 'generate_json', lambda *a, **k: dict(result))
    successful = {'usageMetadata': {'promptTokenCount': 20, 'totalTokenCount': 29}, 'modelVersion': 'fixture'}

    def transport(marker):
        if marker == 'failed':
            raise client.LLMProviderError('transport-test')
        return successful

    monkeypatch.setattr(client, '_request_json', transport)
    llm = client.GeminiClient('local-test-placeholder', model='test')
    try:
        history = [{'role': 'user', 'content': 'Mai mình định thuyết trình lần đầu.'}]
        question = 'Mình hơi căng thẳng.'
        expected = understand_turn_with_llm(question, history=history, llm=llm)
        with observe_pipeline(), observed_request() as trace:
            actual = understand_turn_with_llm(question, history=history, llm=llm)
            assert client._request_json('successful') is successful
            with pytest.raises(client.LLMProviderError):
                client._request_json('failed')
        assert actual == expected
        plan = trace['semantic_planning']
        assert plan['planning_input']['current_message'] == question
        assert 'thuyết trình' in json.dumps(plan['planning_input']['recent_dialogue'], ensure_ascii=False)
        assert plan['result'] == result
        assert 'generation' not in trace
        assert trace['total_provider_calls'] == 2
        assert trace['provider_token_usage']['promptTokenCount'] == {
            'reported_tokens': 20, 'attempts_with_value': 1, 'attempts_without_value': 1,
        }
        assert trace['provider_token_usage']['candidatesTokenCount']['attempts_without_value'] == 2
        assert trace['provider_reported_models'] == {
            'attempts_by_model_version': {'fixture': 1}, 'attempts_without_model_version': 1,
        }
    finally:
        llm.close()


def test_observer_counts_completed_subqueries_and_records_incomplete_workers(monkeypatch):
    started = Event()
    release = Event()

    def transport():
        return {'usageMetadata': {'totalTokenCount': 11}}

    def slow():
        started.set()
        if not release.wait(5):
            raise TimeoutError('fixture worker did not release')
        return client._request_json()

    monkeypatch.setattr(client, '_request_json', transport)
    with observe_pipeline(), uet_answer.ThreadPoolExecutor(max_workers=1) as pool:
        with observed_request() as complete:
            assert pool.submit(client._request_json).result(5) == transport()
        assert complete['provider_accounting_complete']
        assert complete['total_provider_calls'] == 1
        assert complete['provider_token_usage']['totalTokenCount']['reported_tokens'] == 11

        try:
            with observed_request() as incomplete:
                pending = pool.submit(slow)
                assert started.wait(5)
            assert not incomplete['provider_accounting_complete']
            assert incomplete['unfinished_worker_tasks'] == 1
            assert stop_for_service_error({'http_status': 200, 'pipeline': incomplete})
        finally:
            release.set()
        assert pending.result(5) == transport()
        assert incomplete['provider_attempts'] == []


def test_only_committed_whole_development_cohort_is_loaded():
    case = load_cohort(Path(__file__).resolve().parents[1], 'baseline20')
    assert len(case['turns']) == 20
    assert sum(not q['reset'] for q in case['turns']) == 2
    assert all('required_facts' not in q for q in case['turns'])
    with pytest.raises(KeyError):
        load_cohort(Path(__file__).resolve().parents[1], 'holdout')


def test_native_lite_preflight_binds_the_actual_archive_without_a_dense_index(tmp_path):
    root = Path(__file__).resolve().parents[1]
    index = tmp_path / 'lite-index'
    index.mkdir()
    with ZipFile(root / 'releases/uet/quality-recovery-candidate.zip') as bundle:
        for name in ('bm25.json', 'sources.json', 'manifest.yaml'):
            (index / name).write_bytes(bundle.read(name))
    binding, identity = bind_runtime_index(tmp_path, index, 'uet-lite-bm25', index / 'manifest.yaml')
    assert set(binding) == {str(Path('lite-index', name)) for name in ('bm25.json', 'sources.json', 'manifest.yaml')}
    assert binding[str(Path('lite-index/bm25.json'))] == identity['bm25_sha256']
    assert binding[str(Path('lite-index/sources.json'))] == identity['sources_sha256']
    with pytest.raises(FileNotFoundError, match='dense.json'):
        bind_runtime_index(tmp_path, index, 'hybrid-bge-m3')
    (index / 'sources.json').write_text('{}', encoding='utf8')
    with pytest.raises(ValueError, match='frozen_lite_index_changed'):
        bind_runtime_index(tmp_path, index, 'uet-lite-bm25', index / 'manifest.yaml')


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
    record['response'] = {'degraded_reason': 'provider_rate_limited'}
    assert stop_for_service_error(record) is True
    record['response'] = {}
    record['pipeline']['provider_attempts'] = [{'error_type': 'LLMAuthenticationError'}]
    assert stop_for_service_error(record) is True
