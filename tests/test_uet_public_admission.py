"""Offline security tests; no model, browser or provider calls."""
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3

import pytest

from campusai.deployment.uet_admission import AdmissionDenied, DurableQueryAdmission
from campusai.deployment.uet_ingress import public_uet_ingress


def test_daily_budget_survives_restart_and_failures_and_clock_rollback(tmp_path, monkeypatch):
    clock = [1795900000.]
    monkeypatch.setattr('campusai.deployment.uet_admission.time.time', lambda: clock[0])
    first = DurableQueryAdmission(tmp_path, daily_limit=2)
    first.reserve('192.0.2.1')
    clock[0] += 70
    second = DurableQueryAdmission(tmp_path, daily_limit=2)
    second.reserve('192.0.2.2')  # Even if downstream fails, there is no refund.
    clock[0] -= 86400
    with pytest.raises(AdmissionDenied, match='daily_budget') as failure:
        second.reserve('192.0.2.3')
    assert failure.value.retry_after > 86400
    data = (tmp_path / 'uet-query-admission.sqlite3').read_bytes()
    assert b'192.0.2.' not in data and b'question' not in data


def test_rolling_client_and_global_limits_across_restart_and_midnight(tmp_path, monkeypatch):
    clock = [1795900000. // 86400 * 86400 + 86399]
    monkeypatch.setattr('campusai.deployment.uet_admission.time.time', lambda: clock[0])
    gate = DurableQueryAdmission(tmp_path, daily_limit=30, global_rpm=3, client_rpm=2)
    gate.reserve('192.0.2.1')
    gate.reserve('192.0.2.1')
    clock[0] += 2  # Day rollover must not reset the rolling client minute.
    gate = DurableQueryAdmission(tmp_path, daily_limit=30, global_rpm=3, client_rpm=2)
    with pytest.raises(AdmissionDenied, match='client_rate'):
        gate.reserve('192.0.2.1')
    gate.reserve('192.0.2.2')
    with pytest.raises(AdmissionDenied, match='global_rate'):
        gate.reserve('192.0.2.3')
    clock[0] += 61
    gate.reserve('192.0.2.1')


def test_concurrent_reservations_cannot_overdraw_daily_budget(tmp_path):
    gate = DurableQueryAdmission(tmp_path, daily_limit=3)
    def attempt(number):
        try:
            gate.reserve(f'192.0.2.{number + 1}')
            return True
        except AdmissionDenied:
            return False
    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(8))) == 3
    with sqlite3.connect(gate.path) as db:
        assert db.execute('SELECT COUNT(*) FROM requests').fetchone()[0] == 3


def test_changed_policy_keeps_usage_and_stale_worker_fails_closed(tmp_path):
    old = DurableQueryAdmission(tmp_path, daily_limit=5)
    old.reserve('192.0.2.1')
    new = DurableQueryAdmission(tmp_path, daily_limit=1)
    with pytest.raises(ValueError, match='policy_changed'):
        old.reserve('192.0.2.2')
    with pytest.raises(AdmissionDenied, match='daily_budget'):
        new.reserve('192.0.2.2')
    (tmp_path / 'uet-client-identity.key').unlink()
    with pytest.raises(ValueError, match='identity_key_missing'):
        DurableQueryAdmission(tmp_path, daily_limit=1)


@pytest.mark.parametrize('limits', [dict(daily_limit=0), dict(daily_limit=True),
    dict(daily_limit=10, client_rpm=6), dict(daily_limit=10, global_rpm=16)])
def test_invalid_limits_are_rejected(tmp_path, limits):
    with pytest.raises(ValueError, match='invalid_public_query_limits'):
        DurableQueryAdmission(tmp_path, **limits)


@pytest.fixture
def ingress(tmp_path):
    gate = DurableQueryAdmission(tmp_path, daily_limit=2)
    calls = []
    def app(env, start):
        calls.append(env)
        start('200 OK', [('Cache-Control', 'no-store')])
        return [b'{"fixture":true}']
    return public_uet_ingress(app, gate, host='api.example.test',
        origin='https://ui.example.test', trusted_proxy='127.0.0.1'), calls


def request(ingress, **changes):
    app, _ = ingress
    env = dict(REQUEST_METHOD='POST', PATH_INFO='/api/query',
        REMOTE_ADDR='127.0.0.1', HTTP_HOST='api.example.test',
        HTTP_X_FORWARDED_FOR='192.0.2.1', HTTP_X_FORWARDED_PROTO='https',
        HTTP_ORIGIN='https://ui.example.test')
    env.update(changes)
    result = {}
    def start(status, headers, exc_info=None):
        result.update(status=int(status.split()[0]), headers=dict(headers))
    result['body'] = json.loads(b''.join(app(env, start)))
    return result


@pytest.mark.parametrize('change', [
    dict(REMOTE_ADDR='192.0.2.9'), dict(HTTP_X_FORWARDED_FOR='192.0.2.1, 192.0.2.2'),
    dict(HTTP_X_FORWARDED_PROTO='http'), dict(HTTP_HOST='attacker.example'),
    dict(HTTP_ORIGIN='https://ui.example.test.attacker.example'),
    dict(HTTP_ORIGIN='http://ui.example.test'), dict(HTTP_ORIGIN='null'),
])
def test_spoofed_proxy_host_scheme_and_origin_never_reach_app(ingress, change):
    assert request(ingress, **change)['status'] == 403
    assert ingress[1] == []


def test_exact_cors_preflight_does_not_consume_budget(ingress):
    for _ in range(3):
        result = request(ingress, REQUEST_METHOD='OPTIONS',
            HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS='Content-Type')
        assert result['status'] == 200
        assert result['headers']['Access-Control-Allow-Origin'] == 'https://ui.example.test'
        assert 'Access-Control-Allow-Credentials' not in result['headers']
    assert ingress[1] == []
    assert request(ingress)['status'] == 200
    assert request(ingress)['status'] == 200
    denied = request(ingress)
    assert denied['status'] == 429
    assert denied['headers']['Access-Control-Allow-Origin'] == 'https://ui.example.test'
    assert denied['headers']['Access-Control-Expose-Headers'] == 'Retry-After'
    assert int(denied['headers']['Retry-After']) > 0
    assert len(ingress[1]) == 2
    assert ingress[1][0]['REMOTE_ADDR'] == '192.0.2.1'
    assert 'HTTP_ORIGIN' not in ingress[1][0]


def test_private_health_works_after_budget_exhaustion(ingress):
    request(ingress)
    request(ingress)
    assert request(ingress, REQUEST_METHOD='GET', PATH_INFO='/health',
        HTTP_HOST='localhost:8000', HTTP_X_FORWARDED_FOR='')['status'] == 200
    assert request(ingress, REQUEST_METHOD='GET', PATH_INFO='/health',
        HTTP_HOST='localhost:8000', REMOTE_ADDR='192.0.2.4')['status'] == 403


def test_counter_storage_failure_returns_503_without_downstream(ingress, monkeypatch):
    def fail(*a, **k):
        raise sqlite3.OperationalError('fixture storage failure')
    monkeypatch.setattr(DurableQueryAdmission, 'reserve', fail)
    assert request(ingress)['status'] == 503
    assert ingress[1] == []


def test_actual_uet_adapter_accepts_only_validated_frontend_and_preserves_read_only_routes(tmp_path, monkeypatch):
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.retrieval.dense_index import DenseIndex
    from campusai.uet_web import make_uet_wsgi_app
    from io import BytesIO
    items = [dict(chunk_id='fixture', content='Offline boundary fixture', metadata=dict(
        admission_year=2026, topic='programmes', status='official'))]
    dense = DenseIndex()
    dense.build(items, corpus_id='fixture-only')
    calls = []
    def answer(question, *args, **kwargs):
        calls.append(question)
        return dict(status='answered', answer='Offline boundary fixture', citations=[])
    monkeypatch.setattr('campusai.uet_web.answer_uet', answer)
    core = make_uet_wsgi_app(BM25Index(items), dense, object())
    guarded = public_uet_ingress(core, DurableQueryAdmission(tmp_path, daily_limit=1),
        host='api.example.test', origin='https://ui.example.test', trusted_proxy='127.0.0.1')
    body = b'{"question":"Offline fixture"}'
    env = {'wsgi.input': BytesIO(body), 'CONTENT_LENGTH': str(len(body)),
           'CONTENT_TYPE': 'application/json', 'HTTP_SEC_FETCH_SITE': 'cross-site'}
    assert request((guarded, calls), **env)['status'] == 200
    assert calls == ['Offline fixture']
    assert request((guarded, calls), REQUEST_METHOD='DELETE', PATH_INFO='/api/documents/x')['status'] == 404
    assert request((guarded, calls), **env)['status'] == 429
    assert calls == ['Offline fixture']


def test_public_factory_validates_before_provider_and_preserves_private_profile(tmp_path, monkeypatch):
    from scripts.operations import uet_public
    seen = []
    monkeypatch.setattr(uet_public, 'build_application', lambda *a, **k:
        (seen.append(k) or (lambda env, start: [], lambda: None)))
    with pytest.raises(ValueError, match='exact_public_host'):
        uet_public.build_public_application(tmp_path, state_root=tmp_path, host='api.example.test',
            origin='http://ui.example.test', trusted_proxy='127.0.0.1', daily_limit=10)
    assert not seen
    app, close = uet_public.build_public_application(tmp_path, state_root=tmp_path,
        host='api.example.test', origin='https://ui.example.test',
        trusted_proxy='127.0.0.1', daily_limit=10)
    assert callable(app) and callable(close)
    assert seen == [dict(state_root=tmp_path, preload_encoder=True)]
