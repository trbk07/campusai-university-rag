"""Frozen real-HTTP evaluation with pre-generation observations and no gold.

The caller supplies a public question bank and selected document hashes. This
runner does not grade outputs or change model/provider/quota. Repeated locked
questions require the explicit owner authorization bound in the manifest.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    with Path(path).open('w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def runtime_hashes(root):
    return {str(p.relative_to(root)): sha(p) for directory in ['src', 'configs']
            for p in sorted((root/directory).rglob('*'))
            if p.is_file() and p.suffix in {'.py', '.yaml'} and p.name not in {'key.yaml', 'gemini.yaml'}}


def relocate_sources(store, previous_store):
    """Rebind only absolute PDF paths in a verified copy, never source bytes."""
    store, previous_store = Path(store).resolve(), Path(previous_store).resolve()
    bindings = []
    for metadata in store.glob('*/meta.json'):
        record = json.loads(metadata.read_text(encoding='utf-8'))
        source = Path(record['source_path']).resolve()
        relative = source.relative_to(previous_store)
        target = (store/relative).resolve()
        if not target.is_relative_to(store) or sha(target) != record['doc_id']:
            raise ValueError('relocated_pdf_binding_invalid')
        record['source_path'] = str(target)
        save(metadata, record)
        bindings.append(dict(doc_id=record['doc_id'], previous=str(source), current=str(target)))
    registry_path = store/'registry.json'
    if registry_path.exists():
        registry = json.loads(registry_path.read_text(encoding='utf-8'))
        by_id = {row['doc_id']: row for row in bindings}
        for ident, record in registry.items():
            if ident not in by_id or Path(record['source_path']).resolve() != Path(by_id[ident]['previous']):
                raise ValueError('registry_metadata_source_disagreement')
            record['source_path'] = by_id[ident]['current']
        save(registry_path, registry)
    return bindings


def validate_public_bank(bank):
    """No gold, source-page hints or hidden school labels enter requests."""
    import re
    if (not isinstance(bank,dict) or set(bank)!={'cases','doc_ids'}
            or not isinstance(bank['cases'],list) or not bank['cases']
            or not isinstance(bank['doc_ids'],list) or not bank['doc_ids']
            or any(not isinstance(i,str) or not re.fullmatch('[0-9a-f]{64}',i) for i in bank['doc_ids'])
            or len(set(bank['doc_ids']))!=len(bank['doc_ids'])):
        raise ValueError('public_bank_schema')
    ids=set()
    for case in bank['cases']:
        if (not isinstance(case,dict) or set(case)!={'id','turns'}
                or not isinstance(case['id'],str) or not case['id'].strip() or case['id'] in ids
                or not isinstance(case['turns'],list) or not case['turns']
                or any(not isinstance(q,str) or not q.strip() for q in case['turns'])):
            raise ValueError('public_case_schema')
        ids.add(case['id'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--public-bank', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--authorization', required=True)
    parser.add_argument('--fixture',type=Path)
    parser.add_argument('--new-questions-only',action='store_true')
    parser.add_argument('--preflight-only',action='store_true')
    parser.add_argument('--candidate-pin',type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    output = args.output.resolve()
    if not output.is_relative_to(root): raise ValueError('output_outside_workspace')
    bank = json.loads(args.public_bank.read_text(encoding='utf-8'))
    validate_public_bank(bank)
    if not args.authorization.strip():raise ValueError('explicit_owner_authorization_required')
    if args.candidate_pin and runtime_hashes(root)!=json.loads(args.candidate_pin.read_text('utf-8'))['runtime_files_sha256']:
        raise ValueError('candidate_pin_mismatch')
    new_preflight=None
    if args.new_questions_only:
        from .browser_question_locks import check_new_questions
        new_preflight=check_new_questions(root,[q for c in bank['cases'] for q in c['turns']])
    if args.preflight_only:
        if not args.new_questions_only:raise ValueError('preflight_requires_new_questions_only')
        print(json.dumps(dict(all_genuinely_unasked=True,cases=len(bank['cases']),
            turns=sum(len(c['turns']) for c in bank['cases']),
            retained_journals_checked=len(new_preflight['retained_journals_sha256']))))
        return
    output.mkdir(parents=True, exist_ok=False)
    from .native_journal import question_digest
    registry_path = root/'evaluation/results/campusai_100_remediation_20261103/results.json'
    registry = json.loads(registry_path.read_text(encoding='utf-8'))
    lock_entries = registry['question_lock_registry']['entries']
    retained = list(root.glob('data/operations/**/attempts.sqlite3')) + list(root.glob('evaluation/**/attempts.sqlite3'))
    audit = {str(p.relative_to(root)): sha(p) for p in retained}
    # The exact repeated cohort is authorized by the owner's fix-iteration
    # request. Preserve every older lock and all outcomes; never unlock them.
    if not args.authorization.strip(): raise ValueError('explicit_owner_authorization_required')
    from ..operations.local import configure_local
    from ..operations.local_state import configure_cpu_budget
    configured = configure_local()
    configure_cpu_budget(os.environ)
    original_store = Path(os.environ['CAMPUSAI_STORE_DIR'])
    original_index = Path(os.environ['CAMPUSAI_INDEX_DIR'])
    if args.fixture:
        supplied=args.fixture.resolve()
        if not supplied.is_relative_to(root) or not all((supplied/n).is_dir() for n in ['store','index']):
            raise ValueError('invalid_fixture_directory')
        original_store,original_index=supplied/'store',supplied/'index'
    # Preserve a complete verified copy before any app worker can publish data.
    fixture = output/'fixture'
    for name, source in [('store', original_store), ('index', original_index)]:
        shutil.copytree(source, fixture/name)
    copied = {str(p.relative_to(fixture)): sha(p) for p in fixture.rglob('*') if p.is_file()}
    if any(sha((original_store if Path(name).parts[0] == 'store' else original_index)/Path(*Path(name).parts[1:])) != value
           for name, value in copied.items()):
        raise ValueError('fixture_backup_integrity')
    bindings = relocate_sources(fixture/'store', original_store)
    os.environ.update(CAMPUSAI_STORE_DIR=str(fixture/'store'), CAMPUSAI_INDEX_DIR=str(fixture/'index'),
                      CAMPUSAI_JOB_DB=str(fixture/'jobs.sqlite3'),
                      CAMPUSAI_RAG_CACHE_PATH=str(fixture/'answers.sqlite3'))
    frozen = runtime_hashes(root)
    manifest = dict(run_id=output.name, created_at_utc=datetime.now(timezone.utc).isoformat(),
        commit=subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
        runtime_files_sha256=frozen, public_bank_sha256=sha(args.public_bank),
        registry_before_sha256=sha(registry_path), retained_journals_sha256=audit,
        owner_authorization=args.authorization, selected_doc_ids=bank['doc_ids'],
        model=configured['model'], provider=configured['provider'],
        fixture_backup_files_sha256=copied, source_path_bindings=bindings,
        fixture_runtime_files_sha256={str(p.relative_to(fixture)): sha(p) for p in fixture.rglob('*') if p.is_file()},
        prediction_kind='real_application_http',
        collector_retries=0, gold_in_inference=False,collector_sha256=sha(Path(__file__)),
        genuinely_new_question_preflight=new_preflight,
        candidate_pin_sha256=sha(args.candidate_pin) if args.candidate_pin else None)
    save(output/'manifest.json', manifest)
    journal = sqlite3.connect(output/'attempts.sqlite3', isolation_level=None)
    journal.execute('PRAGMA synchronous=FULL')
    journal.execute('CREATE TABLE attempts(digest TEXT PRIMARY KEY, case_id TEXT, turn INTEGER, status TEXT, request TEXT, response TEXT)')
    from ..operations.serve import build_application
    from campusai.web import make_wsgi_app
    from campusai.deployment.local_server import make_local_server
    from campusai.rag.observation import observe, emit
    print('Verified fixture paths and hashes; initializing the real application.', flush=True)
    import faulthandler
    startup_log = (output/'initialization-stacks.txt').open('w')
    faulthandler.dump_traceback_later(60, repeat=True, file=startup_log)
    application = build_application()
    faulthandler.cancel_dump_traceback_later(); startup_log.close()
    print('Real application ready; beginning the authorized cohort.', flush=True)
    application.query_service.answer_generator.diagnostic_hook = lambda value: emit('grounding_diagnostics', **value)
    request_events = threading.local()
    traces = {}
    def telemetry(trace):
        trace['events'] = getattr(request_events, 'events', [])
        service = application.query_service
        trace['effective_retrieval_after_answer'] = [asdict(r) for r in service.last_retrieval]
        trace['context_resolution'] = getattr(service._request_local, 'context_trace', None)
        trace['temporal_resolution'] = getattr(service._request_local, 'temporal_trace', None)
        traces[trace['request_id']] = trace
    wsgi = make_wsgi_app(application, telemetry_hook=telemetry, enable_query_streaming=False)
    def observed_wsgi(environ, start_response):
        request_events.events = []
        with observe(request_events.events.append):
            return wsgi(environ, start_response)
    server = make_local_server('127.0.0.1', 0, observed_wsgi)
    worker = threading.Thread(target=server.serve_forever, daemon=True); worker.start()
    base = f'http://127.0.0.1:{server.server_port}'
    with urlopen(base+'/api/documents', timeout=20) as response: docs = json.load(response)
    if not all(any(d['doc_id'] == ident and d['ready'] and d['file_available'] for d in docs['documents']) for ident in bank['doc_ids']):
        raise ValueError('selected_sources_not_ready')
    predictions = []
    try:
        with (output/'trace.jsonl').open('x', encoding='utf-8') as log:
            for case in bank['cases']:
                history = []
                for index, question in enumerate(case['turns'], 1):
                    if runtime_hashes(root) != frozen: raise ValueError('candidate_changed_during_collection')
                    digest = question_digest(question)
                    body = dict(question=question, doc_ids=bank['doc_ids'], language='vi', history=history)
                    journal.execute('INSERT INTO attempts VALUES(?,?,?,?,?,NULL)',
                        (digest, case['id'], index, 'reserved', json.dumps(body, ensure_ascii=False)))
                    started = time.perf_counter()
                    record = dict(case_id=case['id'], turn=index, question_sha256=digest, request=body)
                    try:
                        request = Request(base+'/api/query', data=json.dumps(body, ensure_ascii=False).encode(),
                                          headers={'Content-Type': 'application/json'})
                        try:
                            response = urlopen(request, timeout=210)
                        except HTTPError as error: response = error
                        with response:
                            record.update(http_status=response.status, response=json.load(response), request_id=response.headers.get('X-Request-ID'))
                        record['trace'] = traces.pop(record.get('request_id'), None)
                        record['status'] = 'completed'
                    except Exception as error:
                        record.update(status='transport_error', error_type=type(error).__name__)
                    record['elapsed_seconds'] = time.perf_counter()-started
                    journal.execute('UPDATE attempts SET status=?, response=? WHERE digest=?',
                                    (record['status'], json.dumps(record, ensure_ascii=False), digest))
                    log.write(json.dumps(record, ensure_ascii=False)+'\n'); log.flush(); os.fsync(log.fileno())
                    predictions.append(record)
                    print(json.dumps(dict(case=case['id'], turn=index, seconds=round(record['elapsed_seconds'], 3),
                                          status=record['status'], provider_status=record.get('response', {}).get('provider_status'))), flush=True)
                    answer = record.get('response', {}).get('answer', {}).get('answer')
                    if answer is None: break  # Missing dependent turns stay explicit in offline grading.
                    history = [*history, {'role': 'user', 'content': question}, {'role': 'assistant', 'content': answer}]
    finally:
        server.shutdown(); server.server_close(); application.close(); journal.close()
        current = json.loads(registry_path.read_text(encoding='utf-8'))
        entries = current['question_lock_registry']['entries']
        for digest, ident, turn in sqlite3.connect(output/'attempts.sqlite3').execute('SELECT digest,case_id,turn FROM attempts'):
            entry = entries.setdefault(digest, dict(first_run=output.name, first_case=ident, first_turn=turn, attempt_records=0))
            entry['attempt_records'] += 1
        current['question_lock_registry']['distinct_locked_questions'] = len(entries)
        temp = registry_path.with_suffix('.json.iteration-pending'); save(temp, current); temp.replace(registry_path)
        save(output/'results.json', dict(run_id=output.name, predictions=predictions, expected_cases=len(bank['cases']),
                                        expected_turns=sum(len(c['turns']) for c in bank['cases'])))


if __name__ == '__main__':
    main()
