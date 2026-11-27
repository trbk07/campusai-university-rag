import argparse
from dataclasses import asdict
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import threading
import time

from scripts.evaluation.assemble_bank import read_rows
from scripts.release.browser_question_locks import check_new_questions
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal
from scripts.release.native_journal import question_digest
from scripts.release.trace_three_school_run import relocate_sources,save,sha


def validate_questions(rows,sources):
    if not rows:raise ValueError('empty_question_bank')
    ids=set();sessions={};closed=set();previous=None
    for row in rows:
        if set(row)!={'id','conversation_id','turn','question','selected_sources'}:
            raise ValueError('question_fields_not_inference_safe')
        if any(not isinstance(row[k],str) or not row[k].strip() for k in ('id','conversation_id','question')):
            raise ValueError('question_identity_or_text_missing')
        if row['id'] in ids:raise ValueError('duplicate_question_id')
        ids.add(row['id'])
        if row['selected_sources']!=sources:raise ValueError('question_source_scope_changed')
        identity=row['conversation_id']
        if identity!=previous:
            if identity in closed:raise ValueError('interleaved_conversations')
            if previous is not None:closed.add(previous)
        sessions.setdefault(identity,[]).append(row['turn']);previous=identity
    if any(any(type(n) is not int for n in turns) or turns!=list(range(1,len(turns)+1))
           for turns in sessions.values()):raise ValueError('conversation_turns_invalid')


def verify_pin(root,pin):
    if not pin.get('files_sha256'):raise ValueError('production_pin_missing')
    if any(sha(root/name)!=digest for name,digest in pin['files_sha256'].items()):
        raise ValueError('production_changed_since_baseline_freeze')


def select_sources(browser,doc_ids):
    available=browser.evaluate('[...document.querySelectorAll("#document-list input[data-select]")].map(e=>e.dataset.select)')
    if sorted(available)!=sorted(doc_ids):raise ValueError('isolated_library_contains_wrong_sources')
    for identity in available:
        browser.evaluate('(()=>{let e=[...document.querySelectorAll("#document-list input[data-select]")].find(e=>e.dataset.select==='+json.dumps(identity)+');if(e.checked!==true)e.click();})()')
    selected=browser.evaluate('[...document.querySelectorAll("#document-list input[data-select]")].filter(e=>e.checked).map(e=>e.dataset.select)')
    if sorted(selected)!=sorted(doc_ids):raise ValueError('selected_source_scope_not_ready')


def validate_repeat(authorization,questions,pin_path):
    if (authorization.get('kind')!='EXPLICIT_OWNER_SINGLE_QUESTION_REPEAT'
        or authorization.get('maximum_additional_attempts')!=1 or len(questions)!=1
        or authorization.get('allowed_question_digest')!=question_digest(questions[0]['question'])
        or authorization.get('candidate_pin_sha256')!=sha(pin_path)):
        raise ValueError('single_question_repeat_authorization_mismatch')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--questions',type=Path,required=True)
    parser.add_argument('--source-manifest',type=Path,required=True)
    parser.add_argument('--sources',type=Path,required=True)
    parser.add_argument('--split',choices=('development','holdout'),required=True)
    parser.add_argument('--candidate-pin',type=Path,required=True)
    parser.add_argument('--browser',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--fixture',type=Path)
    parser.add_argument('--prepare-only',action='store_true')
    parser.add_argument('--preflight-only',action='store_true')
    parser.add_argument('--single-repeat-authorization',type=Path)
    args=parser.parse_args();root=Path.cwd().resolve();out=args.output.resolve()
    if not out.is_relative_to(root):raise ValueError('output_outside_workspace')
    source_manifest=json.loads(args.source_manifest.read_text(encoding='utf-8'))
    sources=[r for r in source_manifest['sources'] if r['split']==args.split]
    selected=[r['id'] for r in sources];doc_ids=[r['sha256'] for r in sources]
    questions=read_rows(args.questions);validate_questions(questions,selected)
    pin=json.loads(args.candidate_pin.read_text(encoding='utf-8'));verify_pin(root,pin)
    for source in sources:
        path=(args.sources/source['filename']).resolve()
        if not path.is_relative_to(args.sources.resolve()) or sha(path)!=source['sha256']:
            raise ValueError('original_source_binding_mismatch')
    authorization=None
    if args.single_repeat_authorization:
        if args.prepare_only:raise ValueError('repeat_authorization_not_for_fixture_preparation')
        authorization=json.loads(args.single_repeat_authorization.read_text(encoding='utf-8'))
        validate_repeat(authorization,questions,args.candidate_pin)
        if args.single_repeat_authorization.with_suffix('.claimed.json').exists():
            raise ValueError('single_repeat_authorization_already_consumed')
    locks=check_new_questions(root,[] if authorization else [r['question'] for r in questions])
    if authorization:locks.update(all_genuinely_unasked=False,explicit_owner_single_repeat=authorization)
    if args.preflight_only:
        print(json.dumps(dict(questions=len(questions),sources=len(sources),all_genuinely_unasked=not bool(authorization),
            production_files_unchanged=len(pin['files_sha256']),provider_calls=0)));return
    out.mkdir(parents=True,exist_ok=False)
    from scripts.operations.local import configure_local
    from scripts.operations.local_state import configure_cpu_budget
    configured=configure_local();configure_cpu_budget(os.environ)
    runtime=out/'runtime';runtime.mkdir();fixture_backup={}
    if args.fixture:
        fixture=args.fixture.resolve()
        for folder in ('store','index'):
            for path in (fixture/folder).rglob('*'):
                if path.is_file():fixture_backup[str(path.relative_to(fixture))]=sha(path)
            shutil.copytree(fixture/folder,runtime/folder)
        if not fixture_backup or any(sha(runtime/name)!=digest for name,digest in fixture_backup.items()):
            raise ValueError('fixture_copy_mismatch')
        relocate_sources(runtime/'store',fixture/'store')
    os.environ.update(CAMPUSAI_STORE_DIR=str(runtime/'store'),CAMPUSAI_INDEX_DIR=str(runtime/'index'),
        CAMPUSAI_JOB_DB=str(runtime/'jobs.sqlite3'),CAMPUSAI_RAG_CACHE_PATH=str(runtime/'answers.sqlite3'))
    save(out/'manifest.json',dict(kind='ACTUAL_BROWSER_FROZEN_BANK_COLLECTION_NOT_SCORING',
        split=args.split,questions_sha256=sha(args.questions),source_manifest_sha256=sha(args.source_manifest),
        source_sha256=doc_ids,candidate_pin=pin,lock_preflight=locks,script_sha256=sha(__file__),
        expected_turns=len(questions),prepare_only=args.prepare_only,model_provider_unchanged=True,
        expected_answers_read=False,profile=dict(model=configured['model'],provider=configured['provider']),
        fixture_backup_sha256=fixture_backup,question_retries=0))
    shutil.copyfile(__file__,out/'collector-source.py')
    journal=sqlite3.connect(out/'attempts.sqlite3',isolation_level=None)
    journal.execute('PRAGMA synchronous=FULL')
    journal.execute('CREATE TABLE attempts(digest TEXT PRIMARY KEY,case_id TEXT,turn INTEGER,status TEXT,request TEXT,response TEXT)')
    from scripts.operations.serve import build_application
    from campusai.web import make_wsgi_app
    from campusai.deployment.local_server import make_local_server
    from campusai.rag.observation import observe,emit
    print('Initializing unchanged real application.',flush=True)
    app=build_application();guard=threading.Lock();pending={};local=threading.local();records=[];calls=[]
    app.query_service.answer_generator.diagnostic_hook=lambda value:emit('grounding_diagnostics',**value)
    def persist(record):
        with guard:
            with (out/'trace.jsonl').open('a',encoding='utf-8') as stream:
                stream.write(json.dumps(record,ensure_ascii=False)+'\n');stream.flush();os.fsync(stream.fileno())
            records.append(record)
    def telemetry(trace):
        trace['events']=getattr(local,'events',[])
        trace['retrieval_after_answer_not_rank_evidence']=[asdict(r) for r in app.query_service.last_retrieval]
        trace['context_resolution']=getattr(app.query_service._request_local,'context_trace',None)
        local.trace=trace
    wsgi=make_wsgi_app(app,telemetry_hook=telemetry,enable_query_streaming=False)
    def observed(environ,start_response):
        calls.append(dict(method=environ['REQUEST_METHOD'],path=environ['PATH_INFO']))
        if not environ['PATH_INFO'].startswith('/api/query'):return wsgi(environ,start_response)
        raw=environ['wsgi.input'].read(int(environ.get('CONTENT_LENGTH') or 0))
        body=json.loads(raw);environ['wsgi.input']=io.BytesIO(raw);digest=question_digest(body.get('question',''))
        with guard:
            valid=(environ['PATH_INFO']=='/api/query' and pending.get('digest')==digest and not pending.get('sent')
                and set(body)=={'question','doc_ids','language','history'} and body['language']=='vi'
                and sorted(body['doc_ids'])==sorted(doc_ids) and (pending.get('turn')!=1 or body['history']==[]))
            if valid:pending['sent']=True
        if not valid:
            save(out/'blocked-request.json',dict(request=body,pending=dict(pending),inference_forwarded=False))
            start_response('409 Conflict',[('Content-Type','application/json')])
            return [b'{"ok":false,"error_code":"unreserved_or_invalid_inference_request"}']
        verify_pin(root,pin)
        started=time.perf_counter();local.events=[];local.trace=None;status={}
        def begin(value,headers,exc_info=None):
            status['http_status']=int(value.split()[0]);return start_response(value,headers,exc_info)
        with observe(local.events.append):
            response=wsgi(environ,begin)
            try:data=b''.join(response)
            finally:
                if callable(getattr(response,'close',None)):response.close()
        record=dict(id=pending['id'],conversation_id=pending['conversation_id'],turn=pending['turn'],
            digest=digest,request=body,response=json.loads(data),trace=local.trace,
            events=local.events,elapsed_seconds=time.perf_counter()-started,**status)
        persist(record);return [data]
    server=make_local_server('127.0.0.1',0,observed)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    browser=None;video=None;block=0;rendered=[]
    def start_video():
        nonlocal block,video
        folder=out/('recording-'+str(block).zfill(3));folder.mkdir();block+=1
        profile=folder/'browser-profile';profile.mkdir()
        shutil.copyfile(out/'browser-profile/DevToolsActivePort',profile/'DevToolsActivePort')
        video=BrowserVideo(folder,fps=5,target_id=browser.call('Target.getTargetInfo')['targetInfo']['targetId'])
    try:
        browser=HeadlessLocal(args.browser,out);start_video()
        browser.call('Page.navigate',dict(url=f'http://127.0.0.1:{server.server_port}/#documents'))
        ready_deadline=time.monotonic()+45
        while not browser.evaluate("(async()=>{let m=await import('/assets/scripts/shared.js');return !m.state.loading && m.state.uploadAvailable;})()"):
            if time.monotonic()>ready_deadline:raise TimeoutError('initialized_library_upload_unavailable')
            time.sleep(.25)
        if not args.fixture:
            for index,source in enumerate(sources):
                browser.evaluate("document.querySelector('.upload-trigger').click()")
                browser.wait_for("document.querySelector('#upload-dialog').open",10,'upload dialog ready')
                node=browser.call('DOM.getDocument')['root']['nodeId']
                file_node=browser.call('DOM.querySelector',dict(nodeId=node,selector='#file-input'))['nodeId']
                browser.call('DOM.setFileInputFiles',dict(nodeId=file_node,files=[str((args.sources/source['filename']).resolve())]))
                browser.wait_for("!document.querySelector('#upload-submit').disabled",10,'selected original PDF')
                browser.evaluate("document.querySelector('#upload-submit').click()")
                selector='input[data-select="'+source['sha256']+'"]'
                browser.wait_for('(()=>{let e=document.querySelector('+json.dumps(selector)+');return e && !e.disabled && e.closest(".document-card").querySelector(".status-ready");})()',3600,'original PDF OCR and indexing')
                browser.screenshot('source-'+str(index+1)+'-ready.png')
        publication_deadline=time.monotonic()+300
        while not browser.evaluate("(async()=>{let m=await import('/assets/scripts/shared.js');return !m.state.jobs.some(j=>['staging','queued','running'].includes(j.state));})()"):
            if time.monotonic()>publication_deadline:raise TimeoutError('index_publication_not_terminal')
            time.sleep(.25)
        available=browser.evaluate('[...document.querySelectorAll("#document-list input[data-select]")].map(e=>e.dataset.select)')
        if sorted(available)!=sorted(doc_ids):raise ValueError('isolated_library_contains_wrong_sources')
        for doc in doc_ids:
            digest=browser.evaluate('(async()=>{let b=await(await fetch('+json.dumps('/api/documents/'+doc+'/file')+')).arrayBuffer();return [...new Uint8Array(await crypto.subtle.digest("SHA-256",b))].map(x=>x.toString(16).padStart(2,"0")).join("");})()')
            if digest!=doc:raise ValueError('web_original_pdf_hash_mismatch')
        save(out/'ingestion.json',dict(source_sha256=doc_ids,source_originals_verified_through_web=True,
            runtime_files_sha256={str(p.relative_to(runtime)):sha(p) for d in ('store','index') for p in (runtime/d).rglob('*') if p.is_file()}))
        select_sources(browser,doc_ids)
        browser.evaluate('(()=>{location.hash="#assistant";let e=document.querySelector("#reply-language");e.value="vi";e.dispatchEvent(new Event("change",{bubbles:true}));})()')
        browser.screenshot('library-selected.png')
        if not args.prepare_only:
            previous=None;in_session=0
            for position,row in enumerate(questions):
                verify_pin(root,pin)
                selected_now=browser.evaluate('[...document.querySelectorAll("#document-list input[data-select]")].filter(e=>e.checked).map(e=>e.dataset.select)')
                if sorted(selected_now)!=sorted(doc_ids):raise ValueError('source_scope_changed_before_reservation')
                if row['conversation_id']!=previous:
                    browser.evaluate("document.querySelector('#new-chat').click()")
                    browser.wait_for("document.querySelectorAll('.assistant-message').length===0",10,'fresh conversation')
                    in_session=0
                previous=row['conversation_id'];in_session+=1
                if position and position%10==0:
                    video.close();video=None;start_video()
                digest=question_digest(row['question'])
                if authorization:
                    claim=args.single_repeat_authorization.with_suffix('.claimed.json')
                    with claim.open('x',encoding='utf-8') as stream:
                        json.dump(dict(digest=digest,output=str(out),authorization_sha256=sha(args.single_repeat_authorization)),stream)
                        stream.flush();os.fsync(stream.fileno())
                journal.execute('INSERT INTO attempts VALUES(?,?,?,?,?,NULL)',
                    (digest,row['id'],row['turn'],'reserved',json.dumps({'question':row['question']},ensure_ascii=False)))
                with guard:pending.update(digest=digest,sent=False,id=row['id'],conversation_id=row['conversation_id'],turn=row['turn'])
                browser.evaluate('(()=>{let e=document.querySelector("#question");e.value='+json.dumps(row['question'])+';e.dispatchEvent(new Event("input",{bubbles:true}));})()')
                browser.wait_for("!document.querySelector('#send').disabled",30,'question composer ready')
                browser.evaluate("document.querySelector('#send').click()")
                deadline=time.monotonic()+300
                while len(records)<=position:
                    browser.evaluate('document.readyState')
                    if time.monotonic()>deadline:raise TimeoutError('reserved_question_response_missing_no_retry')
                    time.sleep(.5)
                record=records[position]
                journal.execute('UPDATE attempts SET status=?,request=?,response=? WHERE digest=?',
                    ('completed',json.dumps(record['request'],ensure_ascii=False),json.dumps(record,ensure_ascii=False),digest))
                browser.wait_for('document.querySelectorAll(".assistant-message").length==='+str(in_session),20,'actual rendered final answer')
                browser.wait_for("!document.querySelector('#new-chat').disabled && !document.querySelector('.loading-line')",20,'completed UI request')
                browser.screenshot(row['id']+'-answer.png')
                rendered.append(dict(id=row['id'],text=browser.evaluate('[...document.querySelectorAll(".assistant-message")].at(-1).innerText')))
                save(out/'rendered.json',rendered)
                if position+1==len(questions):
                    visible_until=time.monotonic()+2
                    while time.monotonic()<visible_until:
                        browser.evaluate('document.readyState');time.sleep(.2)
                print('Collected',position+1,'/',len(questions),row['id'],'HTTP',record['http_status'],flush=True)
                delay=record['response'].get('provider_status',{}).get('retry_after_seconds',0)
                if isinstance(delay,(int,float)) and delay>0 and position+1<len(questions):
                    if delay>300:raise RuntimeError('provider_daily_quota_cooldown_stop_no_question_retries')
                    until=time.monotonic()+delay
                    while time.monotonic()<until:
                        browser.evaluate('document.readyState');time.sleep(min(1,until-time.monotonic()))
        verify_pin(root,pin)
        save(out/'result.json',dict(expected_turns=0 if args.prepare_only else len(questions),collected_turns=len(records),
            query_requests=sum(c['path'].startswith('/api/query') for c in calls),rendered_turns=len(rendered),
            browser_exceptions=browser.events,production_unchanged=True,answer_accuracy_scored=False))
    except BaseException as error:
        if browser:
            browser.screenshot('harness-failure.png')
            save(out/'harness-failure-ui.json',dict(text=browser.evaluate('document.body.innerText'),exceptions=browser.events))
        save(out/'failure.json',dict(type=type(error).__name__,message=str(error),collected_turns=len(records)));raise
    finally:
        try:
            if video:video.close()
        finally:
            if browser:browser.close()
            server.shutdown();server.server_close();app.close()
            save(out/'http-requests.json',calls)
            registry_path=root/'evaluation/results/campusai_100_remediation_20261103/results.json'
            registry=json.loads(registry_path.read_text(encoding='utf-8'));entries=registry['question_lock_registry']['entries']
            for digest,ident,turn in journal.execute('SELECT digest,case_id,turn FROM attempts'):
                entry=entries.setdefault(digest,dict(first_run=str(out.relative_to(root)),first_case=ident,first_turn=turn,attempt_records=0))
                entry['attempt_records']+=1
            registry['question_lock_registry']['distinct_locked_questions']=len(entries)
            temporary=registry_path.with_suffix('.json.browser-pending');save(temporary,registry);temporary.replace(registry_path)
            journal.close()
            if args.fixture and any(sha(args.fixture/name)!=digest for name,digest in fixture_backup.items()):
                raise ValueError('original_fixture_changed')


if __name__=='__main__':main()
