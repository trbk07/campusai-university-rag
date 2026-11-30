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
    server = server_module.create_server(app, map={}, **options)
    worker = Thread(target=server.run, daemon=True)
    worker.start()
    try:
        yield int(server.effective_port)
    finally:
        server.close()
        server.task_dispatcher.shutdown(timeout=2)
        worker.join(timeout=3)
        assert not worker.is_alive()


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


def test_dockerfile_lite_pins_readiness_candidate_parity():
    from pathlib import Path
    text = (Path(__file__).resolve().parents[1] / 'Dockerfile.lite').read_text(encoding='utf-8')
    assert 'CAMPUSAI_UET_RETRIEVAL_PROFILE=uet-lite-bm25' in text
    assert 'CAMPUSAI_UET_GENERATION_MODE=natural_grounded' in text
