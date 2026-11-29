"""Actual Chrome/static/HTTPS/CORS check with fixtures, never AI inference.

The two TLS origins and Waitress socket are loopback-only. The temporary
self-signed certificate is accepted only by this test browser via CDP; this
cannot certify a public certificate, deployed proxy, model or answer accuracy.
Requires the existing local browser/video tools and optional cryptography.
"""
import argparse
from datetime import datetime, timedelta, timezone
from functools import partial
from hashlib import sha256
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import ip_address
import json
from pathlib import Path
import ssl
import subprocess
from threading import Thread
import time

from campusai.deployment.uet_admission import DurableQueryAdmission
from campusai.deployment.uet_ingress import public_uet_ingress
from campusai.llm.client import LLMError, LLMRateLimitError, LLMResponseError
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.uet_web import make_uet_wsgi_app
from scripts.operations.serve_uet_public import server_options
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal


class Fixture:
    mode = 'answer'
    calls = 0

    def generate_json(self, prompt, *, schema):
        self.calls += 1
        if self.mode == 'provider':
            raise LLMError('controlled transport fixture')
        if self.mode == 'validation':
            raise LLMResponseError('controlled validation fixture')
        if self.mode == 'quota':
            raise LLMRateLimitError('controlled quota fixture')
        row = json.loads(prompt.split('\n', 1)[1])['evidence'][0]
        return {'claims': [{'text': row['content'],
            'support': [{'id': row['id'], 'quote': row['content']}]}],
            'qualifications': [], 'missing_information': False}


def local_tls(output):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = datetime.now(timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, 'Loopback fixture only')])
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
        .public_key(key.public_key()).serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=1)).not_valid_after(now + timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ip_address('127.0.0.1'))]), False)
        .sign(key, hashes.SHA256()))
    folder = output / 'fixture-tls'
    folder.mkdir()
    (folder / 'key.pem').write_bytes(key.private_bytes(serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    (folder / 'cert.pem').write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(folder / 'cert.pem', folder / 'key.pem')
    return context


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    output = args.output.resolve()
    if not output.is_relative_to(root / '.local_artifacts'):
        raise ValueError('fixture_output_must_stay_in_local_artifacts')
    output.mkdir(parents=True, exist_ok=False)
    tls = local_tls(output)
    fixture = Fixture()
    trace, frontend_trace, checks = [], [], []
    receipt = {'kind': 'actual_chrome_static_https_cross_origin_fixture',
        'started_utc': datetime.now(timezone.utc).isoformat(), 'provider_requests': 0,
        'real_encoder_loaded': False, 'admissions_accuracy_measured': False,
        'public_deployment': False, 'certificate_validation': 'CDP bypass for ephemeral loopback self-signed fixture only',
        'checks': checks, 'http_trace': trace, 'frontend_http_trace': frontend_trace,
        'source_sha256': {p: sha256((root / p).read_bytes()).hexdigest() for p in [
            'scripts/evaluation/check_uet_static_transport.py', 'scripts/release/build_uet_frontend.mjs',
            'src/campusai/deployment/uet_ingress.py', 'src/campusai/deployment/uet_admission.py',
            'src/campusai/uet_web.py', 'src/campusai/ui/scripts/admissions.js']}}
    upstream = browser = video = None
    servers, started_servers, threads = [], [], []

    class Static(SimpleHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def end_headers(self):
            frontend_trace.append({'method': self.command, 'path': self.path})
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            super().end_headers()

    class Proxy(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def forward(self):
            # Test TLS proxy overwrites forwarding headers before Waitress.
            headers = {key: value for key, value in self.headers.items()
                       if key.lower() not in {'connection', 'x-forwarded-for', 'x-forwarded-proto'}}
            headers.update({'X-Forwarded-For': self.client_address[0], 'X-Forwarded-Proto': 'https'})
            body = self.rfile.read(int(self.headers.get('Content-Length', '0')))
            connection = HTTPConnection('127.0.0.1', int(upstream.effective_port), timeout=10)
            try:
                connection.request(self.command, self.path, body or None, headers)
                response = connection.getresponse()
                payload = response.read()
                response_headers = dict(response.getheaders())
                trace.append({'method': self.command, 'path': self.path, 'status': response.status,
                    'origin': self.headers.get('Origin'), 'cookie_present': 'Cookie' in self.headers,
                    'cors_origin': response_headers.get('Access-Control-Allow-Origin'),
                    'cors_expose': response_headers.get('Access-Control-Expose-Headers'),
                    'retry_after': response_headers.get('Retry-After')})
                self.send_response(response.status)
                for key, value in response.getheaders():
                    if key.lower() not in {'connection', 'transfer-encoding', 'server', 'date'}:
                        self.send_header(key, value)
                self.end_headers()
                self.wfile.write(payload)
            finally:
                connection.close()

        do_GET = do_POST = do_OPTIONS = forward

    def start(server, target):
        thread = Thread(target=target, daemon=True)
        thread.start()
        threads.append(thread)

    def check(label, condition):
        passed = condition if isinstance(condition, bool) else browser.evaluate(condition)
        checks.append({'check': label, 'pass': passed is True})
        if passed is not True:
            raise AssertionError(label)

    def submit(mode):
        fixture.mode = mode
        browser.evaluate("document.querySelector('#question').value=" + json.dumps(
            'Học phí — kiểm thử transport, không phải đánh giá tuyển sinh'))
        browser.evaluate("document.querySelector('#send').click()")
        browser.wait_for("document.querySelector('#stop').hidden", 10, 'fixture_response')

    try:
        frontend = ThreadingHTTPServer(('127.0.0.1', 0), partial(Static, directory=str(output / 'static')))
        servers.append(frontend)
        proxy = ThreadingHTTPServer(('127.0.0.1', 0), Proxy)
        servers.append(proxy)
        origin = f'https://127.0.0.1:{frontend.server_port}'
        api = f'https://127.0.0.1:{proxy.server_port}'
        receipt.update(frontend_origin=origin, backend_origin=api)
        subprocess.run(['node', str(root / 'scripts/release/build_uet_frontend.mjs'),
            '--api-origin', api, '--output', str(output / 'static')], cwd=root,
            check=True, capture_output=True, timeout=15)
        rows = [{'chunk_id': 'cross-origin-fixture', 'page': 1, 'heading_path': ['Transport fixture only'],
            'content': 'Dữ liệu fixture kiểm thử HTTPS và CORS, không phải thông tin tuyển sinh.',
            'metadata': {'admission_year': 2031, 'status': 'official', 'topic': 'tuition',
                         'canonical_url': 'https://uet.vnu.edu.vn/'}}]
        dense = DenseIndex()
        dense.build(rows, corpus_id='cross-origin-fixture-not-admissions')
        core = make_uet_wsgi_app(BM25Index(rows), dense, fixture)
        app = public_uet_ingress(core, DurableQueryAdmission(output / 'fixture-state', daily_limit=4),
            host=f'127.0.0.1:{proxy.server_port}', origin=origin, trusted_proxy='127.0.0.1')
        from waitress.server import create_server
        options = server_options('127.0.0.1', 8000)
        options['port'] = 0
        upstream = create_server(app, map={}, **options)
        start(upstream, upstream.run)
        for server in servers:
            server.socket = tls.wrap_socket(server.socket, server_side=True)
            start(server, server.serve_forever)
            started_servers.append(server)
        browser = HeadlessLocal(args.browser, output)
        browser.call('Security.enable')
        browser.call('Security.setIgnoreCertificateErrors', {'ignore': True})
        browser.call('Page.navigate', {'url': origin})
        browser.wait_for("document.querySelector('#year')?.options.length === 2", 10, 'cross_origin_readiness')
        video = BrowserVideo(output, fps=5)
        check('distinct_https_loopback_origins', origin != api and origin.startswith('https:') and api.startswith('https:'))
        check('built_html_exact_api_origin', f'document.documentElement.dataset.apiOrigin === {json.dumps(api)}')
        check('csp_exact_backend_connection', f'document.querySelector(\'meta[http-equiv="Content-Security-Policy"]\').content.includes({json.dumps(api)})')
        check('readiness_only_on_backend', any(t['path'] == '/ready' and t['status'] == 200 for t in trace)
              and not any(t['path'] == '/ready' for t in frontend_trace))
        submit('answer')
        check('cross_origin_answer_and_source_rendered', "document.querySelector('.answer p').textContent.includes('fixture') && !!document.querySelector('.source a')")
        check('json_cors_preflight_passed', any(t['method'] == 'OPTIONS' and t['status'] == 200 for t in trace))
        check('actual_query_reaches_waitress', any(t['method'] == 'POST' and t['status'] == 200 for t in trace))
        browser.call('Emulation.setDeviceMetricsOverride', {'width': 390, 'height': 844, 'deviceScaleFactor': 1, 'mobile': True})
        browser.screenshot('mobile-cross-origin-answer.png')
        check('mobile_no_horizontal_overflow', 'document.documentElement.scrollWidth <= innerWidth')
        time.sleep(3)
        for mode, expected in [('provider', 'Nhà cung cấp AI'), ('validation', 'kiểm tra nguồn'), ('quota', 'hạn mức')]:
            submit(mode)
            check(mode + '_error_visible', f"document.querySelector('.answer:last-child').classList.contains('error') && document.querySelector('.answer:last-child').textContent.includes({json.dumps(expected)})")
            browser.screenshot(mode + '-cross-origin-error.png')
            time.sleep(2)
        check('retry_after_exposed_to_browser', browser.evaluate(f'''fetch({json.dumps(api + '/api/query')}, {{
            method:'POST', headers:{{'Content-Type':'application/json'}}, credentials:'omit', cache:'no-store',
            body:JSON.stringify({{question:'fixture admission boundary'}})
          }}).then(r => r.status === 429 && Number(r.headers.get('Retry-After')) > 0)'''))
        check('errors_not_automatically_retried', fixture.calls == 4)
        check('exact_origin_and_no_cookies', all(t['origin'] == origin and not t['cookie_present'] for t in trace))
        check('all_responses_have_exact_cors', all(t['cors_origin'] == origin for t in trace))
        browser.evaluate("document.querySelector('#new-chat').click()")
        check('reset_clears_conversation', "document.querySelector('#conversation').childElementCount === 0 && !document.querySelector('#welcome').hidden")
        check('no_browser_exceptions', not browser.events)
        receipt['status'] = 'PASS'
    except BaseException as error:
        receipt.update(status='FAIL', error={'type': type(error).__name__, 'message': str(error)})
        raise
    finally:
        if video:
            video.close()
        if browser:
            receipt['browser_exceptions'] = browser.events
            browser.close()
        for server in servers:
            if server in started_servers:
                server.shutdown()
            server.server_close()
        if upstream:
            upstream.close()
            upstream.task_dispatcher.shutdown(timeout=2)
        for thread in threads:
            thread.join(timeout=5)
        receipt.update(fixture_generation_calls=fixture.calls, ended_utc=datetime.now(timezone.utc).isoformat())
        (output / 'results.json').write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'status': receipt['status'], 'checks': len(checks), 'provider_requests': 0}))


if __name__ == '__main__':
    main()
