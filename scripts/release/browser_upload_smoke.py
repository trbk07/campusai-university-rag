"""Headless Chrome check of the local upload/selection UI; never sends a query."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import threading
import time
from urllib.request import urlopen


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf',type=Path,required=True)
    parser.add_argument('--browser',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    root=Path.cwd().resolve();out=args.output.resolve();pdf=args.pdf.resolve()
    if not out.is_relative_to(root):raise ValueError('output_outside_workspace')
    source_hash=hashlib.sha256(pdf.read_bytes()).hexdigest()
    out.mkdir(parents=True,exist_ok=False)
    from ..operations.local import configure_local
    from ..operations.local_state import configure_cpu_budget
    from ..operations.serve import build_application
    from campusai.web import make_wsgi_app
    from campusai.deployment.local_server import make_local_server
    from .trace_three_school_run import save,runtime_hashes
    configure_local();configure_cpu_budget(os.environ)
    runtime=out/'runtime';runtime.mkdir()
    os.environ.update(CAMPUSAI_STORE_DIR=str(runtime/'store'),CAMPUSAI_INDEX_DIR=str(runtime/'index'),
        CAMPUSAI_JOB_DB=str(runtime/'jobs.sqlite3'),CAMPUSAI_RAG_CACHE_PATH=str(runtime/'answers.sqlite3'))
    frozen=runtime_hashes(root)
    save(out/'manifest.json',dict(kind='real_headless_browser_upload_smoke',source_sha256=source_hash,
        browser_executable=str(args.browser),runtime_files_sha256=frozen,script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        question_requests_allowed=0,scope='upload, readiness, selection, details, unsent composer draft'))
    print('Initializing isolated local application.',flush=True)
    app=build_application();calls=[];wsgi=make_wsgi_app(app,enable_query_streaming=False)
    def observed(environ,start_response):
        calls.append(dict(method=environ['REQUEST_METHOD'],path=environ['PATH_INFO']))
        return wsgi(environ,start_response)
    server=make_local_server('127.0.0.1',0,observed)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    base=f'http://127.0.0.1:{server.server_port}'
    browser=None;ws=None;log=(out/'chrome.log').open('w');probes=[];events=[]
    try:
        profile=out/'browser-profile'
        browser=subprocess.Popen([str(args.browser),'--headless=new','--no-first-run','--no-default-browser-check',
            '--disable-background-networking','--disable-gpu','--remote-debugging-port=0','--remote-debugging-address=127.0.0.1',
            '--user-data-dir='+str(profile),'about:blank'],stdout=log,stderr=log,
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        deadline=time.monotonic()+30
        while not (profile/'DevToolsActivePort').exists():
            if browser.poll() is not None:raise RuntimeError('headless_browser_exited')
            if time.monotonic()>deadline:raise TimeoutError('headless_browser_startup')
            time.sleep(.2)
        port=(profile/'DevToolsActivePort').read_text().splitlines()[0]
        with urlopen(f'http://127.0.0.1:{port}/json') as response:
            target=next(t for t in json.load(response) if t['type']=='page')
        from websockets.sync.client import connect
        ws=connect(target['webSocketDebuggerUrl'],proxy=None,max_size=20*1024*1024)
        sequence=0
        def call(method,params=None):
            nonlocal sequence
            sequence+=1;ident=sequence;ws.send(json.dumps(dict(id=ident,method=method,params=params or {})))
            while True:
                message=json.loads(ws.recv(timeout=30))
                if message.get('id')==ident:
                    if 'error' in message:raise RuntimeError(str(message['error']))
                    return message.get('result',{})
                if message.get('method')=='Runtime.exceptionThrown':events.append(message)
        def evaluate(expression):
            result=call('Runtime.evaluate',dict(expression=expression,returnByValue=True,awaitPromise=True))
            if result.get('exceptionDetails'):raise RuntimeError(str(result['exceptionDetails']))
            return result.get('result',{}).get('value')
        def wait_for(expression,seconds,label):
            deadline=time.monotonic()+seconds;next_progress=0
            while not evaluate('Boolean('+expression+')'):
                if time.monotonic()>deadline:raise TimeoutError(label)
                if time.monotonic()>next_progress:print('Waiting:',label,flush=True);next_progress=time.monotonic()+15
                time.sleep(1)
        def screenshot(name):
            encoded=call('Page.captureScreenshot',dict(format='png'))['data']
            (out/name).write_bytes(base64.b64decode(encoded))
        call('Page.enable');call('Runtime.enable')
        call('Emulation.setDeviceMetricsOverride',dict(width=1440,height=1000,deviceScaleFactor=1,mobile=False))
        call('Page.navigate',dict(url=base))
        wait_for("document.querySelector('.upload-trigger') && !document.querySelector('.upload-trigger').disabled",30,'UI initialization')
        probes.append(dict(probe='empty_store_send_disabled',passed=evaluate("document.querySelector('#send').disabled")))
        screenshot('01-empty.png')
        evaluate("document.querySelector('.upload-trigger').click()")
        node=call('DOM.getDocument')['root']['nodeId']
        file_node=call('DOM.querySelector',dict(nodeId=node,selector='#file-input'))['nodeId']
        call('DOM.setFileInputFiles',dict(nodeId=file_node,files=[str(pdf)]))
        wait_for("!document.querySelector('#upload-submit').disabled",10,'file selection')
        screenshot('02-upload.png');evaluate("document.querySelector('#upload-submit').click()")
        selector='input[data-select="'+source_hash+'"]'
        wait_for('(()=>{let e=document.querySelector('+json.dumps(selector)+');return e && !e.disabled && e.closest(".document-card").querySelector(".status-ready");})()',1200,'complete OCR and indexing')
        evaluate("location.hash='#documents'")
        screenshot('03-ready.png')
        probes.append(dict(probe='uploaded_document_ready',passed=True))
        evaluate('document.querySelector('+json.dumps('[data-detail="'+source_hash+'"]')+').click()')
        wait_for("document.querySelector('#detail-dialog').open",10,'document details')
        wait_for('document.querySelector("#detail-content h3")?.textContent === '+json.dumps(pdf.name),20,'loaded document details')
        probes.append(dict(probe='details_include_original_filename',passed=pdf.name in evaluate("document.querySelector('#detail-content').innerText")))
        screenshot('04-details.png')
        evaluate('document.querySelector('+json.dumps('#detail-content [data-preview="'+source_hash+'"]')+').click()')
        wait_for('document.querySelector("#preview-body iframe")?.src.includes('+json.dumps(source_hash)+')',20,'original PDF preview')
        observed_hash=evaluate('(async()=>{let b=await (await fetch('+json.dumps('/api/documents/'+source_hash+'/file')+')).arrayBuffer();return [...new Uint8Array(await crypto.subtle.digest("SHA-256",b))].map(x=>x.toString(16).padStart(2,"0")).join("");})()')
        probes.append(dict(probe='preview_original_pdf_hash',passed=observed_hash==source_hash))
        screenshot('04b-preview.png');evaluate("document.querySelector('#preview-dialog').close();document.querySelector('#detail-dialog').close()")
        evaluate('(()=>{let e=document.querySelector('+json.dumps(selector)+');if(!e.checked)e.click();location.hash="#assistant";})()')
        evaluate("(()=>{let e=document.querySelector('#question');e.value='Local UI draft only';e.dispatchEvent(new Event('input',{bubbles:true}));})()")
        wait_for("!document.querySelector('#send').disabled",10,'selected-source composer')
        probes.append(dict(probe='selected_source_enables_draft_send',passed=True))
        screenshot('05-selected-draft.png')
        evaluate('(()=>{location.hash="#documents";let e=document.querySelector('+json.dumps(selector)+');if(e.checked)e.click();location.hash="#assistant";})()')
        wait_for("document.querySelector('#send').disabled",10,'unselected-source composer')
        probes.append(dict(probe='no_source_disables_draft_send',passed=True))
        save(out/'ui-state.json',dict(text=evaluate('document.body.innerText'),exceptions=events,probes=probes))
        save(out/'result.json',dict(probes=len(probes),passed=sum(p['passed'] for p in probes),
            question_requests=sum(c['path'].startswith('/api/query') for c in calls),
            browser_exceptions=len(events),source_original_unchanged=hashlib.sha256(pdf.read_bytes()).hexdigest()==source_hash,
            source_config_unchanged=runtime_hashes(root)==frozen,answer_accuracy_measured=False))
        print('Browser upload/selection checks complete.',flush=True)
    except BaseException as error:
        save(out/'failure.json',dict(type=type(error).__name__,message=str(error),probes=probes,exceptions=events))
        raise
    finally:
        save(out/'http-requests.json',calls)
        if ws:ws.close()
        if browser is not None and browser.poll() is None:
            browser.terminate()
            try:browser.wait(timeout=5)
            except subprocess.TimeoutExpired:browser.kill();browser.wait()
        log.close();server.shutdown();server.server_close();app.close()


if __name__=='__main__':main()
