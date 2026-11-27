import io
import json
from urllib.error import HTTPError, URLError

import pytest

from test_local_acceptance import project_client, project_request
from campusai.llm import client as provider
from campusai.request_timings import capture_request


@pytest.mark.parametrize('wrapped',[False,True])
def test_opted_in_timeout_moves_once_to_another_project_and_keeps_accounting(tmp_path,monkeypatch,wrapped):
    client=project_client(tmp_path)
    client.project_timeout_failover=True
    calls=[]
    def transport(request,timeout):
        calls.append((dict(request.header_items())['X-goog-api-key'],timeout))
        if len(calls)==1:
            error=TimeoutError('socket read timed out')
            raise URLError(error) if wrapped else error
        return io.BytesIO(json.dumps({'ok':True,'usageMetadata':{'promptTokenCount':1,'totalTokenCount':2}}).encode())
    monkeypatch.setattr(provider.urllib.request,'urlopen',transport)
    try:
        with capture_request() as trace:
            assert client._send(project_request(client))['ok']
        assert calls==[('unit-secret-1',60),('unit-secret-2',60)]
        assert trace['stage_calls']['provider_inference']==2
        assert trace['stage_calls']['provider_inference_success']==1
        assert trace['stage_calls']['provider_inference_failure.provider_timeout']==1
        import sqlite3
        with sqlite3.connect(tmp_path/'quota.sqlite3') as db:
            assert db.execute('SELECT COUNT(*) FROM quota_attempts').fetchone()[0]==2
            assert db.execute('SELECT MAX(lease_until) FROM quota_attempts').fetchone()[0]==0
        assert 'unit-secret' not in str(trace)
    finally:client.close()


@pytest.mark.parametrize('failure',['dns','auth','retry_after','partial','cancelled'])
def test_timeout_opt_in_does_not_restart_other_or_partly_consumed_requests(tmp_path,monkeypatch,failure):
    from campusai.llm.streaming import StreamCapture
    client=project_client(tmp_path);client.project_timeout_failover=True
    stream=StreamCapture() if failure in {'partial','cancelled'} else None
    calls=[]
    def transport(request,timeout):
        calls.append(1)
        if failure=='dns':raise URLError('name resolution failed')
        if failure=='auth':raise HTTPError(request.full_url,401,'unit',{},io.BytesIO(b'{}'))
        if failure=='retry_after':raise HTTPError(request.full_url,503,'unit',{'Retry-After':'120'},io.BytesIO(b'{}'))
        if failure=='partial':stream.text('partial unvalidated draft')
        if failure=='cancelled':stream.cancelled=lambda:True
        raise TimeoutError('socket read timed out')
    monkeypatch.setattr(provider.urllib.request,'urlopen',transport)
    try:
        with pytest.raises(provider.LLMError):client._send(project_request(client),stream=stream)
        assert len(calls)==1
    finally:client.close()


@pytest.mark.parametrize('overload',[False,True])
def test_timeout_recovery_window_starts_at_failure_and_stops_after_second_long_timeout(tmp_path,monkeypatch,overload):
    client=project_client(tmp_path);client.project_timeout_failover=True
    client.project_overload_failover=overload
    clock=[0.];calls=[]
    monkeypatch.setattr(provider.time,'monotonic',lambda:clock[0])
    def transport(*args,**kwargs):
        calls.append(1);clock[0]+=60
        raise TimeoutError('socket read timed out')
    monkeypatch.setattr(provider.urllib.request,'urlopen',transport)
    try:
        with pytest.raises(provider.LLMProviderError):client._send(project_request(client))
        assert len(calls)==2
    finally:client.close()


def test_timeout_recovery_never_retries_an_admission_deadline(tmp_path,monkeypatch):
    client=project_client(tmp_path);client.project_timeout_failover=True
    clock=[0.];calls=[];reservations=[]
    monkeypatch.setattr(provider.time,'monotonic',lambda:clock[0])
    original=client.quota_governor.reserve
    def reserve(*args,**kwargs):
        reservations.append(1)
        if len(reservations)==2:clock[0]+=11
        return original(*args,**kwargs)
    def transport(request,timeout):
        calls.append(1);raise TimeoutError('socket read timed out')
    monkeypatch.setattr(client.quota_governor,'reserve',reserve)
    monkeypatch.setattr(provider.urllib.request,'urlopen',transport)
    try:
        with pytest.raises(provider.LLMProviderError):client._send(project_request(client))
        assert len(calls)==1 and len(reservations)==2
    finally:client.close()


def test_current_free_profile_explicitly_enables_timeout_project_recovery(tmp_path):
    from campusai.llm.factory import create_llm
    keys={name:'unit-secret-'+str(i) for i,name in enumerate(['GEMINI_API_KEY','GEMINI_API_KEY_2',
        'GEMINI_API_KEY_3','GEMINI_API_KEY_4','GEMINI_API_KEY_5','GEMINI_API_KEY_6'])}
    client=create_llm('configs/free_multi_project.yaml',keys,state_root=tmp_path)
    try:assert client.project_timeout_failover is True
    finally:client.close()


@pytest.mark.parametrize('value',[True,1,None,'true'])
def test_timeout_recovery_requires_an_explicit_boolean_and_project_router(value):
    with pytest.raises(ValueError):
        provider.GeminiClient('unit',model='gemini-unit',max_retries=0,project_timeout_failover=value)
