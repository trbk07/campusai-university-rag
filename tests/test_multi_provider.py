import json
from contextlib import nullcontext
import pytest
from unittest.mock import Mock
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from campusai.llm.client import LLMProviderError,LLMRateLimitError,LLMResponse,LLMResponseError
from campusai.llm.factory import create_llm


@pytest.fixture
def configured(tmp_path):
    config=tmp_path/'llm.json'
    config.write_text(json.dumps({'llm':{'provider':'gemini','model':'gemini-3.5-flash-lite',
        'api_key_env':'GEMINI_API_KEY','timeout_seconds':3,'max_retries':0,
        'cache_path':':memory:','generation_config':{'maxOutputTokens':1536}}}))
    return config, {'GEMINI_API_KEY':'fake-google-secret','GROQ_API_KEY':'fake-groq-secret',
                    'OPENROUTER_API_KEY':'fake-router-secret'}


def test_factory_auto_enables_router_when_optional_provider_keys_are_added(configured,tmp_path):
    config,env=configured
    client=create_llm(config,environ=env,state_root=tmp_path)
    try:
        assert client.provider=='multi-provider'
        assert set(client.providers)=={'gemini','groq','openrouter'}
    finally:
        client.close()


@pytest.fixture
def router(configured,tmp_path):
    config,env=configured
    value=create_llm(config,environ=env,state_root=tmp_path)
    yield value
    value.close()


def wire(router,monkeypatch,failures=()):
    calls=[]
    for name,client in router.providers.items():
        def send(*args,_name=name,**kwargs):
            calls.append(_name)
            if _name in failures:
                raise failures[_name]
            return {'answer':_name}
        monkeypatch.setattr(client,'generate_json',send)
    if 'groq' in router.providers:
        monkeypatch.setattr(router.groq_quality,'generate_json',router.providers['groq'].generate_json)
    return calls


def test_quick_text_prefers_groq_and_cache_deduplicates(router,monkeypatch):
    calls=wire(router,monkeypatch)
    assert router.generate_json('Hello JSON')['answer']=='groq'
    assert router.generate_json('Hello JSON')['answer']=='groq'
    assert calls==['groq']


def test_complex_text_prefers_gemini_without_optional_network(router,monkeypatch):
    calls=wire(router,monkeypatch)
    assert router.generate_json('Please calculate the exception')['answer']=='gemini'
    assert calls==['gemini']


@pytest.mark.parametrize('kind',['429','timeout','503','auth','malformed'])
def test_failover_is_sequential_bounded_and_opens_durable_cooldown(router,monkeypatch,kind):
    if kind=='429':
        error=LLMRateLimitError('fake-groq-secret')
        error.__cause__=HTTPError('https://api.groq.com',429,'limited',{'Retry-After':'80'},None)
    elif kind=='timeout':
        error=LLMProviderError('timeout');error.__cause__=TimeoutError()
    elif kind=='503':
        error=LLMProviderError('down');error.__cause__=HTTPError('https://api.groq.com',503,'down',{},None)
    elif kind=='auth':error=__import__('campusai.llm.client',fromlist=['']).LLMAuthenticationError('private')
    else:error=LLMResponseError('bad JSON')
    calls=wire(router,monkeypatch,{'groq':error})
    assert router.generate_json('Hello JSON')['answer']=='gemini'
    assert calls==['groq','gemini']
    assert router.circuits['groq'].remaining_seconds()>=29
    assert router.generate_json('Another JSON')['answer']=='gemini'
    assert calls==['groq','gemini','gemini']


def test_all_failed_providers_never_leak_raw_error_or_secret(router,monkeypatch):
    error=LLMProviderError('fake-groq-secret')
    calls=wire(router,monkeypatch,{name:error for name in router.providers})
    with pytest.raises(LLMProviderError) as caught:router.generate_json('Hello JSON')
    assert calls==['groq','gemini','openrouter']
    assert 'secret' not in str(caught.value)


def test_pdf_capability_never_falls_back_to_text_only_protocol(router,monkeypatch):
    calls=wire(router,monkeypatch,{'gemini':LLMProviderError('down')})
    with pytest.raises(LLMProviderError):router.generate_json('Read',pdf_documents=[{'data':'not read by mock'}])
    assert calls==['gemini']


def test_multithread_duplicate_requests_use_one_provider_call(router,monkeypatch):
    calls=wire(router,monkeypatch)
    with ThreadPoolExecutor(max_workers=6) as pool:
        answers=list(pool.map(lambda _:router.generate_json('Same JSON'),range(6)))
    assert len(answers)==6 and calls==['groq']


def test_openrouter_wire_is_exact_free_model_and_zero_price(router):
    client=router.providers['openrouter']
    body=client.prepare_json_request('JSON',{})
    assert body['model'].endswith(':free')
    assert set(body['provider']['max_price'].values())=={0}
    with pytest.raises(LLMProviderError):client.prepare_request('Hi',model='paid/model')
    with pytest.raises(LLMProviderError):client.prepare_request('Hi',provider={'max_price':{'prompt':1}})


def test_groq_models_share_one_account_budget_even_if_keys_change(router,configured,tmp_path):
    a=router.providers['groq'];b=router.groq_quality
    reservation=a.governor.reserve(100,0,lease_seconds=20)
    a.governor.finish(reservation)
    assert b.governor.snapshot()['reserved_attempts_today']==1
    config,env=configured
    env['GROQ_API_KEY']='changed-key-same-org'
    other=create_llm(config,environ=env,state_root=tmp_path)
    try:assert other.providers['groq'].governor.snapshot()['reserved_attempts_today']==1
    finally:other.close()


def test_groq_exhausted_response_headers_skip_until_reset(router,monkeypatch):
    router.providers['groq'].observe_headers({'x-ratelimit-remaining-tokens':'0','x-ratelimit-reset-tokens':'2m30s'})
    calls=wire(router,monkeypatch)
    assert router.generate_json('Hello JSON')['answer']=='gemini'
    assert calls==['gemini']


def test_local_token_budget_does_not_truncate_evidence(router,monkeypatch):
    prompt='a'*9000
    error=LLMProviderError('down')
    calls=wire(router,monkeypatch,{'gemini':error})
    assert router.generate_json(prompt)['answer']=='openrouter'
    assert calls==['gemini','openrouter']


def test_opt_out_preserves_old_gemini_client(configured,tmp_path):
    config,env=configured
    env['CAMPUSAI_MULTI_PROVIDER']='false'
    client=create_llm(config,environ=env,state_root=tmp_path)
    try:assert client.provider=='gemini'
    finally:client.close()


def test_provider_switch_stream_permission_is_explicit(router,monkeypatch):
    from campusai.llm.streaming import capture_stream
    def bad(*a,**kw):
        from campusai.llm.streaming import current_stream
        current_stream().begin('groq',protocol='openai-sse')
        raise LLMProviderError('down')
    calls=wire(router,monkeypatch)
    monkeypatch.setattr(router.providers['groq'],'generate_json',bad)
    def good(*a,**kw):
        from campusai.llm.streaming import current_stream
        current_stream().begin('gemini',protocol='gemini-sse')
        return {'answer':'checked'}
    monkeypatch.setattr(router.gemini,'generate_json',good)
    with capture_stream() as stream:
        assert router.generate_json('Hello JSON')=={'answer':'checked'}
        assert len(stream.calls)==2


@pytest.mark.parametrize('provider',['groq','openrouter'])
@pytest.mark.parametrize('streaming',[False,True])
def test_real_adapter_builds_json_wire_and_records_token_usage(router,monkeypatch,provider,streaming):
    from campusai.llm import client as transport
    from campusai.llm.streaming import capture_stream
    def send(request,timeout,limiter,retries,**kwargs):
        body=json.loads(request.data)
        assert retries==0 and body['response_format']['type']=='json_object'
        assert request.get_header('Authorization').startswith('Bearer ')
        assert request.get_header('User-agent')=='CampusAI/0.1'
        assert request.get_header('Accept')==('text/event-stream' if streaming else 'application/json')
        assert bool(body.get('stream'))==streaming
        assert body['messages'][-1]['content']=='JSON please'
        kwargs['response_observer']({'x-ratelimit-remaining-tokens':'7500'})
        return {'choices':[{'message':{'content':'{"answer":"ok"}'}}],
                'usage':{'prompt_tokens':20,'completion_tokens':10,'total_tokens':30}}
    monkeypatch.setattr(transport,'_request_json',send)
    c=router.providers[provider]
    with capture_stream() if streaming else nullcontext():
        assert c.generate_json('JSON please')=={'answer':'ok'}
    assert c.usage()=={'promptTokenCount':20,'totalTokenCount':30}


def test_circuit_survives_client_restart(router,configured,tmp_path,monkeypatch):
    wire(router,monkeypatch,{'groq':LLMProviderError('down')})
    router.generate_json('JSON please')
    config,env=configured
    other=create_llm(config,environ=env,state_root=tmp_path)
    try:assert other.circuits['groq'].remaining_seconds()>0
    finally:other.close()


def test_cache_separates_schema_and_system_prompt(router,monkeypatch):
    calls=wire(router,monkeypatch)
    router.generate_json('JSON',schema={'type':'object'})
    router.generate_json('JSON',schema={'type':'object'},system_prompt='Different instructions')
    assert calls==['groq','gemini']


def test_request_that_cannot_fit_never_sends_groq_http(router,monkeypatch):
    calls=wire(router,monkeypatch,{'gemini':LLMProviderError('down')})
    router.generate_json('x'*12000)
    assert 'groq' not in calls


def test_cancelled_stream_never_falls_back_or_caches(router,monkeypatch):
    from campusai.llm.streaming import capture_stream,StreamCancelled
    calls=wire(router,monkeypatch)
    with capture_stream(cancelled=lambda:True):
        with pytest.raises(StreamCancelled):router.generate_json('JSON')
    assert calls==[]


def test_global_admission_is_shared_between_router_instances(router,configured,tmp_path):
    from campusai.llm.quota import QuotaExceeded
    lease=router.admission.reserve(0,0,lease_seconds=20)
    config,env=configured
    other=create_llm(config,environ=env,state_root=tmp_path)
    other.admission.max_wait_seconds=0
    try:
        with pytest.raises(QuotaExceeded):other.admission.reserve(0,0,lease_seconds=20)
    finally:
        router.admission.finish(lease)
        other.close()
