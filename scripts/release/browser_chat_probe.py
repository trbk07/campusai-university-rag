"""One new browser conversation with durable locks and exact native traces.

Public questions only. This functional development probe is not an independent
holdout scorer, and it never authorizes reusing any earlier question.
"""
from __future__ import annotations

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

from .browser_question_locks import check_new_questions
from .headless_local import HeadlessLocal
from .native_journal import question_digest
from .trace_three_school_run import save,sha,runtime_hashes,relocate_sources


def scope_matches(actual,expected):
    return (isinstance(actual,list) and all(isinstance(value,str) for value in actual)
        and len(actual)==len(expected) and set(actual)==set(expected))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-case',type=Path,required=True)
    parser.add_argument('--fixture',type=Path,required=True)
    parser.add_argument('--browser',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--preflight-only',action='store_true')
    parser.add_argument('--continue-after-provider-error',action='store_true')
    args=parser.parse_args();root=Path.cwd().resolve();out=args.output.resolve()
    if not out.is_relative_to(root):raise ValueError('output_outside_workspace')
    case=json.loads(args.public_case.read_text(encoding='utf-8'))
    if (set(case)!={'id','doc_ids','language','turns'} or case['language'] not in {'vi','en'}
            or not case['doc_ids'] or len(set(case['doc_ids']))!=len(case['doc_ids'])
            or not 1<=len(case['turns'])<=3 or any(not isinstance(q,str) or not q.strip() for q in case['turns'])):
        raise ValueError('bounded_public_case_only')
    locks=check_new_questions(root,case['turns'])
    if args.preflight_only:
        print(json.dumps(dict(new_turns=len(case['turns']),journals_checked=len(locks['retained_journals_sha256']),
                              all_genuinely_unasked=True)));return
    out.mkdir(parents=True,exist_ok=False)
    from ..operations.local import configure_local
    from ..operations.local_state import configure_cpu_budget
    configured=configure_local();configure_cpu_budget(os.environ)
    fixture=args.fixture.resolve();runtime=out/'runtime';runtime.mkdir()
    backup={str(p.relative_to(fixture)):sha(p) for folder in ['store','index']
            for p in (fixture/folder).rglob('*') if p.is_file()}
    for folder in ['store','index']:shutil.copytree(fixture/folder,runtime/folder)
    if any(sha(runtime/name)!=digest for name,digest in backup.items()):raise ValueError('fixture_copy_mismatch')
    bindings=relocate_sources(runtime/'store',fixture/'store')
    os.environ.update(CAMPUSAI_STORE_DIR=str(runtime/'store'),CAMPUSAI_INDEX_DIR=str(runtime/'index'),
        CAMPUSAI_JOB_DB=str(runtime/'jobs.sqlite3'),CAMPUSAI_RAG_CACHE_PATH=str(runtime/'answers.sqlite3'))
    frozen=runtime_hashes(root)
    save(out/'manifest.json',dict(kind='new_source_real_browser_conversation',runtime_files_sha256=frozen,
        script_sha256=sha(__file__),public_case_sha256=sha(args.public_case),lock_preflight=locks,
        fixture_backup_sha256=backup,source_path_bindings=bindings,expected_turns=len(case['turns']),
        continue_after_provider_error=args.continue_after_provider_error,
        model_provider_unchanged=True,old_question_repetition_authorized=False,independent_holdout=False))
    save(out/'profile.json',dict(model=configured['model'],provider=configured['provider']))
    journal=sqlite3.connect(out/'attempts.sqlite3',isolation_level=None)
    journal.execute('PRAGMA synchronous=FULL')
    journal.execute('CREATE TABLE attempts(digest TEXT PRIMARY KEY,case_id TEXT,turn INTEGER,status TEXT,request TEXT,response TEXT)')
    from ..operations.serve import build_application
    from campusai.web import make_wsgi_app
    from campusai.deployment.local_server import make_local_server
    from campusai.rag.observation import observe,emit
    print('Initializing real application from the copied verified fixture.',flush=True)
    app=build_application();records=[];guard=threading.Lock();pending={};local=threading.local();calls=[]
    def persist_record(record):
        with guard:
            records.append(record)
            with (out/'trace.jsonl').open('a',encoding='utf-8') as stream:
                stream.write(json.dumps(record,ensure_ascii=False)+'\n');stream.flush();os.fsync(stream.fileno())
    app.query_service.answer_generator.diagnostic_hook=lambda value:emit('grounding_diagnostics',**value)
    def telemetry(trace):
        trace['events']=getattr(local,'events',[])
        trace['effective_retrieval_after_answer']=[asdict(r) for r in app.query_service.last_retrieval]
        trace['context_resolution']=getattr(app.query_service._request_local,'context_trace',None)
        local.trace=trace
    wsgi=make_wsgi_app(app,telemetry_hook=telemetry,enable_query_streaming=False)
    def observed(environ,start_response):
        calls.append(dict(method=environ['REQUEST_METHOD'],path=environ['PATH_INFO']))
        if environ['PATH_INFO']!='/api/query':return wsgi(environ,start_response)
        raw=environ['wsgi.input'].read(int(environ.get('CONTENT_LENGTH') or 0))
        body=json.loads(raw);environ['wsgi.input']=io.BytesIO(raw);digest=question_digest(body['question'])
        with guard:
            if pending.get('digest')!=digest or pending.get('sent'):
                start_response('409 Conflict',[('Content-Type','application/json')])
                return [b'{"ok":false,"error_code":"question_not_reserved_or_repeated"}']
            pending['sent']=True
        if not scope_matches(body.get('doc_ids'),case['doc_ids']):
            response={'ok':False,'error_code':'document_scope_mismatch'}
            persist_record(dict(digest=digest,request=body,response=response,trace=None,
                                elapsed_seconds=0.,http_status=409))
            start_response('409 Conflict',[('Content-Type','application/json')])
            return [json.dumps(response).encode()]
        statuses={};local.events=[];local.trace=None;started=time.perf_counter()
        def response_start(status,headers,exc_info=None):
            statuses['http_status']=int(status.split()[0]);return start_response(status,headers,exc_info)
        with observe(local.events.append):
            response=wsgi(environ,response_start)
            try:data=b''.join(response)
            finally:
                if callable(getattr(response,'close',None)):response.close()
        record=dict(digest=digest,request=body,response=json.loads(data),trace=local.trace,
                    elapsed_seconds=time.perf_counter()-started,**statuses)
        persist_record(record)
        return [data]
    server=make_local_server('127.0.0.1',0,observed)
    threading.Thread(target=server.serve_forever,daemon=True).start();browser=None;probes=[]
    try:
        browser=HeadlessLocal(args.browser,out)
        browser.call('Page.navigate',dict(url=f'http://127.0.0.1:{server.server_port}/#documents'))
        browser.wait_for("document.querySelector('#document-list input[data-select]')",30,'library initialization')
        browser.evaluate('(()=>{let ids='+json.dumps(case['doc_ids'])+';let available=[...document.querySelectorAll("#document-list input[data-select]")].map(e=>e.dataset.select);for(let id of available){let e=[...document.querySelectorAll("#document-list input[data-select]")].find(e=>e.dataset.select===id);if(e.checked!==ids.includes(id))e.click();}location.hash="#assistant";})()')
        browser.evaluate('(()=>{let e=document.querySelector("#reply-language");e.value='+json.dumps(case['language'])+';e.dispatchEvent(new Event("change",{bubbles:true}));})()')
        for turn,question in enumerate(case['turns'],1):
            if runtime_hashes(root)!=frozen:raise ValueError('candidate_changed_before_request')
            selected=browser.evaluate('[...document.querySelectorAll("#document-list input[data-select]")].filter(e=>e.checked).map(e=>e.dataset.select)')
            if not scope_matches(selected,case['doc_ids']):raise ValueError('document_scope_mismatch_before_question')
            digest=question_digest(question)
            journal.execute('INSERT INTO attempts VALUES(?,?,?,?,?,NULL)',
                (digest,case['id'],turn,'reserved',json.dumps({'question':question,'doc_ids':case['doc_ids']},ensure_ascii=False)))
            with guard:pending.update(digest=digest,sent=False)
            browser.evaluate('(()=>{let e=document.querySelector("#question");e.value='+json.dumps(question)+';e.dispatchEvent(new Event("input",{bubbles:true}));})()')
            browser.wait_for("!document.querySelector('#send').disabled",15,'ready to submit new turn')
            browser.evaluate("document.querySelector('#send').click()")
            deadline=time.monotonic()+240
            while len(records)<turn:
                if time.monotonic()>deadline:raise TimeoutError('native_response_not_observed')
                time.sleep(.5)
            record=records[turn-1]
            if not scope_matches(record['request'].get('doc_ids'),case['doc_ids']):raise ValueError('document_scope_mismatch_before_inference')
            probes.append(dict(turn=turn,probe='request_selected_scope',passed=True))
            journal.execute('UPDATE attempts SET status=?,request=?,response=? WHERE digest=?',
                ('completed',json.dumps(record['request'],ensure_ascii=False),json.dumps(record,ensure_ascii=False),digest))
            browser.wait_for('document.querySelectorAll(".assistant-message").length>='+str(turn),20,'rendered answer')
            browser.screenshot('turn-'+str(turn)+'-answer.png')
            displayed=browser.evaluate('[...document.querySelectorAll(".assistant-message")].at(-1).innerText')
            probes.append(dict(turn=turn,probe='response_displayed',passed=bool(displayed),text=displayed))
            answer=record['response'].get('answer',{})
            if record['http_status']!=200 or not answer or record['response'].get('provider_status'):
                if not args.continue_after_provider_error:
                    print('Turn failed; dependent remainder stays unexecuted.',flush=True);break
                if turn<len(case['turns']):
                    delay=record['response'].get('provider_status',{}).get('retry_after_seconds',0)
                    if type(delay) in (int,float) and 0<delay<=90000:
                        until=time.monotonic()+delay
                        while time.monotonic()<until:
                            print('Respecting provider cooldown before the next distinct turn.',flush=True)
                            time.sleep(max(0,min(15,until-time.monotonic())))
            if answer.get('citations') and not answer.get('abstained'):
                browser.evaluate('[...document.querySelectorAll(".assistant-message")].at(-1).querySelector("[data-citation]").click()')
                browser.wait_for("document.querySelector('.source-card.active')",10,'citation source card')
                browser.evaluate("document.querySelector('.source-card.active [data-source-preview]').click()")
                browser.wait_for("document.querySelector('#preview-body iframe')",20,'citation original-page preview')
                preview=browser.evaluate('({page:document.querySelector("#preview-page").textContent,src:document.querySelector("#preview-body iframe").src})')
                probes.append(dict(turn=turn,probe='citation_preview_selected_source',passed=any(doc in preview['src'] for doc in case['doc_ids']),preview=preview))
                browser.screenshot('turn-'+str(turn)+'-citation.png')
                browser.evaluate("document.querySelector('#preview-dialog').close()")
            print('Collected new browser turn',turn,'HTTP',record['http_status'],flush=True)
        save(out/'browser-result.json',dict(probes=probes,exceptions=browser.events,expected_turns=len(case['turns']),
             collected_turns=len(records),question_requests=len(records),answer_accuracy_scored=False,
             source_config_unchanged=runtime_hashes(root)==frozen))
    except BaseException as error:
        save(out/'failure.json',dict(type=type(error).__name__,message=str(error),collected_turns=len(records),probes=probes));raise
    finally:
        if browser:browser.close()
        server.shutdown();server.server_close();app.close()
        for record in records:
            journal.execute('UPDATE attempts SET status=?,request=?,response=? WHERE digest=?',
                ('completed',json.dumps(record['request'],ensure_ascii=False),json.dumps(record,ensure_ascii=False),record['digest']))
        save(out/'http-requests.json',calls)
        registry_path=root/'evaluation/results/campusai_100_remediation_20261103/results.json'
        registry=json.loads(registry_path.read_text(encoding='utf-8'));entries=registry['question_lock_registry']['entries']
        for digest,ident,turn in journal.execute('SELECT digest,case_id,turn FROM attempts'):
            entry=entries.setdefault(digest,dict(first_run=str(out.relative_to(root)),first_case=ident,first_turn=turn,attempt_records=0));entry['attempt_records']+=1
        registry['question_lock_registry']['distinct_locked_questions']=len(entries)
        temporary=registry_path.with_suffix('.json.browser-pending');save(temporary,registry);temporary.replace(registry_path)
        journal.close()
        if any(sha(fixture/name)!=digest for name,digest in backup.items()):raise ValueError('original_fixture_changed')


if __name__=='__main__':main()
