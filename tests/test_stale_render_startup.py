"""Old source extraction must be refreshed, backed up and not silently retried."""
from contextlib import nullcontext
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import threading
from types import SimpleNamespace

import pytest

from campusai.ingestion.ocr_symbols import SYMBOL_POLICY
from campusai.ingestion.tesseract_worker import RENDER_POLICY
from campusai.web_documents import WebDocuments


def startup_fixture(tmp_path, monkeypatch, policy, state):
    store=tmp_path/'store';index=tmp_path/'index'
    data=b'%PDF-controlled source for scheduling only'
    doc=hashlib.sha256(data).hexdigest()
    source=store/'uploads'/doc/'source.pdf';source.parent.mkdir(parents=True);source.write_bytes(data)
    body=store/doc;body.mkdir();(body/'parsed.md').write_text('old source comparison and modifiers',encoding='utf8')
    record={'doc_id':doc,'status':'succeeded','source_path':str(source),'page_count':1,
        'metadata':{'source_hash':doc,'coverage_complete':True,'ocr_symbol_policy':SYMBOL_POLICY,
            'ocr':{'backend':'tesseract','page_numbers':[1],'model_identity':{'render_policy':policy}}}}
    (body/'meta.json').write_text(json.dumps(record),encoding='utf8')
    target=index/doc;target.mkdir(parents=True)
    (target/'bm25.json').write_text('previous lexical snapshot',encoding='utf8')
    (target/'dense.json').write_text('previous vector snapshot',encoding='utf8')
    defaults={'store_dir':str(store),'index_dir':str(index),'enable_ocr':True,
        'progressive_ocr':True,'ocr_backend':'tesseract'}
    calls=[];history=[] if state is None else [{'state':state,'document_id':doc}]
    api=WebDocuments.__new__(WebDocuments)
    api.store=store;api.index=index;api.uploads=store/'uploads';api.lock=threading.RLock()
    api.deletions=SimpleNamespace(file_lock=lambda _doc:nullcontext())
    api._registry=SimpleNamespace(metadata_list=lambda:[deepcopy(record)])
    api.record=lambda _doc,_env:deepcopy(record)
    api.source=lambda _doc,_env:source
    api.latest_jobs_snapshot=lambda:{doc:history[-1]} if history else {}
    def submit(path,**options):
        calls.append((path,options));history.append({'state':'queued','document_id':doc})
        return 'controlled-new-job'
    api.application=SimpleNamespace(ingestion_defaults=defaults,jobs=SimpleNamespace(submit=submit))
    monkeypatch.setattr('campusai.ingestion.cached_symbols.needs_cached_symbol_upgrade',lambda *args:False)
    return api,record,calls,source,body,target


@pytest.mark.parametrize('policy,state,expected',[
    ('gray-small-print-grade-cells-v7','succeeded',1),
    (None,None,1),
    (RENDER_POLICY,'succeeded',0),
    ('gray-small-print-grade-cells-v7','failed',0),
    ('gray-small-print-grade-cells-v7','cancelled',0),
    ('gray-small-print-grade-cells-v7','running',0),
])
def test_startup_does_not_hide_stale_render_behind_current_symbol_policy(tmp_path,monkeypatch,policy,state,expected):
    api,record,calls,source,body,index=startup_fixture(tmp_path,monkeypatch,policy,state)
    api._resume_legacy_ocr();api._resume_legacy_ocr()
    assert len(calls)==expected
    if expected:assert calls[0][1]['expected_sha256']==record['doc_id']


def test_backup_is_complete_before_the_worker_is_admitted(tmp_path,monkeypatch):
    api,record,calls,source,body,index=startup_fixture(tmp_path,monkeypatch,'old-render','succeeded')
    original=body.joinpath('parsed.md').read_bytes()
    admitted=[]
    def submit(path,**options):
        manifests=list(source.parent.glob('.processing-backups/*/manifest.json'))
        assert len(manifests)==1
        backup=manifests[0].parent
        assert (backup/'store/parsed.md').read_bytes()==original
        assert (backup/'source.pdf').read_bytes()==source.read_bytes()
        assert (backup/'index/dense.json').read_bytes()==(index/'dense.json').read_bytes()
        assert json.loads((backup/'registry-entry.json').read_text(encoding='utf8'))==record
        (body/'parsed.md').write_text('new worker output',encoding='utf8')
        assert (backup/'store/parsed.md').read_bytes()==original
        admitted.append(True)
    api.application.jobs.submit=submit
    api._resume_legacy_ocr()
    assert admitted==[True]


def test_verified_backup_is_idempotent_and_only_contains_the_owned_source(tmp_path,monkeypatch):
    from campusai.ingestion.cache_refresh import backup_ocr_refresh
    api,record,calls,source,body,index=startup_fixture(tmp_path,monkeypatch,'old-render','succeeded')
    other=api.store/('b'*64);other.mkdir();(other/'private.txt').write_text('other source')
    first=backup_ocr_refresh(record,api.store,api.index,source)
    raw=first.read_bytes()
    assert backup_ocr_refresh(record,api.store,api.index,source)==first
    assert first.read_bytes()==raw and not list(first.parent.rglob('private.txt'))
    assert not list(first.parent.parent.glob('.pending-*'))


@pytest.mark.parametrize('failure',['source_changed','metadata_other_document','copy_error','concurrent_cache_change'])
def test_unverified_backup_prevents_startup_queue_and_removes_only_its_temporary_copy(tmp_path,monkeypatch,failure):
    import campusai.ingestion.cache_refresh as backups
    api,record,calls,source,body,index=startup_fixture(tmp_path,monkeypatch,'old-render','succeeded')
    if failure=='source_changed':source.write_bytes(b'changed original')
    elif failure=='metadata_other_document':
        (body/'meta.json').write_text(json.dumps({**record,'doc_id':'b'*64}),encoding='utf8')
    else:
        real_copy=backups.shutil.copy2
        def copy(source_path,destination,*args,**kwargs):
            if failure=='copy_error':raise OSError('controlled disk failure')
            result=real_copy(source_path,destination,*args,**kwargs)
            if Path(source_path).name=='parsed.md':
                (body/'parsed.md').write_text('concurrent publisher changed source',encoding='utf8')
            return result
        monkeypatch.setattr(backups.shutil,'copy2',copy)
    api._resume_legacy_ocr()
    assert calls==[]
    assert not list(source.parent.glob('.processing-backups/.pending-*'))
    assert (index/'dense.json').read_text()=='previous vector snapshot'


@pytest.mark.parametrize('member',['store/parsed.md','index/dense.json','source.pdf','manifest.json'])
def test_corrupted_existing_backup_is_never_overwritten_or_used_to_start_refresh(tmp_path,monkeypatch,member):
    from campusai.ingestion.cache_refresh import backup_ocr_refresh
    api,record,calls,source,body,index=startup_fixture(tmp_path,monkeypatch,'old-render','succeeded')
    manifest=backup_ocr_refresh(record,api.store,api.index,source)
    damaged=manifest.parent/member;damaged.write_bytes(b'corrupted backup')
    api._resume_legacy_ocr()
    assert calls==[] and damaged.read_bytes()==b'corrupted backup'
    assert (body/'parsed.md').read_text()=='old source comparison and modifiers'
