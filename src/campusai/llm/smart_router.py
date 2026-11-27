import hashlib
import json
from pathlib import Path
import re
import threading
import time
import unicodedata
from urllib.error import HTTPError
from .cache import SQLiteLLMCache
from .client import LLMError,LLMProviderError,LLMAuthenticationError,LLMResponse,_single_flight,_retry_after_seconds
from .free_providers import FreeChatClient,GROQ_MODELS,OPENROUTER_MODEL
from .overload import OverloadCircuit,ProviderCoolingDown
from .quota import QuotaGovernor,QuotaPolicy,QuotaExceeded
from .streaming import current_stream


class SmartAIRouter:
    provider='multi-provider'
    endpoint='local://smart-ai-router/v1'
    response_format_mode='json_object'
    json_mode='native'

    def __init__(self,gemini,environ,state_root):
        self.gemini=gemini
        self.providers={'gemini':gemini}
        state=Path(state_root)/'data/operations/multi-provider.sqlite3'
        if environ.get('GROQ_API_KEY'):
            self.providers['groq']=FreeChatClient('groq',environ['GROQ_API_KEY'],GROQ_MODELS[0],state)
            self.groq_quality=FreeChatClient('groq',environ['GROQ_API_KEY'],GROQ_MODELS[1],state)
        if environ.get('OPENROUTER_API_KEY'):
            self.providers['openrouter']=FreeChatClient('openrouter',environ['OPENROUTER_API_KEY'],OPENROUTER_MODEL,state)
        self.circuits={name:OverloadCircuit(state,'smart:'+name,cooldown=30,maximum=300) for name in self.providers}
        self.admission=QuotaGovernor(state,'smart:all-providers:concurrency',QuotaPolicy(0,max_in_flight=1),max_wait_seconds=2)
        self.allow_pdf_scope=getattr(gemini,'allow_pdf_scope',False)
        self.generation_config=getattr(gemini,'generation_config',{})
        self.model='smart-v1:'+hashlib.sha256(json.dumps({k:v.model for k,v in self.providers.items()},sort_keys=True).encode()).hexdigest()[:20]
        self.cache=SQLiteLLMCache(':memory:')
        self._metadata={}
        self._lock=threading.Lock()
        self._cache_writes=0

    def __repr__(self):
        return f'SmartAIRouter(providers={tuple(self.providers)}, policy={self.model!r})'

    def prepare_request(self,prompt,**kwargs):
        return self.gemini.prepare_request(prompt,**kwargs)

    def prepare_json_request(self,prompt,schema=None,**kwargs):
        return self.gemini.prepare_json_request(prompt,schema,**kwargs)

    def _order(self,prompt,kwargs):
        if kwargs.get('pdf_documents') is not None or kwargs.get('contents') is not None:return ['gemini']
        complex_task=self._complex(prompt)
        order=['gemini','groq','openrouter'] if complex_task else ['groq','gemini','openrouter']
        def score(provider):
            priority=order.index(provider)*100
            client=self.providers.get(provider)
            if client is None:return priority+1000
            if provider!='gemini':
                snapshot=client.governor.snapshot()
                if not client.availability():return priority+500
                remaining=1-snapshot['reserved_attempts_today']/client.governor.policy.requests_per_day
                if remaining<.1:priority+=100
            if self.circuits[provider].remaining_seconds():priority+=500
            with self._lock:latency=self._metadata.get(provider,{}).get('latency_ema_ms',0)
            return priority+min(150,latency/200)
        return sorted(order,key=score)

    def _complex(self,prompt):
        question=prompt.partition('QUESTION:\n')[2].partition('\n\nEVIDENCE:')[0] or prompt
        text=''.join(c for c in unicodedata.normalize('NFD',question.lower()) if unicodedata.category(c)!='Mn')
        return len(prompt.encode('utf8'))>6000 or bool(re.search(r'\b(?:so sanh|tinh|suy luan|ngoai le|compare|calculate|reason|except)\b',text))

    def _cached(self,key,method):
        cached=self.cache.get(key)
        if cached is None or time.time()-cached.created_at>300:return None
        if method=='generate_json':return json.loads(cached.text)
        return LLMResponse(cached.text,cached.usage,cached.latency_ms,True)

    def _invoke(self,method,prompt,schema,kwargs):
        from ..rag.observation import emit
        key=hashlib.sha256(json.dumps([self.model,method,prompt,schema,kwargs],ensure_ascii=False,sort_keys=True,allow_nan=False).encode()).hexdigest()
        with _single_flight('smart:'+key):
            cached=self._cached(key,method)
            if cached is not None:
                emit('ai_router_cache',hit=True)
                return cached
            stream=current_stream()
            if stream is not None:stream.check()
            try:lease=self.admission.reserve(0,0,lease_seconds=200,check=stream.check if stream else None)
            except QuotaExceeded:
                failure=LLMProviderError('AI request queue is full')
                failure.provider_error_code='provider_busy';failure.retry_after_seconds=2
                raise failure from None
            failures=[]
            try:
                order=self._order(prompt,kwargs)
                for provider in order:
                    if provider not in self.providers:continue
                    client=self.providers[provider]
                    if provider=='groq' and self._complex(prompt):client=self.groq_quality
                    circuit=self.circuits[provider]
                    generation=None;reservation=None;started=time.perf_counter()
                    try:
                        if stream is not None:stream.check()
                        if provider!='gemini' and not client.availability():continue
                        generation=circuit.acquire(client.timeout)
                        if provider!='gemini':reservation=client.governor.reserve(client.budget(prompt,schema,kwargs),0,lease_seconds=client.timeout+5)
                        if stream is not None:stream.allow_provider_switch()
                        emit('ai_router_attempt',provider=provider,model=client.model)
                        result=client.generate_json(prompt,schema=schema,**kwargs) if method=='generate_json' else client.complete(prompt,**kwargs)
                        circuit.succeeded(generation)
                        elapsed=(time.perf_counter()-started)*1000
                        with self._lock:
                            old=self._metadata.get(provider,{})
                            self._metadata[provider]={'latency_ema_ms':elapsed if not old else .8*old['latency_ema_ms']+.2*elapsed,'last_success':time.time()}
                        self._cache_writes+=1
                        if self._cache_writes>=256:
                            self.cache.clear();self._cache_writes=0
                        if method=='generate_json':self.cache.put(key,json.dumps(result,ensure_ascii=False),{},elapsed)
                        else:self.cache.put(key,result.text,result.usage,result.latency_ms)
                        emit('ai_router_success',provider=provider,model=client.model,latency_ms=elapsed)
                        return result
                    except (QuotaExceeded,ProviderCoolingDown) as error:
                        if generation is not None:circuit.abandon(generation)
                        failures.append(('provider_rate_limited',getattr(error,'retry_after_seconds',None)))
                        emit('ai_router_skip',provider=provider,reason='local_quota_or_cooldown')
                    except LLMError as error:
                        cause=error.__cause__
                        status=cause.code if isinstance(cause,HTTPError) else None
                        retry=_retry_after_seconds(cause.headers.get('Retry-After')) if isinstance(cause,HTTPError) and cause.headers else None
                        rate=status==429 or getattr(error,'provider_error_code',None)=='provider_rate_limited'
                        if generation is not None:
                            circuit.failed(generation,overloaded=not rate,rate_limited=rate,retry_after=max(retry or 0,300 if isinstance(error,LLMAuthenticationError) or status in (400,402,404) else 0))
                        failures.append(('provider_rate_limited' if rate else 'provider_unavailable',retry))
                        emit('ai_router_failure',provider=provider,http_status=status,reason=failures[-1][0])
                    except BaseException:
                        if generation is not None:circuit.abandon(generation)
                        raise
                    finally:
                        if reservation is not None:client.governor.finish(reservation,client.usage())
                failure=LLMProviderError('No eligible free AI provider is available')
                failure.provider_error_code=failures[-1][0] if failures else 'provider_unavailable'
                failure.retry_after_seconds=max(1,min([value for _,value in failures if value] or [30]))
                raise failure from None
            finally:self.admission.finish(lease)

    def complete(self,prompt,**kwargs):return self._invoke('complete',prompt,None,kwargs)

    def generate(self,prompt,**kwargs):return self.complete(prompt,**kwargs)

    def generate_json(self,prompt,schema=None,**kwargs):return self._invoke('generate_json',prompt,schema,kwargs)

    def close(self):
        self.cache.close()
        for client in self.providers.values():client.close()
        if hasattr(self,'groq_quality'):self.groq_quality.close()
