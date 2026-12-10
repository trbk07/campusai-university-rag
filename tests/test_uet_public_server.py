"""Bounded production transport with offline fixtures, never inference."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPConnection
import json
import signal
from threading import Event, Thread

import pytest

from campusai.deployment.uet_admission import DurableQueryAdmission
from campusai.deployment.uet_ingress import public_uet_ingress
from scripts.operations import serve_uet_public


@contextmanager
def running(app):
    server_module = pytest.importorskip('waitress.server')
    options = serve_uet_public.server_options('127.0.0.1', 8000)
    options['port'] = 0
    sockets = {}
    server = server_module.create_server(app, map=sockets, **options)
    worker = Thread(target=server.run, daemon=True)
    worker.start()
    try:
        yield int(server.effective_port)
    finally:
        try:
            # Close on the select loop's thread. Closing a socket while that
            # thread selects on it can raise a fatal invalid-handle exception.
            server.trigger.pull_trigger(lambda: server_module.wasyncore.close_all(sockets))
            worker.join(timeout=3)
            assert not worker.is_alive()
        finally:
            server.task_dispatcher.shutdown(timeout=2)


def request(port, path='/api/query', *, method='POST', body=b'{}', **headers):
    supplied = {'Host': 'api.example.test', 'Origin': 'https://ui.example.test',
        'X-Forwarded-For': '192.0.2.1', 'X-Forwarded-Proto': 'https',
        'Content-Type': 'application/json', **headers}
    connection = HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        connection.request(method, path, body, supplied)
        result = connection.getresponse()
        return result.status, dict(result.getheaders()), result.read()
    finally:
        connection.close()


def request_at_header_limit(port):
    # Fill the 8 KiB parser boundary exactly, with no unread trailing body or
    # header bytes when Waitress closes the rejected connection on Windows.
    connection = HTTPConnection('127.0.0.1', port, timeout=5)
    prefix = b'GET /api/query HTTP/1.1\r\nHost: api.example.test\r\nX-Too-Large: '
    try:
        connection.putrequest('GET', '/api/query', skip_host=True, skip_accept_encoding=True)
        connection.putheader('Host', 'api.example.test')
        connection.putheader('X-Too-Large', 'x' * (8192 - len(prefix) - len(b'\r\n\r\n')))
        connection.endheaders()
        result = connection.getresponse()
        result.read()
        return result.status
    finally:
        connection.close()


def test_socket_body_header_caps_and_unmodified_proxy_identity(tmp_path):
    calls = []
    def core(env, start):
        calls.append((env['REMOTE_ADDR'], env['wsgi.url_scheme']))
        start('200 OK', [('Content-Type', 'application/json')])
        return [b'{"fixture":true}']
    app = public_uet_ingress(core, DurableQueryAdmission(tmp_path, daily_limit=10),
        host='api.example.test', origin='https://ui.example.test', trusted_proxy='127.0.0.1')
    with running(app) as port:
        status, headers, _ = request(port)
        assert status == 200
        assert headers['Access-Control-Allow-Origin'] == 'https://ui.example.test'
        assert calls == [('192.0.2.1', 'https')]
        # Waitress rejects an oversized Content-Length before reading the body.
        # Sending that body concurrently races its immediate close on Windows
        # (TCP RST can hide the 413). Verify early rejection without that race;
        # actual oversized-body handling is also covered at the WSGI boundary.
        assert request(port, body=b'', **{'Content-Length': str(16384 + 1)})[0] == 413
        assert request_at_header_limit(port) == 431
        assert len(calls) == 1
        # Middleware still sees actual peer127.0.0.1; XFF cannot become peer.
        assert request(port, **{'X-Forwarded-For': '192.0.2.1, 127.0.0.1'})[0] == 403
        assert len(calls) == 1


def test_one_query_slot_rejects_busy_without_charging_and_health_remains_responsive(tmp_path):
    entered, release = Event(), Event()
    def core(env, start):
        if env['PATH_INFO'] == '/api/query':
            entered.set()
            assert release.wait(5)
        start('200 OK', [('Content-Type', 'application/json')])
        return [b'{}']
    admission = DurableQueryAdmission(tmp_path, daily_limit=2)
    app = public_uet_ingress(core, admission, host='api.example.test',
        origin='https://ui.example.test', trusted_proxy='127.0.0.1')
    with running(app) as port, ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(request, port)
        try:
            assert entered.wait(3)
            status, headers, _ = request(port)
            assert status == 429 and headers['Retry-After'] == '1'
            assert request(port, '/health', method='GET')[0] == 200
        finally:
            release.set()
        assert first.result(timeout=5)[0] == 200
        assert request(port)[0] == 200
        assert request(port)[0] == 429  # Two admitted queries; busy was not charged.


@pytest.mark.parametrize('bind,port', [('8.8.8.8', 8000), ('127.0.0.1', 80),
                                     ('127.0.0.1', True), ('127.0.0.1', 70000)])
def test_invalid_socket_configuration_is_rejected(bind, port):
    with pytest.raises(ValueError):
        serve_uet_public.server_options(bind, port)


def test_server_settings_and_resource_cleanup_on_bind_failure(tmp_path, monkeypatch):
    pytest.importorskip('waitress')
    seen, closed = [], []
    monkeypatch.setattr('scripts.operations.local_state.configure_cpu_budget', lambda _: None)
    monkeypatch.setattr(serve_uet_public, 'build_public_application',
        lambda *a, **k: (object(), lambda: closed.append(True)))
    def fail(app, **options):
        seen.append(options)
        raise OSError('fixture_port_busy')
    monkeypatch.setattr('waitress.serve', fail)
    with pytest.raises(OSError, match='fixture_port_busy'):
        serve_uet_public.main(['--index', str(tmp_path), '--state-root', str(tmp_path),
            '--host', 'api.example.test', '--origin', 'https://ui.example.test',
            '--trusted-proxy', '127.0.0.1', '--daily-limit', '10'])
    assert closed == [True]
    assert seen[0]['threads'] == 4 and seen[0]['connection_limit'] == 32
    assert seen[0]['channel_request_lookahead'] == 0
    assert seen[0]['trusted_proxy'] is None
    assert seen[0]['clear_untrusted_proxy_headers'] is False


def test_downstream_exception_releases_public_slot(tmp_path):
    from io import BytesIO
    state = []
    def core(env, start):
        state.append(True)
        if len(state) == 1:
            raise RuntimeError('fixture_downstream')
        start('200 OK', [])
        return [b'{}']
    app = public_uet_ingress(core, DurableQueryAdmission(tmp_path, daily_limit=3),
        host='api.example.test', origin='https://ui.example.test', trusted_proxy='127.0.0.1')
    env = dict(REQUEST_METHOD='POST', PATH_INFO='/api/query', REMOTE_ADDR='127.0.0.1',
        HTTP_HOST='api.example.test', HTTP_X_FORWARDED_PROTO='https',
        HTTP_X_FORWARDED_FOR='192.0.2.1')
    with pytest.raises(RuntimeError, match='fixture_downstream'):
        app(env, lambda *a: None)
    assert b''.join(app(env, lambda *a: None)) == b'{}'


def test_sigterm_restores_handler_and_closes_application(tmp_path, monkeypatch):
    pytest.importorskip('waitress')
    previous = signal.getsignal(signal.SIGTERM)
    closed = []
    monkeypatch.setattr('scripts.operations.local_state.configure_cpu_budget', lambda _: None)
    monkeypatch.setattr(serve_uet_public, 'build_public_application',
        lambda *a, **k: (object(), lambda: closed.append(True)))
    def terminate(app, **options):
        signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)
    monkeypatch.setattr('waitress.serve', terminate)
    with pytest.raises(SystemExit) as result:
        serve_uet_public.main(['--index', str(tmp_path), '--state-root', str(tmp_path),
            '--host', 'api.example.test', '--origin', 'https://ui.example.test',
            '--trusted-proxy', '127.0.0.1', '--daily-limit', '10'])
    assert result.value.code == 0 and closed == [True]
    assert signal.getsignal(signal.SIGTERM) == previous


def test_dockerfile_lite_and_render_blueprint_pin_readiness_parity(tmp_path):
    from pathlib import Path
    import yaml
    root = Path(__file__).resolve().parents[1]
    text = (root / 'Dockerfile.lite').read_text(encoding='utf-8')
    assert 'CAMPUSAI_UET_RETRIEVAL_PROFILE=uet-lite-bm25' in text
    assert 'CAMPUSAI_UET_GENERATION_MODE=natural_grounded' in text
    assert '/app/index' in text

    blueprint = yaml.safe_load((root / 'render.yaml').read_text(encoding='utf-8'))
    svc = blueprint['services'][0]
    assert svc['plan'] == 'free' and svc['runtime'] == 'docker'
    assert svc['dockerfilePath'] == './Dockerfile.lite'
    assert svc['healthCheckPath'] == '/health'
    envs = {entry['key']: entry for entry in svc['envVars']}
    assert envs['CAMPUSAI_UET_RETRIEVAL_PROFILE']['value'] == 'uet-lite-bm25'
    assert envs['CAMPUSAI_UET_GENERATION_MODE']['value'] == 'natural_grounded'
    assert envs['CAMPUSAI_REQUIRE_REMOTE_KV']['value'] == 'true'
    assert envs['CAMPUSAI_CLIENT_IP_HEADER']['value'] == 'CF-Connecting-IP'
    for secret_key in ('GEMINI_API_KEY', 'QUOTA_STORE_URL', 'QUOTA_STORE_TOKEN',
                       'CAMPUSAI_CLIENT_HMAC_KEY', 'CAMPUSAI_PUBLIC_ORIGIN', 'CAMPUSAI_STAGING_TOKEN'):
        assert envs[secret_key].get('sync') is False


def test_serve_uet_public_accepts_render_env_configuration(tmp_path, monkeypatch):
    pytest.importorskip('waitress')
    captured = {}
    monkeypatch.setattr('scripts.operations.local_state.configure_cpu_budget', lambda _: None)
    monkeypatch.setattr(serve_uet_public, 'build_public_application',
        lambda index, **kw: (captured.update(index=index, **kw) or object(), lambda: None))
    seen_server = {}
    monkeypatch.setattr('waitress.serve', lambda app, **opts: seen_server.update(opts))
    state_dir = tmp_path / 'ephemeral-state'
    monkeypatch.setenv('CAMPUSAI_PUBLIC_INDEX', str(tmp_path))
    monkeypatch.setenv('CAMPUSAI_STATE_ROOT', str(state_dir))
    monkeypatch.setenv('RENDER_EXTERNAL_HOSTNAME', 'campusai-staging.onrender.com')
    monkeypatch.setenv('CAMPUSAI_PUBLIC_ORIGIN', 'https://campusai-ui.vercel.app')
    monkeypatch.setenv('CAMPUSAI_TRUSTED_PROXY', '10.0.0.0/8,127.0.0.1/32')
    monkeypatch.setenv('CAMPUSAI_CLIENT_IP_HEADER', 'CF-Connecting-IP')
    fixture_gate = 'fixture-gate-' + '000011112222'
    monkeypatch.setenv('CAMPUSAI_STAGING_TOKEN', fixture_gate)
    monkeypatch.setenv('CAMPUSAI_PUBLIC_DAILY_LIMIT', '300')
    monkeypatch.setenv('CAMPUSAI_PUBLIC_BIND', '0.0.0.0')
    monkeypatch.setenv('PORT', '10000')
    serve_uet_public.main([])
    assert captured['host'] == 'campusai-staging.onrender.com'
    assert captured['client_ip_header'] == 'CF-Connecting-IP'
    assert captured['staging_token'] == fixture_gate
    assert seen_server['host'] == '0.0.0.0' and seen_server['port'] == 10000


def test_staging_security_audit_instrumented_and_never_accepts_429_as_payload_pass(tmp_path, monkeypatch):
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.uet_web import make_uet_wsgi_app
    from scripts.release.audit_uet_staging_security import run_security_audit
    items = [dict(chunk_id='1', content='Ngành CNTT chỉ tiêu 200', metadata=dict(
        admission_year=2026, topic='programmes', status='official'))]
    manifest = dict(corpus_id='uet-lite-test', created_at='2026-11-30T00:00:00Z')
    provider_calls = [0]
    def forbid_answer(*a, **k):
        provider_calls[0] += 1
        raise AssertionError('llm_must_not_be_called')
    monkeypatch.setattr('campusai.uet_web.answer_uet', forbid_answer)
    core = make_uet_wsgi_app(BM25Index(items), None, object(), manifest=manifest)
    audit_gate = 'audit-gate-' + 'aaaabbbbcccc'
    app = public_uet_ingress(core, DurableQueryAdmission(tmp_path, daily_limit=20, client_rpm=4),
        host='api.example.test', origin='https://ui.example.test',
        trusted_proxy='127.0.0.1', client_ip_header='CF-Connecting-IP', staging_token=audit_gate)
    with running(app) as port:
        report = run_security_audit(
            f'http://127.0.0.1:{port}',
            allowed_origin='https://ui.example.test',
            staging_token=audit_gate,
            proxy_headers={
                'Host': 'api.example.test',
                'X-Forwarded-Proto': 'https',
                'CF-Connecting-IP': '203.0.113.55',
            },
            check_rate_limit=True,
            rate_limit_burst=6,
            provider_call_counter=lambda: provider_calls[0],
        )
        blackbox = run_security_audit(
            f'http://127.0.0.1:{port}',
            allowed_origin='https://ui.example.test',
            staging_token=audit_gate,
            proxy_headers={
                'Host': 'api.example.test',
                'X-Forwarded-Proto': 'https',
                'CF-Connecting-IP': '203.0.113.88',
            },
            check_rate_limit=False,
        )
    assert report['provider_calls_verification'] == 'instrumented_exact'
    assert report['provider_calls_observed'] == 0
    assert report['probes_all_pre_inference'] is True
    assert report['pass'] is True, json.dumps(report, indent=2)
    assert blackbox['provider_calls_verification'] == 'blackbox_pre_inference_only'
    assert blackbox['provider_calls_observed'] is None
    assert blackbox['pass'] is True

    # Low client_rpm=1 triggers 429 during boundary probes; payload checks MUST FAIL instead of passing 429.
    tight_app = public_uet_ingress(core, DurableQueryAdmission(tmp_path / 'tight', daily_limit=5, client_rpm=1),
        host='api.example.test', origin='https://ui.example.test',
        trusted_proxy='127.0.0.1', client_ip_header='CF-Connecting-IP')
    with running(tight_app) as port:
        failed = run_security_audit(
            f'http://127.0.0.1:{port}',
            allowed_origin='https://ui.example.test',
            proxy_headers={'Host': 'api.example.test', 'X-Forwarded-Proto': 'https', 'CF-Connecting-IP': '203.0.113.99'},
            check_rate_limit=False,
        )
    assert failed['pass'] is False
    by_name = {c['name']: c for c in failed['checks']}
    assert by_name['invalid_schema_rejected']['status'] == 429
    assert by_name['invalid_schema_rejected']['pass'] is False
