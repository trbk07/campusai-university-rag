"""Safe provider feedback with local fixtures, never provider requests."""
from io import BytesIO
import json
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from wsgiref.util import setup_testing_defaults

import pytest

from campusai.deployment.uet_admission import DurableQueryAdmission
from campusai.deployment.uet_ingress import public_uet_ingress
from campusai.llm.client import (LLMAuthenticationError, LLMProviderError,
                                LLMRateLimitError)
from campusai.uet_web import make_uet_wsgi_app


def failure(cause=None, *, rate=False, authentication=False, delay=None, code=None):
    kind = LLMAuthenticationError if authentication else LLMRateLimitError if rate else LLMProviderError
    error = kind('private provider message and credential')
    error.__cause__ = cause
    if delay is not None:
        error.retry_after_seconds = delay
    if code:
        error.provider_error_code = code
    return error


def application(monkeypatch, error):
    def fail(*args, **kwargs):
        raise error
    monkeypatch.setattr('campusai.uet_web.answer_uet', fail)
    index = SimpleNamespace(items=[dict(metadata=dict(admission_year=2032,
        status='official', topic='methods'))], manifest=dict(corpus_id='provider-feedback-fixture'))
    return make_uet_wsgi_app(index, index, object())


def request(app, *, public=False):
    body = json.dumps(dict(question='Controlled operational fixture')).encode()
    env = {}
    setup_testing_defaults(env)
    env.update(REQUEST_METHOD='POST', PATH_INFO='/api/query', CONTENT_TYPE='application/json',
               CONTENT_LENGTH=str(len(body)), **{'wsgi.input': BytesIO(body)})
    if public:
        env.update(REMOTE_ADDR='127.0.0.1', HTTP_HOST='api.example.test',
                   HTTP_X_FORWARDED_FOR='192.0.2.1', HTTP_X_FORWARDED_PROTO='https',
                   HTTP_ORIGIN='https://ui.example.test')
    result = {}
    def start(status, headers, exc_info=None):
        result.update(status=int(status.split()[0]), headers=dict(headers))
    result['raw'] = b''.join(app(env, start))
    result['body'] = json.loads(result['raw'])
    return result


@pytest.mark.parametrize('error,status,legacy,code,delay', [
    (failure(HTTPError('https://provider.invalid/?credential=private', 503, 'private',
                       {'Retry-After': '37'}, BytesIO(b'private upstream body'))),
     503, 'provider_unavailable', 'provider_overloaded', 37),
    (failure(URLError(TimeoutError('private timeout'))),
     503, 'provider_unavailable', 'provider_timeout', None),
    (failure(HTTPError('https://provider.invalid', 500, 'private', {}, None)),
     503, 'provider_unavailable', 'provider_unavailable', None),
    (failure(authentication=True),
     503, 'provider_unavailable', 'provider_authentication_failed', None),
    (failure(rate=True, delay=300.2),
     429, 'provider_rate_limit', 'provider_rate_limited', 301),
    (failure(rate=True, delay=2, code='provider_busy'),
     429, 'provider_rate_limit', 'provider_busy', 2),
])
def test_provider_reason_and_actual_retry_delay_survive_without_private_details(
        monkeypatch, error, status, legacy, code, delay):
    result = request(application(monkeypatch, error))
    assert result['status'] == status
    assert result['body']['error'] == legacy
    assert result['body']['error_code'] == code
    assert result['body'].get('retry_after_seconds') == delay
    assert result['headers'].get('Retry-After') == (str(delay) if delay else None)
    assert b'private' not in result['raw'] and b'credential' not in result['raw']
    assert 'request_id' in result['body']


@pytest.mark.parametrize('delay', [0, -1, float('inf'), float('nan'), 'private'])
def test_invalid_provider_delay_uses_existing_rate_limit_fallback(monkeypatch, delay):
    result = request(application(monkeypatch, failure(rate=True, delay=delay)))
    assert result['headers']['Retry-After'] == '60'
    assert 'retry_after_seconds' not in result['body']
    assert result['body']['error_code'] == 'provider_rate_limited'


def test_overload_hint_crosses_exact_cors_without_refunding_admission(monkeypatch, tmp_path):
    app = application(monkeypatch, failure(delay=23, code='provider_overloaded'))
    ingress = public_uet_ingress(app, DurableQueryAdmission(tmp_path, daily_limit=1),
        host='api.example.test', origin='https://ui.example.test', trusted_proxy='127.0.0.1')
    result = request(ingress, public=True)
    assert result['status'] == 503
    assert result['body']['error_code'] == 'provider_overloaded'
    assert result['headers']['Retry-After'] == '23'
    assert result['headers']['Access-Control-Allow-Origin'] == 'https://ui.example.test'
    assert result['headers']['Access-Control-Expose-Headers'] == 'Retry-After'
    assert request(ingress, public=True)['status'] == 429
