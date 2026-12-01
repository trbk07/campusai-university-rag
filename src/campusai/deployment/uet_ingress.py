"""Explicit HTTPS ingress for the UET app, behind a trusted TLS proxy.

Supports both a single loopback/local TLS proxy (single IP in X-Forwarded-For)
and managed PaaS reverse proxies (verified private/CGNAT proxy CIDRs, right-to-left
trusted proxy hop counting or edge-overwritten client IP header, and optional
staging access token enforcement).
"""
from collections import OrderedDict, deque
import hmac
from io import BytesIO
from ipaddress import ip_address, ip_network
import math
import sqlite3
from threading import BoundedSemaphore, Lock
import time
from urllib.parse import urlsplit

from campusai.http_transport import WebError, _json_response, _read
from campusai.llm.quota_store import QuotaStoreUnavailable
from .uet_admission import AdmissionDenied

_ALLOWED_PRIVATE_PROXY_CIDRS = (
    ip_network('10.0.0.0/8'),
    ip_network('172.16.0.0/12'),
    ip_network('192.168.0.0/16'),
    ip_network('100.64.0.0/10'),
    ip_network('127.0.0.0/8'),
    ip_network('169.254.0.0/16'),
    ip_network('::1/128'),
    ip_network('fc00::/7'),
    ip_network('fe80::/10'),
)
_ALLOWED_CLIENT_IP_HEADERS = {
    'cf-connecting-ip': 'HTTP_CF_CONNECTING_IP',
    'true-client-ip': 'HTTP_TRUE_CLIENT_IP',
    'x-real-ip': 'HTTP_X_REAL_IP',
}


def _parse_trusted_proxies(spec):
    if not isinstance(spec, str) or not spec.strip():
        raise ValueError('trusted_proxy_required')
    networks = []
    for raw in spec.split(','):
        token = raw.strip()
        if not token:
            raise ValueError('invalid_trusted_proxy')
        net = ip_network(token, strict=False)
        if net.prefixlen == 0 or net.is_unspecified or net.is_multicast:
            raise ValueError('unsafe_trusted_proxy_cidr')
        if net.num_addresses > 1 and not any(
            net.version == allowed.version and net.subnet_of(allowed)
            for allowed in _ALLOWED_PRIVATE_PROXY_CIDRS
        ):
            raise ValueError('public_trusted_proxy_cidr_forbidden')
        networks.append(net)
    return tuple(networks)


def _extract_client_ip(environ, *, client_ip_wsgi_key, trusted_proxy_hops):
    if client_ip_wsgi_key:
        raw = (environ.get(client_ip_wsgi_key) or '').strip()
        if not raw or ',' in raw:
            raise ValueError('invalid_client_ip_header')
        return str(ip_address(raw))
    raw_xff = environ.get('HTTP_X_FORWARDED_FOR', '')
    parts = [part.strip() for part in raw_xff.split(',') if part.strip()]
    if trusted_proxy_hops == 1:
        if len(parts) != 1:
            raise ValueError('invalid_xff_single_hop')
        return str(ip_address(parts[0]))
    if len(parts) < trusted_proxy_hops:
        raise ValueError('insufficient_xff_hops')
    validated = [str(ip_address(part)) for part in parts]
    return validated[-trusted_proxy_hops]


class _FastPathRateLimiter:
    """In-memory sliding-window anti-flood guard for zero-LLM verified/cached responses."""

    def __init__(self, *, client_rpm: int = 60, global_rpm: int = 300, max_clients: int = 2048) -> None:
        self.client_rpm = client_rpm
        self.global_rpm = global_rpm
        self.max_clients = max_clients
        self._lock = Lock()
        self._global_hits: deque[float] = deque()
        self._by_client: OrderedDict[str, deque[float]] = OrderedDict()

    def _prune(self, dq: deque[float], cutoff: float) -> None:
        while dq and dq[0] <= cutoff:
            dq.popleft()

    def check_delay(self, client: str) -> int | None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            self._prune(self._global_hits, cutoff)
            if len(self._global_hits) >= self.global_rpm:
                return max(1, math.ceil(self._global_hits[0] + 60.0 - now))
            dq = self._by_client.get(client)
            if dq is not None:
                self._prune(dq, cutoff)
                if len(dq) >= self.client_rpm:
                    return max(1, math.ceil(dq[0] + 60.0 - now))
        return None

    def record(self, client: str) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            self._prune(self._global_hits, cutoff)
            self._global_hits.append(now)
            dq = self._by_client.get(client)
            if dq is None:
                dq = deque()
                self._by_client[client] = dq
                if len(self._by_client) > self.max_clients:
                    self._by_client.popitem(last=False)
            else:
                self._prune(dq, cutoff)
                self._by_client.move_to_end(client)
            dq.append(now)


def public_uet_ingress(
    app,
    admission,
    *,
    host,
    origin,
    trusted_proxy,
    trusted_proxy_hops=1,
    client_ip_header=None,
    staging_token=None,
    fast_path_rpm=60,
):
    url = urlsplit(origin)
    if (url.scheme != 'https' or not url.hostname or url.username or url.password
            or url.path or url.query or url.fragment or url.netloc != url.netloc.lower()
            or not host or urlsplit('https://' + host).netloc != host
            or any(c in host for c in '/?#@\\') or host != host.lower()):
        raise ValueError('exact_public_host_and_https_origin_required')
    proxy_networks = _parse_trusted_proxies(trusted_proxy)
    if type(trusted_proxy_hops) is not int or not 1 <= trusted_proxy_hops <= 4:
        raise ValueError('invalid_trusted_proxy_hops')
    client_ip_wsgi_key = None
    if client_ip_header is not None and str(client_ip_header).strip():
        normalized_header = str(client_ip_header).strip().lower()
        if normalized_header not in _ALLOWED_CLIENT_IP_HEADERS:
            raise ValueError('unsupported_client_ip_header')
        client_ip_wsgi_key = _ALLOWED_CLIENT_IP_HEADERS[normalized_header]
    expected_staging_token = None
    if staging_token is not None and str(staging_token).strip():
        token_text = str(staging_token).strip()
        if len(token_text) < 16 or any(ch in token_text for ch in ('\r', '\n', ' ')):
            raise ValueError('invalid_staging_token')
        expected_staging_token = token_text

    inference_slot = BoundedSemaphore(1)
    fast_limiter = _FastPathRateLimiter(client_rpm=fast_path_rpm, global_rpm=max(fast_path_rpm * 5, 300))
    policy = getattr(admission, 'policy', None)
    invalid_client_rpm = policy[2] if isinstance(policy, tuple) and len(policy) >= 3 and isinstance(policy[2], int) else fast_path_rpm
    invalid_global_rpm = policy[1] if isinstance(policy, tuple) and len(policy) >= 2 and isinstance(policy[1], int) else max(invalid_client_rpm * 5, 15)
    invalid_limiter = _FastPathRateLimiter(client_rpm=invalid_client_rpm, global_rpm=invalid_global_rpm)
    allowed_cors_headers = {'content-type', ''} | ({'x-staging-token'} if expected_staging_token else set())
    cors_allow_header_value = 'Content-Type, X-Staging-Token' if expected_staging_token else 'Content-Type'

    def _is_trusted_proxy(addr):
        return any(addr in net for net in proxy_networks)

    def dispatch(environ, start_response):
        def reject(error, status, delay=None):
            extra = [('Retry-After', str(delay))] if delay else []
            if environ.get('HTTP_ORIGIN') == origin:
                extra += [('Access-Control-Allow-Origin', origin), ('Vary', 'Origin'),
                          ('Access-Control-Expose-Headers', 'Retry-After')]
            return _json_response({'error': error}, start_response, status, extra=extra)

        route = environ.get('REQUEST_METHOD'), environ.get('PATH_INFO')
        remote_raw = environ.get('REMOTE_ADDR', '')
        http_host = environ.get('HTTP_HOST', '')
        # Container / PaaS liveness checks stay private and never consume quota.
        if (route in {('GET', '/health'), ('GET', '/ready')}
                and (http_host in {'localhost:8000', '127.0.0.1:8000'}
                     or http_host.startswith(('localhost:', '127.0.0.1:')))
                and remote_raw in {'127.0.0.1', '::1'}):
            return app(environ, start_response)
        try:
            remote_addr = ip_address(remote_raw)
        except ValueError:
            return reject('invalid_ingress', 403)
        if (route == ('GET', '/health')
                and _is_trusted_proxy(remote_addr)
                and http_host == host
                and not environ.get('HTTP_X_FORWARDED_FOR')
                and not environ.get('HTTP_ORIGIN')):
            return app(environ, start_response)
        try:
            if not _is_trusted_proxy(remote_addr):
                return reject('untrusted_ingress', 403)
            client = _extract_client_ip(
                environ,
                client_ip_wsgi_key=client_ip_wsgi_key,
                trusted_proxy_hops=trusted_proxy_hops,
            )
        except ValueError:
            return reject('invalid_ingress', 403)
        if (http_host != host
                or environ.get('HTTP_X_FORWARDED_PROTO') != 'https'):
            return reject('https_ingress_required', 403)
        supplied_origin = environ.get('HTTP_ORIGIN')
        if supplied_origin and supplied_origin != origin:
            return reject('cross_origin_denied', 403)
        if route == ('OPTIONS', '/api/query'):
            requested = environ.get('HTTP_ACCESS_CONTROL_REQUEST_HEADERS', '').lower().split(',')
            if (supplied_origin != origin
                    or environ.get('HTTP_ACCESS_CONTROL_REQUEST_METHOD') != 'POST'
                    or any(h.strip() not in allowed_cors_headers for h in requested)):
                return reject('cross_origin_denied', 403)
            return _json_response({}, start_response, 200, extra=[
                ('Access-Control-Allow-Origin', origin), ('Vary', 'Origin'),
                ('Access-Control-Allow-Methods', 'POST'),
                ('Access-Control-Allow-Headers', cors_allow_header_value)])
        if expected_staging_token is not None:
            supplied_token = (environ.get('HTTP_X_STAGING_TOKEN') or '').strip()
            if not hmac.compare_digest(supplied_token, expected_staging_token):
                return reject('staging_auth_required', 401)
        if route == ('POST', '/api/query'):
            if not inference_slot.acquire(blocking=False):
                return reject('busy', 429, 1)
            downstream = dict(environ)
            downstream.pop('HTTP_ORIGIN', None)
            downstream.pop('HTTP_SEC_FETCH_SITE', None)
            downstream.pop('HTTP_X_STAGING_TOKEN', None)
            downstream['REMOTE_ADDR'] = client
            downstream['wsgi.url_scheme'] = 'https'

            def cors_start(status, headers, exc_info=None):
                if supplied_origin:
                    headers = [*headers, ('Access-Control-Allow-Origin', origin), ('Vary', 'Origin'),
                               ('Access-Control-Expose-Headers', 'Retry-After')]
                return start_response(status, headers, exc_info)

            try:
                validate_fn = getattr(app, 'validate_query_request', None)
                zero_cost_fn = getattr(app, 'try_zero_cost_query', None)
                raw_body = None
                if callable(validate_fn):
                    orig_stream = downstream.get('wsgi.input')
                    orig_pos = orig_stream.tell() if (orig_stream is not None and getattr(orig_stream, 'seekable', lambda: False)()) else None
                    captured_start = []
                    raw_body, _payload, err_resp = validate_fn(
                        downstream,
                        lambda status, headers, exc_info=None: captured_start.append((status, headers, exc_info)),
                    )
                    if orig_pos is not None:
                        orig_stream.seek(orig_pos)
                    if err_resp is not None:
                        inv_delay = invalid_limiter.check_delay(client)
                        if inv_delay is not None:
                            return reject('client_rate', 429, inv_delay)
                        invalid_limiter.record(client)
                        if captured_start:
                            s_status, s_headers, s_exc = captured_start[0]
                            cors_start(s_status, s_headers, s_exc)
                        return err_resp
                    downstream['wsgi.input'] = BytesIO(raw_body)
                    downstream['CONTENT_LENGTH'] = str(len(raw_body))
                if callable(zero_cost_fn):
                    if raw_body is None:
                        ctype = environ.get('CONTENT_TYPE', '').split(';', 1)[0].lower()
                        clen_raw = environ.get('CONTENT_LENGTH')
                        try:
                            clen = int(clen_raw) if clen_raw else 0
                        except ValueError:
                            clen = -1
                        if ctype == 'application/json' and 0 < clen <= 16 * 1024:
                            try:
                                raw_body = _read(downstream, 16 * 1024)
                            except WebError:
                                raw_body = None
                    if raw_body is not None:
                        fast_delay = fast_limiter.check_delay(client)
                        if fast_delay is not None:
                            return reject('client_rate', 429, fast_delay)
                        downstream['wsgi.input'] = BytesIO(raw_body)
                        downstream['CONTENT_LENGTH'] = str(len(raw_body))
                        fast_result = zero_cost_fn(downstream, cors_start, body_bytes=raw_body)
                        if fast_result is not None:
                            fast_limiter.record(client)
                            return fast_result
                        downstream['wsgi.input'] = BytesIO(raw_body)
                        downstream['CONTENT_LENGTH'] = str(len(raw_body))
                try:
                    admission.reserve(client)
                except AdmissionDenied as error:
                    return reject(error.reason, 429, error.retry_after)
                except (OSError, sqlite3.Error, QuotaStoreUnavailable, ValueError):
                    return reject('admission_unavailable', 503, 60)
                return app(downstream, cors_start)
            finally:
                inference_slot.release()

        downstream = dict(environ)
        # Origin has been compared to the configured frontend, not request Host.
        downstream.pop('HTTP_ORIGIN', None)
        downstream.pop('HTTP_SEC_FETCH_SITE', None)
        downstream.pop('HTTP_X_STAGING_TOKEN', None)
        downstream['REMOTE_ADDR'] = client
        downstream['wsgi.url_scheme'] = 'https'

        def cors_start(status, headers, exc_info=None):
            if supplied_origin:
                headers = [*headers, ('Access-Control-Allow-Origin', origin), ('Vary', 'Origin'),
                           ('Access-Control-Expose-Headers', 'Retry-After')]
            return start_response(status, headers, exc_info)

        return app(downstream, cors_start)

    return dispatch
