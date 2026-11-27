"""Native HTTP upload/indexing and trusted-scope probes, without question calls.

This is ingestion/transport evidence, not independent holdout scoring. The
ephemeral bearer middleware belongs to the harness; it does not prove that a
public production deployment has an identity/ownership layer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import threading
import time
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen

from .trace_three_school_run import runtime_hashes, save


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    root=Path.cwd().resolve();out=args.output.resolve()
    if not out.is_relative_to(root):raise ValueError('output_outside_workspace')
    out.mkdir(parents=True,exist_ok=False)
    sources=json.loads(args.sources.read_text(encoding='utf-8'))
    prepared=[]
    for row in sources:
        pdf=args.sources.parent/'sources'/row['name']
        if hashlib.sha256(pdf.read_bytes()).hexdigest()!=row['sha256']:
            raise ValueError('source_hash_mismatch')
        prepared.append((row,pdf))
    if len(prepared)!=2:raise ValueError('audit_requires_two_distinct_owners')
    from ..operations.local import configure_local
    from ..operations.local_state import configure_cpu_budget
    profile=configure_local();configure_cpu_budget(os.environ)
    runtime=out/'runtime';store=runtime/'store';index=runtime/'index'
    store.mkdir(parents=True);index.mkdir()
    os.environ.update(CAMPUSAI_STORE_DIR=str(store),CAMPUSAI_INDEX_DIR=str(index),
                      CAMPUSAI_JOB_DB=str(runtime/'jobs.sqlite3'))
    frozen=runtime_hashes(root)
    save(out/'manifest.json',dict(kind='NATIVE_INGESTION_AND_SCOPE_CONTRACT_NOT_BLIND_HOLDOUT',
         source_config_sha256=frozen,source_manifest=sources,model=profile['model'],provider=profile['provider'],
         fresh_store=True,question_requests=0,production_identity_layer_tested=False,
         scope='Harness supplies trusted identity; real app enforces source authorization.'))
    from ..operations.serve import build_application
    from campusai.web import make_wsgi_app
    from campusai.deployment.local_server import make_local_server
    print('Initializing the real application on an empty isolated store.',flush=True)
    app=build_application();wsgi=make_wsgi_app(app)
    admin=secrets.token_hex(32)
    tokens={secrets.token_hex(32):frozenset([row['sha256']]) for row,_ in prepared}
    owners=list(tokens)
    def authenticated(environ,start_response):
        token=environ.get('HTTP_AUTHORIZATION','').removeprefix('Bearer ')
        if token!=admin and token not in tokens:
            body=b'{"ok":false,"error_code":"audit_authentication_required"}'
            start_response('401 Unauthorized',[('Content-Type','application/json'),('Content-Length',str(len(body)))])
            return [body]
        if token in tokens:environ['campusai.authorized_doc_ids']=tokens[token]
        return wsgi(environ,start_response)
    server=make_local_server('127.0.0.1',0,authenticated)
    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
    base=f'http://127.0.0.1:{server.server_port}'
    observations=[]
    def request(path,*,token=admin,data=None,headers=None,method=None):
        if path.startswith('/api/query'):raise ValueError('question_calls_forbidden_in_upload_audit')
        if runtime_hashes(root)!=frozen:raise ValueError('candidate_changed_during_audit')
        supplied={'Authorization':'Bearer '+token,**(headers or {})}
        started=time.perf_counter();req=Request(base+path,data=data,headers=supplied,method=method)
        try:response=urlopen(req,timeout=120)
        except HTTPError as error:response=error
        with response:
            status=response.status;body=response.read();mime=response.headers.get('Content-Type','')
        payload=json.loads(body) if 'application/json' in mime else None
        record=dict(path=path,method=req.get_method(),status=status,seconds=time.perf_counter()-started,
                    bytes=len(body),response=payload)
        observations.append(record)
        save(out/'http_observations.json',observations)
        return status,payload,body
    jobs=[];probes=[]
    try:
        status,value,_=request('/api/documents')
        assert status==200 and value['documents']==[]
        for row,pdf in prepared:
            status,value,_=request('/api/documents/upload',data=pdf.read_bytes(),
                 headers={'Content-Type':'application/pdf','X-Filename':quote(pdf.name)})
            if status!=202:raise ValueError('native_upload_not_accepted')
            jobs.append((row,value['job']['job_id']))
            print('Accepted upload:',pdf.name,flush=True)
        deadline=time.monotonic()+1200;last={}
        while time.monotonic()<deadline:
            terminal=True
            for row,ident in jobs:
                status,value,_=request('/api/jobs/'+ident)
                if status!=200:raise ValueError('job_observation_failed')
                job=value['job'];state=(job['state'],job.get('stage'),job.get('progress'))
                if last.get(ident)!=state:
                    print(row['name'],state,flush=True);last[ident]=state
                terminal &= job['state'] in {'succeeded','failed','cancelled'}
            if terminal:break
            time.sleep(3)
        else:raise TimeoutError('native_ingestion_audit_deadline')
        status,value,_=request('/api/documents')
        documents={d['doc_id']:d for d in value['documents']}
        save(out/'documents.json',value)
        for n,(row,pdf) in enumerate(prepared):
            doc=row['sha256'];other=prepared[1-n][0]['sha256'];token=owners[n]
            status,visible,_=request('/api/documents',token=token)
            probes.append(dict(owner=n,probe='scoped_listing',passed=status==200 and {d['doc_id'] for d in visible['documents']}=={doc}))
            status,_,body=request('/api/documents/'+doc+'/file',token=token)
            probes.append(dict(owner=n,probe='own_original_pdf',passed=status==200 and hashlib.sha256(body).hexdigest()==doc))
            for suffix in ['', '/file','/thumbnail']:
                status,_,_=request('/api/documents/'+other+suffix,token=token,
                                   headers={'X-Authorized-Doc-Ids':other,'X-User-ID':str(1-n)})
                probes.append(dict(owner=n,probe='deny_other'+suffix,passed=status==404))
            status,_,_=request('/api/jobs/'+jobs[1-n][1],token=token)
            probes.append(dict(owner=n,probe='deny_other_job',passed=status==404))
        status,_,_=request('/api/documents',token='invalid')
        probes.append(dict(probe='invalid_bearer_rejected',passed=status==401))
        for row,_ in prepared:
            document=documents.get(row['sha256'],{})
            probes.append(dict(probe='indexed_ready',doc_id=row['sha256'],passed=document.get('ready') is True))
        save(out/'probes.json',probes)
        save(out/'result.json',dict(probes=len(probes),passed=sum(p['passed'] for p in probes),
             question_requests=0,independent_holdout_scored=False,production_identity_layer_tested=False,
             scope_contract_only=True,source_config_unchanged=runtime_hashes(root)==frozen))
        print('Audit probes:',sum(p['passed'] for p in probes),'/',len(probes),flush=True)
    finally:
        server.shutdown();server.server_close();app.close()


if __name__=='__main__':main()
