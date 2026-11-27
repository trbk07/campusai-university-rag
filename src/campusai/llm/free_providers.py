import json
import re
import sqlite3
import threading
import time
from datetime import timezone
from pathlib import Path
from .client import OpenAICompatibleClient, LLMProviderError
from .quota import QuotaGovernor, QuotaPolicy

GROQ_MODELS=('openai/gpt-oss-20b','openai/gpt-oss-120b')
OPENROUTER_MODEL='nvidia/nemotron-3.5-super-vl:free'


class FreeChatClient(OpenAICompatibleClient):
    def __init__(self,provider,key,model,state_path):
        endpoint={'groq':'https://api.groq.com/openai/v1/chat/completions','openrouter':'https://openrouter.ai/api/v1/chat/completions'}[provider]
        if provider=='groq' and model not in GROQ_MODELS or provider=='openrouter' and model!=OPENROUTER_MODEL:
            raise ValueError('model is not in the verified free-provider catalog')
        super().__init__(endpoint,key,model,timeout=15,max_retries=0)
        self.provider=provider
        self.local=threading.local()
        self.state_path=Path(state_path)
        policy=QuotaPolicy(30,8000,1000,200000,1) if provider=='groq' else QuotaPolicy(20,None,50,None,1)
        self.governor=QuotaGovernor(state_path,f'{provider}:local-account:all-models',policy,max_wait_seconds=0)
        self.governor.timezone=timezone.utc
        with sqlite3.connect(state_path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS multi_provider_headers (scope TEXT PRIMARY KEY, payload TEXT)')

    def __repr__(self):
        return f'FreeChatClient(provider={self.provider!r}, model={self.model!r})'

    def prepare_request(self,prompt,**kwargs):
        options=dict(kwargs)
        forbidden={'model','messages','provider','models','plugins','tools','tool_choice','service_tier','endpoint','contents','pdf_documents'}
        if forbidden & options.keys():raise LLMProviderError('unsupported options for free text provider')
        generation=options.pop('generationConfig',{})
        if generation:
            if set(generation)-{'maxOutputTokens','temperature'}:raise LLMProviderError('generation options require Gemini')
            if 'maxOutputTokens' in generation:options['max_tokens']=generation['maxOutputTokens']
            if 'temperature' in generation:options['temperature']=generation['temperature']
        options.setdefault('max_tokens',1536)
        if type(options['max_tokens']) is not int or not 1<=options['max_tokens']<=4096:raise ValueError('invalid free provider output budget')
        if self.provider=='groq':options['reasoning_effort']='low' if self.model==GROQ_MODELS[0] else 'medium'
        else:options['provider']={'max_price':{'prompt':0,'completion':0,'request':0,'image':0},'require_parameters':True,'allow_fallbacks':True,'sort':'latency'}
        return super().prepare_request(prompt,**options)

    def complete(self,prompt,**kwargs):
        self.local.response=None
        result=super().complete(prompt,**kwargs)
        self.local.response=result
        return result

    def _structured_options(self,schema,kwargs):
        options=super()._structured_options(schema,kwargs)
        options.setdefault('response_format',{'type':'json_object'})
        return options

    def observe_headers(self,headers):
        if self.provider!='groq':return
        safe={}
        for name in ('requests','tokens'):
            try:value=int(headers.get('x-ratelimit-remaining-'+name))
            except (TypeError,ValueError):continue
            if 0<=value<=1_000_000_000:
                safe[name]=value
                reset=headers.get('x-ratelimit-reset-'+name,'')
                parts=re.findall(r'(\d+(?:\.\d+)?)(h|m|s)',reset)
                duration=sum(float(n)*{'h':3600,'m':60,'s':1}[unit] for n,unit in parts)
                if not parts:
                    try:duration=float(reset)
                    except (TypeError,ValueError):duration=86400 if name=='requests' else 60
                if 0<duration<=172800:safe[name+'_until']=time.time()+duration
        if not safe:return
        safe['observed_at']=time.time()
        with sqlite3.connect(self.state_path) as db:
            db.execute('INSERT OR REPLACE INTO multi_provider_headers VALUES (?,?)',(self.provider,json.dumps(safe)))

    def availability(self):
        snapshot=self.governor.snapshot()
        with sqlite3.connect(self.state_path) as db:
            row=db.execute('SELECT payload FROM multi_provider_headers WHERE scope=?',(self.provider,)).fetchone()
        if row:
            observed=json.loads(row[0])
            if any(observed.get(name)==0 and observed.get(name+'_until',0)>time.time() for name in ('requests','tokens')):return False
        return snapshot['reserved_attempts_today']<self.governor.policy.requests_per_day

    def budget(self,prompt,schema,kwargs):
        payload=self.prepare_json_request(prompt,schema,**kwargs) if schema is not None else self.prepare_request(prompt,**kwargs)
        return len(json.dumps(payload,ensure_ascii=False).encode('utf8'))+256+payload.get('max_tokens',1536)

    def usage(self):
        response=getattr(self.local,'response',None)
        value=response.usage if response else {}
        return {'promptTokenCount':value.get('prompt_tokens'),'totalTokenCount':value.get('total_tokens')}
