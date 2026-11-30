"""Explicit HTTPS ingress for the UET app, behind a trusted TLS proxy.

Supports both a single loopback/local TLS proxy (single IP in X-Forwarded-For)
and managed PaaS reverse proxies (verified private/CGNAT proxy CIDRs, right-to-left
trusted proxy hop counting or edge-overwritten client IP header, and optional
staging access token enforcement).
"""
import hmac
from ipaddress import ip_address, ip_network
import sqlite3
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from campusai.http_transport import _json_response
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
            try:
                admission.reserve(client)
            except AdmissionDenied as error:
                inference_slot.release()
                return reject(error.reason, 429, error.retry_after)
            except (OSError, sqlite3.Error, QuotaStoreUnavailable, ValueError):
                inference_slot.release()
                return reject('admission_unavailable', 503, 60)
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

        try:
            return app(downstream, cors_start)
        finally:
            if route == ('POST', '/api/query'):
                inference_slot.release()

    return dispatch
