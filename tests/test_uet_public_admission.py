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
    dict(daily_limit=10, client_rpm=16), dict(daily_limit=10, global_rpm=10, client_rpm=11),
    dict(daily_limit=10, global_rpm=16)])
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
    assert len(seen) == 1 and seen[0]['state_root'] == tmp_path and seen[0]['preload_encoder']
    assert callable(seen[0]['report_identity'])


def test_lite_startup_reports_the_same_verified_identity_to_ci_and_public_logs(tmp_path, monkeypatch, capsys):
    from pathlib import Path
    from zipfile import ZipFile

    from scripts.operations import serve_uet, uet_public

    class NoProvider:
        def close(self):
            pass

    root = Path(__file__).resolve().parents[1]
    index = tmp_path / 'index'
    index.mkdir()
    with ZipFile(root / 'releases/uet/quality-recovery-candidate.zip') as bundle:
        for name in ('bm25.json', 'sources.json', 'manifest.yaml'):
            (index / name).write_bytes(bundle.read(name))
    monkeypatch.setenv('CAMPUSAI_UET_RETRIEVAL_PROFILE', 'uet-lite-bm25')
    monkeypatch.setenv('CAMPUSAI_UET_LITE_MANIFEST', str(index / 'manifest.yaml'))
    monkeypatch.setenv('CAMPUSAI_UET_GENERATION_MODE', 'natural_grounded')
    monkeypatch.setenv('GEMINI_API_KEY', 'local-test-placeholder')
    monkeypatch.delenv('RENDER_GIT_COMMIT', raising=False)
    monkeypatch.setenv('CAMPUSAI_MEASUREMENT_SOURCE_SHA', 'a' * 40)
    monkeypatch.setattr(serve_uet, 'create_llm', lambda *a, **k: NoProvider())
    identities = []
    ci_app, close = serve_uet.build_application(index, report_identity=identities.append)
    try:
        ready = b''.join(ci_app({'REQUEST_METHOD': 'GET', 'PATH_INFO': '/ready'}, lambda *_: None))
        assert json.loads(ready)['snapshot'] == identities[0]['index']['corpus_id']
        assert 'fingerprints' not in json.loads(ready)
    finally:
        close()
    monkeypatch.delenv('CAMPUSAI_MEASUREMENT_SOURCE_SHA')
    monkeypatch.setenv('RENDER_GIT_COMMIT', 'a' * 40)
    _, close = uet_public.build_public_application(index, state_root=tmp_path / 'state',
        host='api.example.test', origin='https://ui.example.test', trusted_proxy='127.0.0.1', daily_limit=10)
    close()
    output = capsys.readouterr().out
    line = next(line for line in output.splitlines() if line.startswith('CAMPUSAI_UET_RUNTIME_IDENTITY='))
    assert json.loads(line.split('=', 1)[1]) == identities[0]
    assert identities[0]['source_commit'] == 'a' * 40
    assert 'local-test-placeholder' not in output


def test_cidr_proxy_cgnat_rightmost_hops_and_edge_header_block_xff_spoofing(tmp_path):
    calls = []
    def core(env, start):
        calls.append(env['REMOTE_ADDR'])
        start('200 OK', [])
        return [b'{"ok":true}']

    gate = DurableQueryAdmission(tmp_path, daily_limit=10)
    with pytest.raises(ValueError, match='public_trusted_proxy_cidr_forbidden'):
        public_uet_ingress(core, gate, host='api.example.test', origin='https://ui.example.test',
                           trusted_proxy='198.51.100.0/24')
    with pytest.raises(ValueError, match='unsafe_trusted_proxy_cidr'):
        public_uet_ingress(core, gate, host='api.example.test', origin='https://ui.example.test',
                           trusted_proxy='0.0.0.0/0')

    # Multi-hop XFF strips trusted hops from the right so forged left-side XFF cannot spoof identity.
    app_hops = public_uet_ingress(core, gate, host='api.example.test', origin='https://ui.example.test',
        trusted_proxy='100.64.0.0/10, 127.0.0.1/32', trusted_proxy_hops=2)
    res = request((app_hops, calls), REMOTE_ADDR='100.64.5.9',
                  HTTP_X_FORWARDED_FOR='9.9.9.9, 198.51.100.44, 172.71.195.123')
    assert res['status'] == 200 and calls[-1] == '198.51.100.44'

    # Render / Cloudflare edge header ignores caller-supplied X-Forwarded-For entirely.
    app_edge = public_uet_ingress(core, gate, host='api.example.test', origin='https://ui.example.test',
        trusted_proxy='10.0.0.0/8, 127.0.0.1/32', client_ip_header='True-Client-IP')
    res2 = request((app_edge, calls), REMOTE_ADDR='10.226.90.65',
                   HTTP_TRUE_CLIENT_IP='203.0.113.77',
                   HTTP_X_FORWARDED_FOR='1.2.3.4, 5.6.7.8')
    assert res2['status'] == 200 and calls[-1] == '203.0.113.77'
    assert request((app_edge, calls), REMOTE_ADDR='10.226.90.65', HTTP_TRUE_CLIENT_IP='')['status'] == 403


def test_staging_token_locks_public_routes_and_allows_trusted_internal_health(tmp_path):
    calls = []
    def core(env, start):
        calls.append(env['PATH_INFO'])
        start('200 OK', [])
        return [b'{"status":"ok"}']

    gate = DurableQueryAdmission(tmp_path, daily_limit=1)
    lock_header = 'fixture-staging-lock-0001'
    app = public_uet_ingress(core, gate, host='api.example.test', origin='https://ui.example.test',
        trusted_proxy='10.0.0.0/8, 127.0.0.1/32', client_ip_header='True-Client-IP',
        staging_token=lock_header)
    # Missing or wrong staging token returns 401 without consuming daily quota (limit=1).
    assert request((app, calls), REMOTE_ADDR='10.1.2.3', HTTP_TRUE_CLIENT_IP='203.0.113.5')['status'] == 401
    assert request((app, calls), REMOTE_ADDR='10.1.2.3', HTTP_TRUE_CLIENT_IP='203.0.113.5',
                   HTTP_X_STAGING_TOKEN='wrong')['status'] == 401
    assert calls == []
    # CORS preflight works cleanly and authorizes X-Staging-Token header.
    preflight = request((app, calls), REQUEST_METHOD='OPTIONS', REMOTE_ADDR='10.1.2.3',
        HTTP_TRUE_CLIENT_IP='203.0.113.5', HTTP_ACCESS_CONTROL_REQUEST_METHOD='POST',
        HTTP_ACCESS_CONTROL_REQUEST_HEADERS='Content-Type, X-Staging-Token')
    assert preflight['status'] == 200
    assert 'X-Staging-Token' in preflight['headers']['Access-Control-Allow-Headers']
    # Render internal HTTP /health probe succeeds with exact host and no XFF/Origin.
    health = request((app, calls), REQUEST_METHOD='GET', PATH_INFO='/health',
        REMOTE_ADDR='10.1.2.3', HTTP_X_FORWARDED_FOR='', HTTP_X_FORWARDED_PROTO='', HTTP_ORIGIN='')
    assert health['status'] == 200
    # Valid staging token proceeds to quota & downstream app once.
    ok = request((app, calls), REMOTE_ADDR='10.1.2.3', HTTP_TRUE_CLIENT_IP='203.0.113.5',
                 HTTP_X_STAGING_TOKEN=lock_header)
    assert ok['status'] == 200
    assert request((app, calls), REMOTE_ADDR='10.1.2.3', HTTP_TRUE_CLIENT_IP='203.0.113.5',
                   HTTP_X_STAGING_TOKEN=lock_header)['status'] == 429


def test_zero_llm_fast_path_bypasses_ai_quota_and_supports_higher_ai_rpm(tmp_path, monkeypatch):
    from io import BytesIO
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.uet_web import make_uet_wsgi_app

    monkeypatch.setenv('CAMPUSAI_UET_GENERATION_MODE', 'natural_grounded')
    items = [
        dict(
            chunk_id='cut-1',
            heading_path=['Điểm chuẩn'],
            content='Nhóm ngành: Công nghệ thông tin | Mã xét tuyển: CN1 | Ngành đào tạo: Công nghệ thông tin | Điểm trúng tuyển: 25',
            metadata=dict(admission_year=2026, topic='cutoff', status='official',
                          source_title='Điểm chuẩn 2026', canonical_url='https://tuyensinh.uet.vnu.edu.vn/2026'),
        ),
        dict(
            chunk_id='sch-1',
            heading_path=['Học bổng'],
            content='Chính sách học bổng Chính phủ theo Nghị định số 179/2026/NĐ-CP dành cho ngành kỹ thuật then chốt.',
            metadata=dict(admission_year=2026, topic='scholarships', status='official',
                          source_title='Thông tin tuyển sinh 2026', canonical_url='https://tuyensinh.uet.vnu.edu.vn/2026'),
        ),
    ]

    class CountingLLM:
        def __init__(self):
            self.calls = 0

        def generate_json(self, prompt, *, schema):
            self.calls += 1
            return {
                'status': 'answered',
                'answer_vi': 'Học bổng áp dụng theo Nghị định số 179/2026/NĐ-CP [E1].',
                'cited_evidence_ids': ['E1'],
                'missing_scope_note': '',
            }

    llm = CountingLLM()
    core = make_uet_wsgi_app(
        BM25Index(items, 'vi'), None, llm,
        manifest={'corpus_id': 'fastpath-test', 'corpus_hash': 'hash1'},
    )
    # Default public limits now allow 12 client / 15 global AI queries per minute.
    default_gate = DurableQueryAdmission(tmp_path / 'default', daily_limit=20)
    assert default_gate.policy == (20, 15, 12)

    # Tight AI budget (daily=1, client_rpm=1) must NOT block zero-LLM direct/social/cached queries.
    tight_gate = DurableQueryAdmission(tmp_path / 'tight', daily_limit=1, global_rpm=15, client_rpm=1)
    guarded = public_uet_ingress(
        core, tight_gate,
        host='api.example.test', origin='https://ui.example.test', trusted_proxy='127.0.0.1',
        fast_path_rpm=25,
    )

    def send_q(question):
        raw = json.dumps({'question': question}).encode('utf-8')
        return request(
            (guarded, []),
            **{'wsgi.input': BytesIO(raw), 'CONTENT_LENGTH': str(len(raw)), 'CONTENT_TYPE': 'application/json'},
        )

    # 20 rapid zero-LLM queries succeed cleanly without exhausting daily=1 AI budget.
    for i in range(10):
        assert send_q('hello ad')['status'] == 200
        res_cut = send_q('điểm chuẩn CNTT 2026')
        assert res_cut['status'] == 200 and '25' in res_cut['body']['answer']
    assert llm.calls == 0

    # AI-requiring query still runs cleanly using the preserved daily=1 budget (first call -> LLM, second -> cache hit!).
    ai_1 = send_q('Học bổng Nghị định 179 năm 2026 hỗ trợ ra sao?')
    assert ai_1['status'] == 200 and llm.calls == 1
    ai_cached = send_q('Học bổng Nghị định 179 năm 2026 hỗ trợ ra sao?')
    assert ai_cached['status'] == 200 and ai_cached['body'].get('cache_hit') is True and llm.calls == 1

    # Next brand-new AI query hits daily=1 admission guard cleanly (429 Retry-After).
    ai_2 = send_q('Học bổng năm 2026 dành cho nhóm ngành nào?')
    assert ai_2['status'] == 429 and int(ai_2['headers']['Retry-After']) > 0

    # Fast-path anti-flood guard still triggers cleanly past fast_path_rpm=25.
    statuses = [send_q('hello ad')['status'] for _ in range(10)]
    assert 429 in statuses
