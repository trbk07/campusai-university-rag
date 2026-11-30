"""Explicit HTTPS ingress for the UET app, behind one trusted TLS proxy.

The proxy MUST overwrite X-Forwarded-For with a single remote address and
X-Forwarded-Proto with its own scheme. It must never append caller headers.
No public socket or provider entitlement is provisioned by this middleware.
"""
from ipaddress import ip_address
import sqlite3
from threading import BoundedSemaphore
from urllib.parse import urlsplit

from campusai.http_transport import _json_response
from campusai.llm.quota_store import QuotaStoreUnavailable
from .uet_admission import AdmissionDenied


def public_uet_ingress(app, admission, *, host, origin, trusted_proxy):
    url = urlsplit(origin)
    if (url.scheme != 'https' or not url.hostname or url.username or url.password
            or url.path or url.query or url.fragment or url.netloc != url.netloc.lower()
            or not host or urlsplit('https://' + host).netloc != host
            or any(c in host for c in '/?#@\\') or host != host.lower()):
        raise ValueError('exact_public_host_and_https_origin_required')
    proxy = ip_address(trusted_proxy)
    inference_slot = BoundedSemaphore(1)

    def dispatch(environ, start_response):
        def reject(error, status, delay=None):
            extra = [('Retry-After', str(delay))] if delay else []
            if environ.get('HTTP_ORIGIN') == origin:
                extra += [('Access-Control-Allow-Origin', origin), ('Vary', 'Origin'),
                          ('Access-Control-Expose-Headers', 'Retry-After')]
            return _json_response({'error': error}, start_response, status, extra=extra)

        route = environ.get('REQUEST_METHOD'), environ.get('PATH_INFO')
        # Container liveness remains private and cannot consume inference quota.
        if (route in {('GET', '/health'), ('GET', '/ready')}
                and environ.get('HTTP_HOST') in {'localhost:8000', '127.0.0.1:8000'}
                and environ.get('REMOTE_ADDR') in {'127.0.0.1', '::1'}):
            return app(environ, start_response)
        try:
            if ip_address(environ.get('REMOTE_ADDR', '')) != proxy:
                return reject('untrusted_ingress', 403)
            client = str(ip_address(environ.get('HTTP_X_FORWARDED_FOR', '')))
        except ValueError:
            return reject('invalid_ingress', 403)
        if (environ.get('HTTP_HOST') != host
                or environ.get('HTTP_X_FORWARDED_PROTO') != 'https'):
            return reject('https_ingress_required', 403)
        supplied_origin = environ.get('HTTP_ORIGIN')
        if supplied_origin and supplied_origin != origin:
            return reject('cross_origin_denied', 403)
        if route == ('OPTIONS', '/api/query'):
            requested = environ.get('HTTP_ACCESS_CONTROL_REQUEST_HEADERS', '').lower().split(',')
            if (supplied_origin != origin
                    or environ.get('HTTP_ACCESS_CONTROL_REQUEST_METHOD') != 'POST'
                    or any(h.strip() not in {'content-type', ''} for h in requested)):
                return reject('cross_origin_denied', 403)
            return _json_response({}, start_response, 200, extra=[
                ('Access-Control-Allow-Origin', origin), ('Vary', 'Origin'),
                ('Access-Control-Allow-Methods', 'POST'),
                ('Access-Control-Allow-Headers', 'Content-Type')])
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
