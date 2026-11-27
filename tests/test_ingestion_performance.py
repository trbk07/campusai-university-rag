"""Optimize work, not OCR resolution, coverage or the source/embedding contract."""
from copy import deepcopy
from types import SimpleNamespace

import pytest

from campusai.retrieval.dense_index import DenseIndex, HashEmbeddingProvider, IndexCorruptError
from campusai.ingestion.background.state import normalize_options
from campusai.ingestion.background import progressive


def records(count):
    return [{'chunk_id':f'p{n}', 'doc_id':'source', 'page':n, 'page_range':[n,n],
             'content':f'Source paragraph number {n}.', 'content_type':'text',
             'metadata':{'institution':'Fictional organization', 'source_name':'source.pdf'}}
            for n in range(1,count+1)]


@pytest.mark.parametrize('observed,confidence,accepted',[
    ('B+: From 6.7 to 7.1;',.94,True),
    ('B+: From 6,70 to 7,10;',.94,True),
    ('B+: From 6.7 to 7.2;',.94,False),
    ('C+: From 6.7 to 7.1;',.94,False),
    ('B*: From 6.7 to 7.1;',.94,False),
    ('B+: From 6.7 to 7.1;',.89,False),
    ('B+: From 6.7 to 7.1;',float('nan'),False),
    ('B+: From 6.7 to 7.1; 2 conditions.',.94,False),
])
def test_symbol_recovery_requires_independent_label_and_all_numbers(observed,confidence,accepted):
    from campusai.ingestion.ocr_symbols import verified_label_replacement
    original='Bt: From 6.7 to 7.1;'
    result=verified_label_replacement(original,observed,confidence)
    assert result==('B+: From 6.7 to 7.1;' if accepted else None)
    assert verified_label_replacement('B+: From 6.7 to 7.1;',observed,confidence) is None


@pytest.mark.parametrize('original,observed,accepted',[
    ('B* quy đổi thành 3,5;','B+ quy đổi thành 3,5;',True),
    ('Ct maps to 2.5 points.','C+ maps to 2.5 points.',True),
    ('Dy=1.25','D-=1.25',True),
    ('B* quy đổi thành 3,5;','B+ quy đổi thành 4,0;',False),
    ('B* quy đổi thành 3,5;','C+ quy đổi thành 3,5;',False),
    ('B* see footnote 3.5','B+ see footnote 3.5',False),
    ('B*','B+',False),
    ('B*: 3.5 and 4.0','B+: 3.5 and 4.0',False),
])
def test_scalar_grade_symbol_requires_a_printed_mapping_and_unchanged_numbers(original,observed,accepted):
    from campusai.ingestion.ocr_symbols import verified_label_replacement
    result=verified_label_replacement(original,observed,.96)
    assert result==(original.replace(original[1],observed[1],1) if accepted else None)


@pytest.mark.parametrize('observed,confidence,box,accepted',[
    ('B+',.97,[101,100,121,115],True),
    ('B+',.94,[101,100,121,115],False),
    ('C+',.99,[101,100,121,115],False),
    ('B+',.99,[180,100,200,115],False),
    ('B+',.99,[101,125,121,140],False),
    ('B+ 7.0',.99,[101,100,121,115],False),
])
def test_isolated_glyph_must_be_exactly_the_same_leading_printed_label(observed,confidence,box,accepted):
    from campusai.ingestion.ocr_symbols import verified_isolated_label_replacement
    original='B* maps to 3.25 points.'
    result=verified_isolated_label_replacement(original,observed,confidence,[100,100,240,118],box)
    assert result==('B+ maps to 3.25 points.' if accepted else None)


def test_split_label_reader_never_adopts_misread_neighbouring_numbers():
    from campusai.ingestion.ocr_symbols import RasterLabelVerifier,validate_symbol_review
    from campusai.ingestion.ocr_assets import RAPIDOCR_SHA256
    class Reader(RasterLabelVerifier):
        def _load(self):self.identity={'package':'rapidocr-onnxruntime1.4.4','model_sha256':dict(RAPIDOCR_SHA256)}
        def _group(self,*args):return [
            {'text':'B+','confidence':.97,'bbox':[101,100,121,115]},
            {'text':'maps to 99.0','confidence':.99,'bbox':[125,100,240,115]}]
        def _lines(self,*args):pytest.fail('A verified leading glyph needs no additional OCR')
    original='B* maps to 3.25 points.'
    changed,_,audit=Reader().refine(None,original,[{'text':original,'bbox':[100,100,240,118]}])
    assert changed=='B+ maps to 3.25 points.' and '99' not in changed
    assert audit['corrections'][0]['observed_bbox']==[101,100,121,115]
    validate_symbol_review(audit,[0,0,300,150])
    audit['corrections'][0]['observed_bbox']=[180,100,200,115]
    with pytest.raises(ValueError,match='symbol correction'):validate_symbol_review(audit)


def test_distant_scalar_labels_use_bounded_detection_windows():
    from campusai.ingestion.ocr_symbols import RasterLabelVerifier
    import pymupdf
    class Reader(RasterLabelVerifier):
        windows=[]
        def _image(self,page,box):self.windows.append(box);return None,None
    reader=Reader();reader.engine=lambda data:([],None)
    page=SimpleNamespace(derotation_matrix=pymupdf.Matrix(1,1))
    assert reader._group(page,[[10,y,140,y+15] for y in [0,60,120,180]])==[]
    assert len(reader.windows)==2 and all(b[3]-b[1]<=160 for b in reader.windows)


@pytest.fixture
def legacy_symbol_cache(tmp_path):
    import hashlib,json,pymupdf
    from campusai.schemas import Document
    from campusai.ingestion import pipeline
    from campusai.ingestion.chunker import make_chunks
    from campusai.ingestion.metadata_detector import METADATA_VERSION
    from campusai.ingestion.tesseract_worker import RENDER_POLICY
    source=tmp_path/'manual.pdf';store=tmp_path/'store'
    with pymupdf.open() as image:
        image.new_page().insert_text((40,60),'B+ maps to 3.25 points.')
        pixels=image[0].get_pixmap().tobytes('png')
    with pymupdf.open() as pdf:
        pdf.new_page().insert_text((40,60),'First untouched page 12 months.')
        page=pdf.new_page();page.insert_image(page.rect,stream=pixels)
        pdf.new_page().insert_text((40,60),'Last untouched page 99 units.')
        pdf.save(source)
    doc_id=hashlib.sha256(source.read_bytes()).hexdigest();directory=store/doc_id;directory.mkdir(parents=True)
    pages=[{'page':1,'text':'First untouched page 12 months.'},
           {'page':2,'text':'B* maps to 3.25 points.'},
           {'page':3,'text':'Last untouched page 99 units.'}]
    metadata={'source_hash':doc_id,'source_name':source.name,'parser_version':'tesseract-vie-eng-v1',
        'chunker_version':pipeline.CHUNKER_VERSION,'table_extractor_version':pipeline.TABLE_EXTRACTOR_VERSION,
        'text_coverage_version':pipeline.TEXT_COVERAGE_VERSION,'metadata_detector_version':METADATA_VERSION,
        'coverage_complete':True,'readable_pages':[1,2,3],
        'ocr':{'backend':'tesseract','page_numbers':[2],'model_identity':{'render_policy':RENDER_POLICY}},
        'ocr_pages_sha256':'historical-checkpoint','ocr_resume_identity':{'old':True}}
    doc=Document(doc_id=doc_id,source_path=str(source),page_count=3,language='en',metadata=metadata,
        chunks=make_chunks(pages,doc_id,metadata),tables=[],status='succeeded')
    (directory/'meta.json').write_text(json.dumps(doc.to_dict(),ensure_ascii=False,indent=2),encoding='utf-8')
    parsed='\n\n'.join(f"## Page {p['page']}\n{p['text']}" for p in pages)
    (directory/'parsed.md').write_text(parsed,encoding='utf-8')
    return source,store,doc,parsed


def symbol_cache_reader(calls):
    from campusai.ingestion.ocr_symbols import SYMBOL_POLICY
    from campusai.ingestion.ocr_assets import RAPIDOCR_SHA256
    def reader(path,**options):
        calls.append(options)
        audit={'policy':SYMBOL_POLICY,'status':'checked','model_identity':{
            'package':'rapidocr-onnxruntime1.4.4','model_sha256':dict(RAPIDOCR_SHA256)},
            'corrections':[{'original':'B* maps to 3.25 points.','replacement':'B+ maps to 3.25 points.',
                'observed':'B+ maps to 3.25 points.','confidence':.98,'bbox':[40,40,250,60]}]}
        return SimpleNamespace(pages=[{'page':2,'text':'Unrelated fresh OCR error 77 months.',
            'symbol_review':audit}],model_identity={'unit_test':'source-reader'})
    return reader


def test_cached_symbol_upgrade_reads_only_affected_page_and_preserves_other_source_values(legacy_symbol_cache,monkeypatch):
    from campusai.ingestion import pipeline
    from campusai.ingestion.ocr_symbols import SYMBOL_POLICY
    source,store,old,before=legacy_symbol_cache;calls=[]
    monkeypatch.setattr(pipeline,'_bounded_ocr',symbol_cache_reader(calls))
    monkeypatch.setattr(pipeline,'parse_pdf',lambda *a,**k:pytest.fail('No full PDF extraction'))
    fresh=pipeline.ingest_document(source,store_dir=store,enable_ocr=True,ocr_backend='tesseract')
    text=(store/old.doc_id/'parsed.md').read_text(encoding='utf-8')
    assert fresh.cached and text==before.replace('B*','B+')
    assert len(calls)==1 and calls[0]['page_numbers']==[2] and calls[0]['max_pages']==1
    assert '77 months' not in text and fresh.metadata['ocr_symbol_policy']==SYMBOL_POLICY
    assert 'ocr_pages_sha256' not in fresh.metadata and 'ocr_resume_identity' not in fresh.metadata
    assert not (store/old.doc_id/'symbol-upgrade.json').exists()
    assert pipeline.ingest_document(source,store_dir=store,enable_ocr=True,ocr_backend='tesseract').cached
    assert len(calls)==1


def test_cached_symbol_upgrade_recovers_interrupted_publication_without_repeating_ocr(legacy_symbol_cache,monkeypatch):
    from campusai.ingestion import pipeline
    source,store,old,before=legacy_symbol_cache;calls=[];atomic=pipeline.atomic_text
    monkeypatch.setattr(pipeline,'_bounded_ocr',symbol_cache_reader(calls))
    def fail_metadata(path,*args,**kwargs):
        if path.name=='meta.json':raise OSError('simulated interrupted metadata publication')
        return atomic(path,*args,**kwargs)
    monkeypatch.setattr(pipeline,'atomic_text',fail_metadata)
    with pytest.raises(OSError,match='interrupted'):pipeline.ingest_document(source,store_dir=store,enable_ocr=True,ocr_backend='tesseract')
    assert (store/old.doc_id/'symbol-upgrade.json').is_file()
    monkeypatch.setattr(pipeline,'atomic_text',atomic)
    fresh=pipeline.ingest_document(source,store_dir=store,enable_ocr=True,ocr_backend='tesseract')
    assert fresh.cached and len(calls)==1
    assert (store/old.doc_id/'parsed.md').read_text(encoding='utf-8')==before.replace('B*','B+')
    assert not (store/old.doc_id/'symbol-upgrade.json').exists()


def test_symbol_policy_job_identity_preserves_old_receipts_without_reusing_old_work():
    from campusai.ingestion.background.state import job_identity,accepted_job_identities,normalize_options,_producer_identity
    options=normalize_options({'enable_ocr':True,'ocr_backend':'tesseract'})
    previous=_producer_identity('a'*64,options,current=True,symbol_policy=False)
    assert previous in accepted_job_identities('a'*64,options)
    assert previous!=job_identity('a'*64,options)


@pytest.mark.parametrize('ambiguous',[False,True])
def test_cached_symbol_table_overlay_requires_unique_source_label(legacy_symbol_cache,monkeypatch,ambiguous):
    import json
    from dataclasses import replace
    from campusai.ingestion import pipeline
    from campusai.schemas import Table
    from campusai.retrieval.tokenizer_vi import source_body
    source,store,old,before=legacy_symbol_cache;directory=store/old.doc_id;calls=[]
    if ambiguous:
        before+='\nB* maps to 7.25 points.'
        (directory/'parsed.md').write_text(before,encoding='utf-8')
    table=Table('table',old.doc_id,[2,3] if ambiguous else [2],['Grade','Points'],[['B*','3.25']],{'parser':'heuristic'})
    old=replace(old,tables=[table]);(directory/'meta.json').write_text(json.dumps(old.to_dict()),encoding='utf-8')
    monkeypatch.setattr(pipeline,'_bounded_ocr',symbol_cache_reader(calls))
    fresh=pipeline.ingest_document(source,store_dir=store,enable_ocr=True,ocr_backend='tesseract')
    if ambiguous:
        assert fresh.tables[0].rows==[['B*','3.25']]
        assert (directory/'parsed.md').read_text(encoding='utf-8')==before
        assert fresh.metadata['ocr_symbol_unresolved'][0]['reason']=='ambiguous_table_source_label'
    else:
        assert fresh.tables[0].rows==[['B+','3.25']]
        assert fresh.tables[0].schema['source_symbol_overlay'][0]['page']==2
        assert any('B+' in source_body({'content':c.content}) for c in fresh.chunks if c.content_type=='table')
    assert old.tables[0].rows==[['B*','3.25']],'Never mutate the previous document/table objects'


def test_cached_symbol_upgrade_does_not_correct_an_exact_native_printed_label(legacy_symbol_cache,monkeypatch):
    import json,pymupdf,hashlib
    from dataclasses import replace
    from campusai.ingestion import pipeline
    source,store,old,before=legacy_symbol_cache;directory=store/old.doc_id
    # This control's native PDF really prints the starred label: it must not
    # be interpreted as an OCR error based on a familiar grading convention.
    native=source.with_name('native.pdf')
    with pymupdf.open() as pdf:
        for text in ['First untouched page 12 months.','B* maps to 3.25 points.','Last untouched page 99 units.']:
            pdf.new_page().insert_text((40,60),text)
        pdf.save(native)
    native_id=hashlib.sha256(native.read_bytes()).hexdigest()
    directory.rename(store/native_id);directory=store/native_id
    old=replace(old,doc_id=native_id,source_path=str(native),metadata={**old.metadata,'source_hash':native_id})
    (directory/'meta.json').write_text(json.dumps(old.to_dict()),encoding='utf-8')
    from campusai.ingestion.cached_symbols import upgrade_cached_symbols
    monkeypatch.setattr(pipeline,'_bounded_ocr',lambda *a,**k:pytest.fail('Native printed content must not be OCR-corrected'))
    fresh=upgrade_cached_symbols(old,native,directory,reader=pipeline._bounded_ocr,max_pages=3,
        timeout_seconds=10,data_dir=None,atomic_text=pipeline.atomic_text,table_writer=pipeline._save_table)
    assert (directory/'parsed.md').read_text(encoding='utf-8')==before
    assert not fresh.metadata['ocr_symbol_overlays']


def test_cached_symbol_upgrade_rejects_another_pdf_before_any_read_or_publish(legacy_symbol_cache,tmp_path):
    from campusai.ingestion import pipeline
    from campusai.ingestion.cached_symbols import upgrade_cached_symbols
    source,store,old,before=legacy_symbol_cache;other=tmp_path/'other.pdf'
    other.write_bytes(source.read_bytes()+b'\n% a different original source\n')
    with pytest.raises(ValueError,match='source-bound cache'):
        upgrade_cached_symbols(old,other,store/old.doc_id,reader=lambda *a,**k:pytest.fail('Wrong source must not be OCR-read'),
            max_pages=3,timeout_seconds=10,data_dir=None,atomic_text=pipeline.atomic_text,table_writer=pipeline._save_table)
    assert (store/old.doc_id/'parsed.md').read_text(encoding='utf-8')==before
    assert not (store/old.doc_id/'symbol-upgrade.json').exists()


def test_cached_symbol_upgrade_requires_exact_returned_physical_page_scope(legacy_symbol_cache,monkeypatch):
    from campusai.ingestion import pipeline
    source,store,old,before=legacy_symbol_cache
    monkeypatch.setattr(pipeline,'_bounded_ocr',lambda *a,**k:SimpleNamespace(pages=[{'page':1}],model_identity={}))
    with pytest.raises(ValueError,match='page coverage mismatch'):
        pipeline.ingest_document(source,store_dir=store,enable_ocr=True,ocr_backend='tesseract')
    assert (store/old.doc_id/'parsed.md').read_text(encoding='utf-8')==before
    assert not (store/old.doc_id/'symbol-upgrade.json').exists()


def test_invisible_native_ocr_does_not_hide_a_scan_symbol_upgrade(legacy_symbol_cache,tmp_path):
    import json,hashlib,pymupdf
    from dataclasses import replace
    from campusai.ingestion import pipeline
    from campusai.ingestion.cached_symbols import upgrade_cached_symbols
    source,store,old,before=legacy_symbol_cache;hidden=tmp_path/'hidden.pdf'
    with pymupdf.open(source) as pdf:
        pdf[1].insert_text((40,60),'B* maps to 3.25 points.',render_mode=3)
        pdf.save(hidden)
    doc_id=hashlib.sha256(hidden.read_bytes()).hexdigest()
    directory=store/old.doc_id;directory.rename(store/doc_id);directory=store/doc_id
    old=replace(old,doc_id=doc_id,source_path=str(hidden),metadata={**old.metadata,'source_hash':doc_id})
    (directory/'meta.json').write_text(json.dumps(old.to_dict()),encoding='utf-8')
    calls=[]
    fresh=upgrade_cached_symbols(old,hidden,directory,reader=symbol_cache_reader(calls),max_pages=3,
        timeout_seconds=10,data_dir=None,atomic_text=pipeline.atomic_text,table_writer=pipeline._save_table)
    assert len(calls)==1 and fresh.metadata['ocr_symbol_overlays']
    assert (directory/'parsed.md').read_text(encoding='utf-8')==before.replace('B*','B+')


@pytest.mark.parametrize('previous_state,scheduled',[('succeeded',True),('failed',False),('cancelled',False)])
def test_web_startup_schedules_only_stale_precision_and_preserves_failure_history(legacy_symbol_cache,previous_state,scheduled):
    import json,shutil
    from dataclasses import replace
    from campusai.documents.registry import DocumentRegistry
    from campusai.web_documents import WebDocuments
    source,store,old,_=legacy_symbol_cache
    uploaded=store/'uploads'/old.doc_id/source.name;uploaded.parent.mkdir(parents=True);shutil.copyfile(source,uploaded)
    old=replace(old,source_path=str(uploaded))
    (store/old.doc_id/'meta.json').write_text(json.dumps(old.to_dict()),encoding='utf-8')
    DocumentRegistry(store/'registry.json').add(old)
    rows=[{'document_id':old.doc_id,'source_path':str(uploaded),'state':previous_state,'created_at':1,'ready':True}]
    calls=[]
    defaults={'store_dir':str(store),'index_dir':str(store/'index'),'enable_ocr':True,'progressive_ocr':True,'ocr_backend':'tesseract'}
    app=SimpleNamespace(jobs=None,ingestion_defaults=defaults,query_service=SimpleNamespace(retriever=SimpleNamespace(index_root=store/'index')),
                        jobs_snapshot=lambda:{'jobs':rows})
    documents=WebDocuments(app)  # Disable its thread only for deterministic unit scheduling.
    def submit(path,**options):
        calls.append((path,options));rows.append({'document_id':old.doc_id,'source_path':str(uploaded),'state':'queued','created_at':2,'ready':False})
        return 'new-policy-job'
    app.jobs=SimpleNamespace(submit=submit)
    documents._resume_legacy_ocr();documents._resume_legacy_ocr()
    assert len(calls)==int(scheduled)
    if scheduled:assert calls[0][1]['expected_sha256']==old.doc_id
    documents.documents({})  # A GET must never queue another precision job.
    assert len(calls)==int(scheduled)


def test_optional_symbol_model_loads_once_without_gpu_or_rpc_stdout(monkeypatch,capsys):
    import sys
    from campusai.ingestion import ocr_assets
    from campusai.ingestion.ocr_symbols import RasterLabelVerifier
    calls=[]
    cv_threads=[]
    def factory(**options):
        print('optional native library notice')
        calls.append(options)
        return object()
    monkeypatch.setattr(ocr_assets,'validate_rapidocr_assets',lambda:{'package':'unit-model-identity'})
    monkeypatch.setitem(sys.modules,'rapidocr_onnxruntime',SimpleNamespace(RapidOCR=factory))
    monkeypatch.setitem(sys.modules,'cv2',SimpleNamespace(setNumThreads=cv_threads.append))
    reader=RasterLabelVerifier();reader._load();reader._load()
    assert len(calls)==1 and calls[0]['intra_op_num_threads']==calls[0]['inter_op_num_threads']==1
    assert cv_threads==[1]
    assert all(calls[0][name] is False for name in ['det_use_cuda','cls_use_cuda','rec_use_cuda',
                                                   'det_use_dml','cls_use_dml','rec_use_dml','print_verbose'])
    captured=capsys.readouterr()
    assert not captured.out and 'optional native library notice' in captured.err


def test_raster_label_recovery_is_lazy_bounded_and_keeps_source_words():
    from campusai.ingestion.ocr_symbols import RasterLabelVerifier,validate_symbol_review
    from campusai.ingestion.ocr_assets import RAPIDOCR_SHA256
    class Reader(RasterLabelVerifier):
        loads=0
        def _load(self):
            self.loads+=1
            self.identity={'package':'rapidocr-onnxruntime1.4.4','model_sha256':dict(RAPIDOCR_SHA256)}
        def _group(self,page,boxes):
            return [{'text':'B+: From 6.7 to 7.1;','confidence':.94,'bbox':box} for box in boxes]
        def _lines(self,*args):raise AssertionError('already verified labels must not be retried')
    reader=Reader()
    normal=[{'text':'Ordinary document paragraph.','bbox':[0,0,100,10]}]
    assert reader.refine(None,normal[0]['text'],normal)==(normal[0]['text'],normal,None)
    assert reader.loads==0
    for n in range(3):
        unique=[{'text':f'Bt: From {6+i}.7 to {7+i}.1;','bbox':[0,i*20,100,i*20+10]} for i in range(6)]
        reader._group=lambda page,boxes:[{'text':unique[i]['text'].replace('Bt:','B+:'),
            'confidence':.94,'bbox':box} for i,box in enumerate(boxes)]
        text='\n'.join(r['text'] for r in unique)
        changed,lines,audit=reader.refine(None,text,unique)
        assert len(audit['corrections'])==4
        assert changed.count('B+:')==4 and changed.count('Bt:')==2
        assert [r['text'] for r in lines]==changed.splitlines()
        validate_symbol_review(audit,[0,0,100,110])
    before=reader.loads
    _,_,audit=reader.refine(None,text,unique)
    assert audit['status']=='budget_exhausted' and not audit['corrections'] and reader.loads==before


def test_symbol_recovery_missing_model_or_ambiguous_geometry_preserves_primary_ocr():
    from campusai.ingestion.ocr_symbols import RasterLabelVerifier
    rows=[{'text':'Ct: From 5.2 to 6.1;','bbox':[0,0,100,10]}];text=rows[0]['text']
    reader=RasterLabelVerifier()
    reader._load=lambda:(_ for _ in ()).throw(ImportError('optional reader absent'))
    changed,lines,audit=reader.refine(None,text,rows)
    assert changed==text and lines==rows and audit['status']=='unavailable'
    class WrongLine(RasterLabelVerifier):
        def _load(self):pass
        def _group(self,*args):return [{'text':'C+: From 5.2 to 6.1;','confidence':.98,'bbox':[0,40,100,50]}]
        def _lines(self,*args):return []
    assert WrongLine().refine(None,text,rows)[:2]==(text,rows)
    assert WrongLine().refine(None,text+'\n'+text,rows)==(text+'\n'+text,rows,None)


def test_conflicting_independent_symbol_reads_cannot_be_overridden_by_another_attempt():
    from campusai.ingestion.ocr_symbols import RasterLabelVerifier
    class Conflicting(RasterLabelVerifier):
        def _load(self):pass
        def _group(self,*args):return [
            {'text':f'C{glyph}: From 5.2 to 6.1;','confidence':.97,'bbox':[0,0,100,10]}
            for glyph in ['+','-']]
        def _lines(self,*args):raise AssertionError('conflict is not a missing detection')
    row={'text':'Ct: From 5.2 to 6.1;','bbox':[0,0,100,10]}
    text,lines,audit=Conflicting().refine(None,row['text'],[row])
    assert text==row['text'] and lines==[row] and not audit['corrections']


def test_symbol_audit_rejects_forged_replacement_model_or_bounds():
    from campusai.ingestion.ocr_symbols import SYMBOL_POLICY,validate_symbol_review
    from campusai.ingestion.ocr_assets import RAPIDOCR_SHA256
    audit={'policy':SYMBOL_POLICY,'status':'checked',
           'model_identity':{'package':'rapidocr-onnxruntime1.4.4','model_sha256':dict(RAPIDOCR_SHA256)},
           'corrections':[{'original':'Dt: From 4.2 to 4.9;','replacement':'D+: From 4.2 to 4.9;',
              'observed':'D+: From 4.2 to 4.9;','confidence':.94,'bbox':[0,0,100,10]}]}
    validate_symbol_review(audit,[0,0,100,10])
    invalid=deepcopy(audit);invalid['corrections'][0]['replacement']='D+: From 4.2 to 5.9;'
    with pytest.raises(ValueError):validate_symbol_review(invalid,[0,0,100,10])
    invalid=deepcopy(audit);invalid['model_identity']['model_sha256']={}
    with pytest.raises(ValueError):validate_symbol_review(invalid,[0,0,100,10])
    with pytest.raises(ValueError):validate_symbol_review(audit,[0,0,90,10])


def tracked_index():
    index=DenseIndex();calls=[]
    def encode(texts):
        calls.append(list(texts))
        return HashEmbeddingProvider().encode_documents(texts)
    index._encode=encode
    return index,calls


def test_incremental_vectors_match_full_build_and_encode_only_changed_inputs():
    previous=DenseIndex();previous.build(records(3),document_id='source')
    items=records(5);items[1]['content']='Corrected source paragraph.'
    current,calls=tracked_index();current.build(items,document_id='source',previous=previous)
    full=DenseIndex();full.build(items,document_id='source')
    assert current.vectors==full.vectors
    assert sum(map(len,calls))==3
    assert current.manifest['reused_vectors']==2
    assert current.search('Corrected source')==full.search('Corrected source')
    assert previous.items==records(3)


def test_bm25_optimization_preserves_scores_duplicate_terms_ties_and_filters():
    from campusai.retrieval.bm25_index import BM25Index
    items=[{'chunk_id':'a','content':'alpha beta beta'}, {'chunk_id':'b','content':'alpha gamma'},
           {'chunk_id':'c','content':'delta beta'}]
    index=BM25Index(items,'en');result=index.search('alpha beta')
    assert [row[0] for row in result]==['a','b','c']
    assert [row[1] for row in result]==pytest.approx([1.031416931563752,.5022939549191067,.5022939549191067],abs=1e-15)
    assert index.search('alpha beta',eligible_ids={'b','c'})==result[1:]
    assert not index.search('missing source term',eligible_ids=set())
    assert not index.search('')
    once=index.search('alpha');twice=index.search('alpha alpha')
    assert [row[0] for row in twice]==[row[0] for row in once]
    assert [row[1] for row in twice]==[2*row[1] for row in once]
    assert index.tokens[0][1] is index.tokens[0][2] is index.tokens[2][1]


def test_dense_full_scope_and_filtered_scoring_preserve_rank_and_empty_scope():
    index=DenseIndex();index.build(records(6),document_id='source')
    query=index.encode_query('source paragraph 3')
    full=index.search('',top_k=6,query_vector=query)
    assert index.search('',top_k=6,query_vector=query,eligible_ids={row['chunk_id'] for row in index.items})==full
    allowed={'p2','p4','p6'}
    filtered=index.search('',top_k=6,query_vector=query,eligible_ids=allowed)
    assert [row[0] for row in filtered]==[row[0] for row in full if row[0] in allowed]
    assert dict(filtered)==pytest.approx({key:value for key,value in full if key in allowed},abs=1e-15)
    assert not index.search('',query_vector=query,eligible_ids=set())


def test_temporal_metadata_reuses_only_current_loaded_source_and_observes_replacement(tmp_path,monkeypatch):
    import os
    from pathlib import Path
    from campusai.retrieval.index_builder import build_document_indexes
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.rag.service import CampusAIQueryService
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.schemas import Document,Chunk
    root=tmp_path/'index';ident='a'*64
    document=Document(ident,'source.pdf',1,language='en',metadata={'institution':'Fictional publisher'},
                      chunks=[Chunk('one',ident,1,'Original source paragraph for the selected document.')])
    build_document_indexes(document,root)
    retriever=HybridRetriever(root);retriever.load_document(ident)
    service=CampusAIQueryService(retriever,GroundedAnswerGenerator(None))
    source=root/ident/'bm25.json';original=Path.read_text;reads=[]
    def read(path,*a,**k):
        if path==source:reads.append(True)
        return original(path,*a,**k)
    monkeypatch.setattr(Path,'read_text',read)
    first=service._temporal_documents([ident])
    assert first[0]['items'][0]['content'].endswith('selected document.') and not reads
    assert not service._temporal_documents([ident],{'institution':'another publisher'})
    stat=source.stat();replacement=source.with_name('replacement.json')
    replacement.write_bytes(source.read_bytes().replace(b'Original',b'Modified'))
    os.utime(replacement,ns=(stat.st_atime_ns,stat.st_mtime_ns));replacement.replace(source)
    assert retriever.loaded_document_items(ident) is None
    changed=service._temporal_documents([ident])
    assert changed[0]['items'][0]['content'].startswith('Modified') and reads==[True]
    retriever.remove_document(ident)
    assert retriever.loaded_document_items(ident) is None


def test_progress_metadata_is_updated_without_reencoding_or_reusing_changed_semantics():
    previous=DenseIndex();previous.build(records(2),document_id='source')
    items=records(2)
    for item in items:item['metadata']['coverage_complete']=True
    current,calls=tracked_index();current.build(items,document_id='source',previous=previous)
    assert not calls and current.items==items and current.manifest['reused_vectors']==2
    items=deepcopy(items);items[0]['metadata']['institution']='A different organization'
    changed,calls=tracked_index();changed.build(items,document_id='source',previous=current)
    assert sum(map(len,calls))==1 and changed.manifest['reused_vectors']==1


@pytest.mark.parametrize('change', ['revision','document','corruption'])
def test_reuse_rejects_incompatible_or_corrupt_previous_vectors(change):
    previous=DenseIndex();previous.build(records(2),document_id='source')
    if change=='revision':previous.model_revision='another-revision'
    if change=='document':previous.manifest['document_id']='another-source'
    if change=='corruption':previous.vectors[0][0]=float('nan')
    current,calls=tracked_index();current.build(records(2),document_id='source',previous=previous)
    assert sum(map(len,calls))==2 and current.manifest['reused_vectors']==0


def test_corrupt_numeric_vectors_cannot_be_loaded_even_with_a_matching_checksum(tmp_path):
    index=DenseIndex();index.build(records(1),document_id='source')
    index.vectors[0][0]=float('nan');index.save(tmp_path/'dense.json')
    with pytest.raises(IndexCorruptError):DenseIndex.load(tmp_path/'dense.json')


def test_managed_snapshot_updates_coverage_without_reencoding_and_retains_old_index_on_failure(tmp_path, monkeypatch):
    import threading
    from campusai.schemas import Document,Chunk
    from campusai.ingestion.background.commit import build_indexes
    from campusai.retrieval.index_builder import build_document_indexes
    from campusai.retrieval.bm25_index import BM25Index
    ident='a'*64;job='b'*32;root=tmp_path/'index'
    document=Document(ident,'source.pdf',3,language='en',metadata={'coverage_complete':False},
                      chunks=[Chunk('one',ident,1,'The source policy is unchanged.')])
    manager=SimpleNamespace(_lock=threading.RLock(),_checkpoint=lambda _:None)
    options=normalize_options({'index_dir':root})
    calls=[];original=HashEmbeddingProvider.encode_documents
    def encode(self,texts):calls.append(len(texts));return original(self,texts)
    monkeypatch.setattr(HashEmbeddingProvider,'encode_documents',encode)
    build_indexes(manager,job,document,options,build_document_indexes)
    calls.clear();document.metadata['coverage_complete']=True
    build_indexes(manager,job,document,options,build_document_indexes)
    assert not calls
    assert DenseIndex.load(root/ident/'dense.json').items[0]['metadata']['coverage_complete'] is True
    assert BM25Index.load(root/ident/'bm25.json').items[0]['metadata']['coverage_complete'] is True
    before=(root/ident/'dense.json').read_bytes()
    document.chunks.append(Chunk('two',ident,2,'A new source paragraph.'))
    def fail_after_staging(*args,**kwargs):
        build_document_indexes(*args,**kwargs)
        raise ValueError('job_cancelled')
    with pytest.raises(ValueError,match='job_cancelled'):
        build_indexes(manager,job,document,options,fail_after_staging)
    assert (root/ident/'dense.json').read_bytes()==before
    assert not (root/'.jobs'/job).exists()


def run_progressive(monkeypatch, *, elapsed=1., stalled=False, ocr_elapsed=None):
    remaining=list(range(1,21));batches=[];clock=[0.]
    monkeypatch.setattr(progressive.time,'monotonic',lambda:clock[0])
    monkeypatch.setattr(progressive,'DocumentRegistry',lambda *a:None)
    def ingest(path, *, enable_ocr, **options):
        if enable_ocr:
            batches.append(options['ocr_max_pages']);clock[0]+=elapsed
            if not stalled:del remaining[:options['ocr_max_pages']]
        metadata={'unread_pages':list(remaining)}
        if ocr_elapsed is not None:
            metadata['ocr']={'pages':20-len(remaining),'elapsed_seconds':len(batches)*ocr_elapsed}
        return SimpleNamespace(page_count=20,chunks=[],metadata=metadata)
    manager=SimpleNamespace(_jobs={'job':SimpleNamespace(source_path='source.pdf')},_checkpoint=lambda _:None)
    options=normalize_options({'enable_ocr':True,'ocr_max_pages':16,'ocr_timeout_seconds':120})
    document=progressive.ingest_progressively(manager,'job',options,lambda *a:None,ingest)
    return batches,document


def test_progressive_ocr_keeps_first_snapshot_small_then_amortizes_work(monkeypatch):
    batches,document=run_progressive(monkeypatch)
    assert batches==[2,16,16] and not document.metadata['unread_pages']


def test_slow_ocr_shrinks_batches_and_stalled_ocr_never_retries_automatically(monkeypatch):
    batches,document=run_progressive(monkeypatch,elapsed=80.)
    assert batches[0]==2 and batches[1]==1 and not document.metadata['unread_pages']
    batches,document=run_progressive(monkeypatch,stalled=True)
    assert batches==[2] and len(document.metadata['unread_pages'])==20


def test_registry_or_index_overhead_does_not_create_repeated_tiny_ocr_batches(monkeypatch):
    batches,document=run_progressive(monkeypatch,elapsed=80.,ocr_elapsed=2.)
    assert batches==[2,16,16] and not document.metadata['unread_pages']


def test_progressive_table_cache_is_source_and_visibility_bound_and_does_not_share_tables(tmp_path,monkeypatch):
    from campusai.ingestion import table_extractor as tables
    source=tmp_path/'source.pdf';source.write_bytes(b'first source')
    calls=[]
    def decode(path,doc_id,visibility):
        calls.append((doc_id,deepcopy(visibility)))
        return [{'page':1,'records':[{'rows':[['Header'],['Exact source cell']]}]}]
    monkeypatch.setattr(tables,'_decode_table_page_packets',decode)
    with tables.table_extraction_session():
        first=tables._table_page_packets(source,'source-a',{})
        first[0]['records'][0]['rows'][1][0]='caller changed its own snapshot'
        assert tables._table_page_packets(source,'source-a',{})[0]['records'][0]['rows'][1]==['Exact source cell']
        assert len(calls)==1
        tables._table_page_packets(source,'source-b',{})
        tables._table_page_packets(source,'source-b',{1:[]})
        source.write_bytes(b'a different source with another size')
        tables._table_page_packets(source,'source-b',{1:[]})
        assert len(calls)==4
    tables._table_page_packets(source,'source-b',{1:[]})
    assert len(calls)==5  # Nothing survives this job's session.


def test_table_cache_is_discarded_when_ingestion_fails_and_isolated_across_threads(tmp_path,monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from campusai.ingestion import table_extractor as tables
    source=tmp_path/'source.pdf';source.write_bytes(b'source')
    calls=[];barrier=threading.Barrier(2)
    def decode(*args):
        calls.append(threading.get_ident())
        return [{'page':1}]
    monkeypatch.setattr(tables,'_decode_table_page_packets',decode)
    with pytest.raises(ValueError,match='cancelled'):
        with tables.table_extraction_session():
            tables._table_page_packets(source,'source',{})
            raise ValueError('cancelled')
    assert tables._PACKET_SESSION.get() is None
    def job():
        with tables.table_extraction_session():
            barrier.wait(timeout=2)
            for _ in range(3):tables._table_page_packets(source,'source',{})
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _:job(),range(2)))
    assert len(calls)==3


def test_progressive_reuses_decoding_without_changing_real_table_cells_or_physical_pages(tmp_path,monkeypatch):
    from dataclasses import asdict
    import pymupdf as fitz
    from campusai.ingestion import table_extractor as tables
    source=tmp_path/'table.pdf'
    with fitz.open() as pdf:
        for number in [1,2]:
            page=pdf.new_page(width=400,height=300)
            for y in [40,70,100,130]:page.draw_line((40,y),(340,y))
            for x in [40,240,340]:page.draw_line((x,40),(x,130))
            for index,(name,value) in enumerate([('Item','Value'),(f'Physical page {number}','17'),('Another item','29')]):
                page.insert_text((50,60+30*index),name,fontsize=10)
                page.insert_text((250,60+30*index),value,fontsize=10)
        pdf.save(source)
    expected=[asdict(table) for table in tables._extract_pdfplumber(source,'controlled')]
    assert {tuple(table['pages']) for table in expected}=={(1,),(2,)}
    calls=[];original=tables._decode_table_page_packets
    def decode(*args):calls.append(True);return original(*args)
    monkeypatch.setattr(tables,'_decode_table_page_packets',decode)
    with tables.table_extraction_session():
        for _ in range(3):
            assert [asdict(table) for table in tables._extract_pdfplumber(source,'controlled')]==expected
    assert calls==[True]


def test_preview_publishes_only_read_pages_and_full_ingestion_keeps_later_tables(tmp_path):
    import pymupdf as fitz
    from campusai.ingestion.pipeline import ingest_document
    source=tmp_path/'native.pdf'
    with fitz.open() as pdf:
        for number in range(1,7):
            page=pdf.new_page(width=400,height=300)
            page.insert_text((40,40),f'Native source paragraph on physical page {number}.',fontsize=11)
            if number==6:
                for y in [80,110,140]:page.draw_line((40,y),(340,y))
                for x in [40,240,340]:page.draw_line((x,80),(x,140))
                for index,(name,value) in enumerate([('Unseen table','Value'),('Pending source cell','19')]):
                    page.insert_text((50,100+index*30),name,fontsize=10)
                    page.insert_text((250,100+index*30),value,fontsize=10)
        pdf.save(source)
    options=dict(store_dir=tmp_path/'store',allow_partial=True,ocr_backend='tesseract')
    preview=ingest_document(source,preview_page_limit=4,**options)
    assert preview.page_count==6 and preview.status=='partial'
    assert preview.metadata['readable_pages']==[1,2,3,4]
    assert preview.metadata['unread_pages']==preview.metadata['deferred_pages']==[5,6]
    assert preview.metadata['coverage_complete'] is False
    assert not any(6 in table.pages for table in preview.tables)
    assert not any('Pending source cell' in chunk.content for chunk in preview.chunks)
    complete=ingest_document(source,**options)
    assert complete.status=='succeeded' and complete.metadata['coverage_complete'] is True
    assert complete.metadata['readable_pages']==[1,2,3,4,5,6]
    assert any(6 in table.pages for table in complete.tables)
    cached=ingest_document(source,preview_page_limit=4,**options)
    assert cached.cached and cached.metadata['readable_pages']==[1,2,3,4,5,6]


def test_scan_progressive_first_snapshot_is_two_pages_and_finishes_all_pages(tmp_path,monkeypatch):
    from campusai.ingestion import pipeline
    from campusai.ingestion.ocr import OCRDocument
    from campusai.ingestion.tesseract_worker import RENDER_POLICY
    source=tmp_path/'scan.pdf';source.write_bytes(b'controlled mocked ten-page scan')
    monkeypatch.setattr(pipeline,'validate_pdf',lambda *a,**k:SimpleNamespace(pages=10,warnings=[]))
    monkeypatch.setattr(pipeline,'parse_pdf',lambda *a,**k:[{'page':n,'text':'','requires_ocr':True,'lines_meta':[]} for n in range(1,11)])
    monkeypatch.setattr(pipeline,'extract_tables',lambda *a,**k:[])
    recognized=[];snapshots=[]
    def ocr(*a,**k):
        selected=k['page_numbers'];recognized.extend(selected)
        return OCRDocument([{'page':n,'text':f'Original recognized paragraph on page {n}.','confidence':.95} for n in selected],
                           'tesseract-vie-eng',.95,.1,{'render_policy':RENDER_POLICY})
    monkeypatch.setattr(pipeline,'_bounded_ocr',ocr)
    monkeypatch.setattr(progressive,'build_indexes',lambda manager,job,document,*a:snapshots.append(deepcopy(document)))
    manager=SimpleNamespace(_jobs={'job':SimpleNamespace(source_path=source)},_checkpoint=lambda _:None,_update=lambda *a,**k:None)
    options=normalize_options(dict(store_dir=tmp_path/'store',index_dir=tmp_path/'index',enable_ocr=True,
                                   ocr_backend='tesseract',ocr_max_pages=16))
    complete=progressive.ingest_progressively(manager,'job',options,lambda *a:None,pipeline.ingest_document)
    assert snapshots[0].metadata['readable_pages']==[1,2]
    assert snapshots[0].metadata['coverage_complete'] is False
    assert sorted(recognized)==list(range(1,11)) and len(set(recognized))==len(recognized)
    assert complete.status=='succeeded' and complete.metadata['readable_pages']==list(range(1,11))


@pytest.mark.parametrize('existing',[False,True])
def test_registry_cache_keeps_public_reads_isolated_and_never_reuses_failed_writes(tmp_path,monkeypatch,existing):
    from campusai.documents.registry import DocumentRegistry
    import campusai.documents.registry as module
    path=tmp_path/'registry.json';registry=DocumentRegistry(path)
    def document(name):
        return SimpleNamespace(doc_id=name,to_dict=lambda:{'doc_id':name,'metadata':{'source':'original'}})
    if existing:registry.add(document('first'))
    original_replace=module.os.replace
    def fail(*args):raise OSError('controlled publish failure')
    monkeypatch.setattr(module.os,'replace',fail)
    with pytest.raises(OSError,match='publish failure'):registry.add(document('uncommitted'))
    assert registry.get('uncommitted') is None
    monkeypatch.setattr(module.os,'replace',original_replace)
    other=DocumentRegistry(path);other.add(document('external'))
    assert registry.get('external')['metadata']['source']=='original'
    snapshot=registry.get('external');snapshot['metadata']['source']='caller mutation'
    assert registry.get('external')['metadata']['source']=='original'
    snapshot=registry.list();snapshot[0]['metadata']['source']='list mutation'
    assert all(row['metadata']['source']=='original' for row in registry.list())
    other.remove('external');assert registry.get('external') is None


def test_metadata_readers_reuse_only_committed_writer_snapshots_and_observe_external_changes(tmp_path,monkeypatch):
    import json
    from pathlib import Path
    from campusai.documents.registry import DocumentRegistry
    path=tmp_path/'registry.json';writer=DocumentRegistry(path);reader=DocumentRegistry(path)
    writer.add(SimpleNamespace(doc_id='one',to_dict=lambda:{'doc_id':'one','metadata':{'source':'committed'},'chunks':['large-body']}))
    original=Path.read_text;reads=[]
    def read(target,*a,**k):
        if target==path:reads.append(True)
        return original(target,*a,**k)
    monkeypatch.setattr(Path,'read_text',read)
    snapshot=reader.metadata_get('one')
    assert snapshot['metadata']['source']=='committed' and 'chunks' not in snapshot and not reads
    snapshot['metadata']['source']='caller mutation'
    assert reader.metadata_get('one')['metadata']['source']=='committed'
    path.write_text(json.dumps({'two':{'doc_id':'two','metadata':{'source':'external'}}}),encoding='utf-8')
    assert reader.metadata_get('one') is None
    assert reader.metadata_get('two')['metadata']['source']=='external'
    assert len(reads)==1


def test_manifest_cache_reuses_only_unchanged_files_and_retains_exact_corpus_hash(tmp_path,monkeypatch):
    import json,hashlib,os
    from collections import OrderedDict
    from campusai.retrieval import index_builder as builder
    monkeypatch.setattr(builder,'_DOCUMENT_MANIFESTS',OrderedDict())
    root=tmp_path/'index';document=root/('a'*64);document.mkdir(parents=True)
    dense=document/'dense.json';bm25=document/'bm25.json'
    dense.write_text(json.dumps({'manifest':{'corpus_hash':'source-v1','item_count':2}}),encoding='utf-8')
    bm25.write_bytes(b'source A')
    first=builder._document_manifest(document)
    first['item_count']=900  # Public records cannot alter the cache.
    assert builder._document_manifest(document)['item_count']==2
    before=bm25.stat();replacement=document/'replacement'
    replacement.write_bytes(b'source B');os.utime(replacement,ns=(before.st_atime_ns,before.st_mtime_ns));replacement.replace(bm25)
    second=builder._document_manifest(document)
    assert second['bm25_sha256']==hashlib.sha256(b'source B').hexdigest()
    dense.write_text(json.dumps({'manifest':{'corpus_hash':'source-v2','item_count':3}}),encoding='utf-8')
    third=builder._document_manifest(document)
    assert third['corpus_hash']=='source-v2' and third['item_count']==3
    builder._write_corpus_manifest(root,'a'*64,[],{'model_name':'fixture','model_revision':'1','embedding_dimension':2})
    published=json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    expected=hashlib.sha256(json.dumps([third],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert published['corpus_hash']==expected
    dense.unlink()
    builder._write_corpus_manifest(root,'a'*64,[],{})
    assert json.loads((root/'manifest.json').read_text())['documents']==[]


def test_manifest_cache_is_bounded_and_contains_no_vector_payload(tmp_path,monkeypatch):
    import json
    from collections import OrderedDict
    from campusai.retrieval import index_builder as builder
    monkeypatch.setattr(builder,'_DOCUMENT_MANIFESTS',OrderedDict())
    monkeypatch.setattr(builder,'_DOCUMENT_MANIFEST_LIMIT',2)
    for index in range(3):
        path=tmp_path/str(index);path.mkdir()
        (path/'dense.json').write_text(json.dumps({'manifest':{'item_count':1},'vectors':[[1,2,3]]}))
        builder._document_manifest(path)
    assert len(builder._DOCUMENT_MANIFESTS)==2
    assert all(set(record[1])=={'document_id','corpus_hash','item_count','bm25_sha256'}
               for record in builder._DOCUMENT_MANIFESTS.values())


def test_quiet_default_runs_one_ocr_process_and_cpu_budget_is_bounded(monkeypatch):
    import sys
    from campusai.ingestion import tesseract_process
    from scripts.operations.local_state import configure_cpu_budget
    calls=[]
    monkeypatch.setitem(sys.modules,'torch',SimpleNamespace(set_num_threads=lambda count:calls.append(count)))
    env={}
    assert configure_cpu_budget(env)==2 and calls==[2]
    assert env['TOKENIZERS_PARALLELISM']=='false' and env['OMP_NUM_THREADS']=='2'
    assert tesseract_process._PAGE_WORKER_LIMIT==1
    with pytest.raises(ValueError):configure_cpu_budget({'CAMPUSAI_CPU_THREADS':'100'})


def parallel_setup(monkeypatch,worker):
    import threading
    from campusai.ingestion import tesseract_process as process
    monkeypatch.setattr(process,'_PAGE_WORKER_LIMIT',2)
    monkeypatch.setattr(process,'_PAGE_SLOTS',threading.BoundedSemaphore(2))
    monkeypatch.setattr(process,'_recognize_one',worker)
    return process


def page_result(numbers):
    from campusai.ingestion.ocr import OCRDocument
    return OCRDocument([{'page':n,'text':f'Physical page {n}','confidence':.95,
                        'lines':[{'text':f'Physical page {n}','bbox':[0,0,10,10]}]} for n in numbers],
                       'test-ocr',.95,.1,{'model_sha256':{'test':'pinned'}})


def test_parallel_ocr_keeps_physical_order_layout_and_caller_thread_progress(monkeypatch):
    import threading
    barrier=threading.Barrier(2);threads=set();progress=[]
    def worker(path,numbers,**options):
        threads.add(threading.get_ident());barrier.wait(timeout=2)
        options['progress'](len(numbers),len(numbers))
        return page_result(numbers)
    process=parallel_setup(monkeypatch,worker);selected=[8,3,7,1,6,2,5,4]
    main=threading.get_ident()
    result=process.recognize_pdf('source.pdf',selected,data_dir='models',scale=1.5,timeout_seconds=3,
        progress=lambda done,total:progress.append((threading.get_ident(),done,total)),include_layout=True)
    assert len(threads)==2 and all(ident==main for ident,_,_ in progress)
    assert [page['page'] for page in result.pages]==selected
    assert result.pages==page_result(selected).pages
    assert result.average_confidence==.95 and progress[-1][1:]==(8,8)


def test_parallel_ocr_timeout_keeps_completed_physical_pages(monkeypatch):
    from campusai.ingestion.ocr import OCRLimitExceeded
    def worker(path,numbers,**options):
        if 2 in numbers:raise OCRLimitExceeded('timeout',partial=page_result(numbers[:2]))
        return page_result(numbers)
    process=parallel_setup(monkeypatch,worker)
    with pytest.raises(OCRLimitExceeded) as caught:
        process.recognize_pdf('source.pdf',list(range(1,9)),data_dir='models',scale=1.5,
                              timeout_seconds=3,progress=None)
    assert [page['page'] for page in caught.value.partial.pages]==[1,2,3,4,5,7]


def test_parallel_ocr_cancellation_stops_both_workers_and_preserves_original_error(monkeypatch):
    import time
    processed=[]
    def worker(path,numbers,**options):
        for index,number in enumerate(numbers):
            options['progress'](index,len(numbers));time.sleep(.03);processed.append(number)
        return page_result(numbers)
    process=parallel_setup(monkeypatch,worker)
    def progress(done,total):
        if done:raise ValueError('job_cancelled')
    with pytest.raises(ValueError,match='job_cancelled'):
        process.recognize_pdf('source.pdf',list(range(1,9)),data_dir='models',scale=1.5,
                              timeout_seconds=3,progress=progress)
    assert len(processed)<8


def test_parallel_ocr_honors_global_worker_limit_across_documents(monkeypatch):
    import threading,time
    from concurrent.futures import ThreadPoolExecutor
    active=[0,0];lock=threading.Lock()
    def worker(path,numbers,**options):
        with lock:active[0]+=1;active[1]=max(active)
        try:
            time.sleep(.02)
            return page_result(numbers)
        finally:
            with lock:active[0]-=1
    process=parallel_setup(monkeypatch,worker)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(process.recognize_pdf,'source.pdf',list(range(1,9)),data_dir='models',
            scale=1.5,timeout_seconds=3,progress=None) for _ in range(2)]
        assert all(len(future.result().pages)==8 for future in futures)
    assert active[0]==0 and active[1]<=2


def test_large_ocr_batch_uses_four_bounded_workers_and_preserves_order(monkeypatch):
    import threading
    barrier=threading.Barrier(4);threads=set()
    def worker(path,numbers,**options):
        threads.add(threading.get_ident());barrier.wait(timeout=2)
        return page_result(numbers)
    process=parallel_setup(monkeypatch,worker)
    monkeypatch.setattr(process,'_PAGE_WORKER_LIMIT',4)
    monkeypatch.setattr(process,'_PAGE_SLOTS',threading.BoundedSemaphore(4))
    result=process.recognize_pdf('source.pdf',list(range(1,17)),data_dir='models',scale=1.5,
                                 timeout_seconds=3,progress=None)
    assert len(threads)==4 and result.pages==page_result(list(range(1,17))).pages
    assert result.model_identity['page_workers']==4


def print_image(height=8, *, columns=False, lines=8):
    from PIL import Image,ImageDraw
    image=Image.new('L',(400,400),255);draw=ImageDraw.Draw(image)
    ranges=[(30,170),(230,370)] if columns else [(30,370)]
    for index in range(lines):
        for left,right in ranges:
            for x in range(left,right,6):draw.rectangle((x,20+index*40,x+2,19+index*40+height),fill=0)
    return image


def test_ocr_extra_pixels_target_small_single_column_text_only():
    from campusai.ingestion.tesseract_worker import text_render_scale
    assert text_render_scale(print_image(),1.5)==3.
    assert text_render_scale(print_image(16),1.5)==1.5
    assert text_render_scale(print_image(columns=True),1.5)==1.5
    assert text_render_scale(print_image(lines=3),1.5)==1.5
    assert text_render_scale(print_image(),4.)==4.
    assert text_render_scale(print_image().point(lambda value:170 if value else 20),1.5)==1.5


def test_ocr_grayscale_rerender_keeps_clip_origin_and_original_page():
    import io
    import pymupdf as fitz
    from campusai.ingestion.tesseract_worker import render_page
    image=print_image();stream=io.BytesIO();image.save(stream,format='PNG')
    with fitz.open() as pdf:
        page=pdf.new_page(width=250,height=240)
        region=fitz.Rect(30,20,230,220)
        page.insert_image(region,stream=stream.getvalue())
        pix,rendered,scale=render_page(page,1.5,clip=region)
        assert scale>1.5 and rendered.mode=='L' and pix.n==1
        assert abs(pix.x/scale-region.x0)<1/scale and abs(pix.y/scale-region.y0)<1/scale
        assert list(page.rect)==[0,0,250,240]
        assert len(pdf)==1


def test_ocr_requested_pixel_limit_is_not_bypassed_by_adaptive_scaling():
    import pymupdf as fitz
    from campusai.ingestion.tesseract_worker import render_page
    with fitz.open() as pdf:
        page=pdf.new_page(width=4000,height=4000)
        with pytest.raises(ValueError,match='pixel limit'):render_page(page,1.5)


def test_ocr_coloured_regions_keep_the_original_rgb_pixels_and_resolution():
    import io
    import pymupdf as fitz
    from PIL import Image
    from campusai.ingestion.tesseract_worker import render_page
    image=Image.new('RGB',(200,200),(30,80,130));stream=io.BytesIO();image.save(stream,format='PNG')
    with fitz.open() as pdf:
        page=pdf.new_page(width=100,height=100);page.insert_image(page.rect,stream=stream.getvalue())
        pix,rendered,scale=render_page(page,1.5)
        original=page.get_pixmap(matrix=fitz.Matrix(1.5,1.5),alpha=False,colorspace=fitz.csRGB)
        assert rendered.mode=='RGB' and pix.n==3 and scale==1.5
        assert pix.samples==original.samples


@pytest.mark.parametrize('legacy_policy',[None,'gray-small-print-v3','gray-small-print-symbol-v4','gray-small-print-tail-v5','gray-small-print-tail-relations-v6','gray-small-print-grade-cells-v7'])
def test_new_ocr_policy_reprocesses_legacy_checkpoints_then_reuses_current_results(tmp_path,monkeypatch,legacy_policy):
    import json,hashlib
    from campusai.ingestion import pipeline
    from campusai.ingestion.ocr import OCRDocument
    from campusai.ingestion.tesseract_worker import RENDER_POLICY
    source=tmp_path/'source.pdf';source.write_bytes(b'controlled source identity for the mocked parser')
    store=tmp_path/'store';calls=[]
    monkeypatch.setattr(pipeline,'validate_pdf',lambda *a,**k:SimpleNamespace(pages=1,warnings=[]))
    monkeypatch.setattr(pipeline,'parse_pdf',lambda *a,**k:[{'page':1,'text':'','requires_ocr':True,'lines_meta':[]}])
    monkeypatch.setattr(pipeline,'extract_tables',lambda *a,**k:[])
    def recognize(*a,**k):
        calls.append(True)
        return OCRDocument([{'page':1,'text':f'Readable reference paragraph from recognition pass {len(calls)}.',
                             'confidence':.95}], 'tesseract-vie-eng',.95,.1,{'render_policy':RENDER_POLICY})
    monkeypatch.setattr(pipeline,'_bounded_ocr',recognize)
    options=dict(store_dir=store,enable_ocr=True,ocr_backend='tesseract',allow_partial=True)
    first=pipeline.ingest_document(source,**options)
    meta=store/first.doc_id/'meta.json';pages=meta.with_name('ocr-pages.json')
    saved=json.loads(meta.read_text(encoding='utf-8'));raw=json.loads(pages.read_text(encoding='utf-8'))
    for identity in [saved['metadata']['ocr_resume_identity'],saved['metadata']['ocr']['model_identity'],raw['ocr']['model_identity']]:
        if legacy_policy:identity['render_policy']=legacy_policy
        else:identity.pop('render_policy')
    encoded=json.dumps(raw).encode('utf-8');pages.write_bytes(encoded)
    saved['metadata']['ocr_pages_sha256']=hashlib.sha256(encoded).hexdigest()
    meta.write_text(json.dumps(saved),encoding='utf-8')
    native=pipeline.ingest_document(source,**{**options,'enable_ocr':False})
    assert not native.cached and native.metadata['unread_pages']==[1]
    assert len(calls)==1
    current=pipeline.ingest_document(source,**options)
    assert len(calls)==2 and not current.cached and 'pass 2' in current.chunks[0].content
    assert current.metadata['ocr']['model_identity']['render_policy']==RENDER_POLICY
    cached=pipeline.ingest_document(source,**options)
    assert cached.cached and len(calls)==2


@pytest.mark.parametrize('progressive',[False,True])
def test_upgraded_ocr_upload_has_a_new_identity_without_invalidating_the_old_journal(progressive):
    import json,hashlib
    from campusai.ingestion.background.state import job_identity,accepted_job_identities
    from campusai.ingestion.docling_parser import TEXT_COVERAGE_VERSION
    from campusai.ingestion.table_extractor import TABLE_EXTRACTOR_VERSION
    options=normalize_options({'enable_ocr':True,'ocr_backend':'tesseract','progressive_ocr':progressive})
    prior={key:value for key,value in options.items() if key!='progressive_ocr' or value}
    old=hashlib.sha256(json.dumps({'source_sha256':'c'*64,'options':prior,
        'text_coverage_version':TEXT_COVERAGE_VERSION,'table_extractor_version':TABLE_EXTRACTOR_VERSION},
        sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert old in accepted_job_identities('c'*64,options)
    v3={'source_sha256':'c'*64,'options':prior,'text_coverage_version':TEXT_COVERAGE_VERSION,
        'table_extractor_version':TABLE_EXTRACTOR_VERSION,'ocr_render_policy':'gray-small-print-v3'}
    v3_hash=hashlib.sha256(json.dumps(v3,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert v3_hash in accepted_job_identities('c'*64,options)
    assert job_identity('c'*64,options)!=v3_hash
    v3['ocr_render_policy']='unknown-producer'
    assert hashlib.sha256(json.dumps(v3,sort_keys=True,separators=(',',':')).encode()).hexdigest() not in accepted_job_identities('c'*64,options)
    assert job_identity('c'*64,options)!=old
    assert job_identity('c'*64,options)==job_identity('c'*64,dict(options))


@pytest.mark.parametrize('second_audit',[False,True])
def test_progressive_ocr_keeps_all_image_audits_and_averages_all_completed_pages(tmp_path,monkeypatch,second_audit):
    from campusai.ingestion import pipeline
    from campusai.ingestion.ocr import OCRDocument
    from campusai.ingestion.tesseract_worker import RENDER_POLICY
    source=tmp_path/'source.pdf';source.write_bytes(b'controlled two-page source for the mocked parser')
    monkeypatch.setattr(pipeline,'validate_pdf',lambda *a,**k:SimpleNamespace(pages=2,warnings=[]))
    monkeypatch.setattr(pipeline,'parse_pdf',lambda *a,**k:[{'page':n,'text':'','requires_ocr':True,'lines_meta':[]} for n in [1,2]])
    monkeypatch.setattr(pipeline,'extract_tables',lambda *a,**k:[])
    symbol_review={'policy':'raster-grade-label-v1','status':'unavailable',
                   'model_identity':None,'corrections':[]}
    relation_review={'policy':'raster-comparison-v1','checked_glyphs':2,'corrections':[]}
    cell_review={'policy':'raster-grade-cell-v1','status':'unavailable','checked_cells':1,'model_identity':None,'corrections':[]}
    def recognize(*a,**options):
        number=options['page_numbers'][0];confidence=.8 if number==1 else 1.
        return OCRDocument([{'page':number,'text':f'Recognized source paragraph on physical page {number}.',
            'confidence':confidence,**({'symbol_review':symbol_review} if number==1 else {}),
            **({'relation_review':relation_review} if number==1 else {}),
            **({'grade_cell_review':cell_review} if number==1 else {}),
            **({'image_audit':[{'bbox':[0,0,10,10],'outcome':'recognized'}]}
                                      if number==1 or second_audit else {})}],
            'tesseract-vie-eng',confidence,.1,{'render_policy':RENDER_POLICY})
    monkeypatch.setattr(pipeline,'_bounded_ocr',recognize)
    options=dict(store_dir=tmp_path/'store',enable_ocr=True,ocr_backend='tesseract',allow_partial=True,ocr_max_pages=1)
    partial=pipeline.ingest_document(source,**options)
    assert partial.metadata['ocr']['page_numbers']==[1]
    complete=pipeline.ingest_document(source,**options)
    assert complete.metadata['ocr']['page_numbers']==[1,2]
    assert [row['page'] for row in complete.metadata['ocr']['image_audits']]==([1,2] if second_audit else [1])
    assert complete.metadata['ocr']['symbol_reviews']==[{'page':1,'review':symbol_review}]
    assert complete.metadata['ocr']['relation_reviews']==[{'page':1,'review':relation_review}]
    assert complete.metadata['ocr']['grade_cell_reviews']==[{'page':1,'review':cell_review}]
    assert complete.metadata['ocr']['average_confidence']==.9


@pytest.mark.parametrize('kind',['legacy','current','native','disabled'])
def test_ready_upload_only_bypasses_ingestion_when_its_ocr_policy_is_current(tmp_path,kind):
    import threading
    from campusai.web_documents import WebDocuments,WebError
    from campusai.ingestion.jobs import JobQueueFull
    from campusai.ingestion.tesseract_worker import RENDER_POLICY
    metadata={} if kind=='native' else {'ocr':{'backend':'tesseract','model_identity':
        {'render_policy':RENDER_POLICY} if kind=='current' else {}}}
    calls=[]
    def prepare(*a,**k):
        calls.append(True);raise JobQueueFull('test capacity gate before any file write')
    api=WebDocuments.__new__(WebDocuments)
    api.application=SimpleNamespace(ingestion_defaults={'enable_ocr':kind!='disabled','ocr_backend':'tesseract'},
        jobs=SimpleNamespace(prepare_upload=prepare),jobs_snapshot=lambda:{'jobs':[]})
    api.store=tmp_path;api.uploads=tmp_path/'uploads';api.max_mb=50
    api.lock=threading.RLock()
    api._registry=SimpleNamespace(get=lambda _:{'metadata':metadata})
    api.public_document=lambda _:{'ready':True}
    if kind=='legacy':
        with pytest.raises(WebError) as caught:api._upload(b'%PDF-test','source.pdf',{})
        assert caught.value.code=='ingestion_busy' and calls==[True]
        assert not api.uploads.exists()
    else:
        assert api._upload(b'%PDF-test','source.pdf',{})['duplicate'] is True
        assert not calls


@pytest.mark.parametrize('language',['en','vi'])
@pytest.mark.parametrize('size',[20,24,28])
def test_real_ocr_small_print_keeps_character_error_below_two_percent(language,size,monkeypatch):
    """Optional local integration: pinned OCR assets and a fixed Windows font.

    The reference creates only the source image; the recognizer receives pixels,
    never reference text. Nothing is written to the document library or Git.
    """
    import io,os,unicodedata
    from pathlib import Path
    data=Path(os.environ.get('CAMPUSAI_OCR_TEST_DATA_DIR','.cache/ocr/tessdata_fast'))
    font_path=Path('C:/Windows/Fonts/arial.ttf')
    if not (data/'vie.traineddata').exists() or not font_path.exists():
        pytest.skip('pinned local OCR assets and Windows Arial are required')
    monkeypatch.setenv('OMP_THREAD_LIMIT','1')
    tesserocr=pytest.importorskip('tesserocr')
    import pymupdf as fitz
    from PIL import Image,ImageDraw,ImageFont
    from campusai.ingestion.ocr_assets import validate_tesseract_assets
    from campusai.ingestion.tesseract_worker import render_page
    validate_tesseract_assets(data)
    lines=[(f'Record {n:02d}: minimum workload {110+n} credits; deadline 17 August 2025.' if language=='en' else
            f'Mục {n:02d}: người học cần đạt {110+n} tín chỉ; hạn nộp ngày 17 tháng 8 năm 2025.') for n in range(1,13)]
    image=Image.new('RGB',(2000,1600),'white');draw=ImageDraw.Draw(image)
    for index,line in enumerate(lines):
        draw.text((120,120+index*90),line,font=ImageFont.truetype(str(font_path),size),fill='black')
    stream=io.BytesIO();image.save(stream,format='PNG')
    with fitz.open() as pdf:
        page=pdf.new_page(width=500,height=400);page.insert_image(page.rect,stream=stream.getvalue())
        _,rendered,scale=render_page(page,1.5)
        mode=tesserocr.PSM.SINGLE_BLOCK if scale>1.5*1.05 else tesserocr.PSM.AUTO
        with tesserocr.PyTessBaseAPI(path=str(data),lang='vie+eng',psm=mode,oem=tesserocr.OEM.LSTM_ONLY) as api:
            api.SetImage(rendered);actual=api.GetUTF8Text()
    normalize=lambda text:' '.join(unicodedata.normalize('NFC',text).split())
    expected=normalize('\n'.join(lines));actual=normalize(actual)
    previous=list(range(len(expected)+1))
    for index,char in enumerate(actual,1):
        current=[index]
        for pos,reference in enumerate(expected,1):
            current.append(min(current[-1]+1,previous[pos]+1,previous[pos-1]+(char!=reference)))
        previous=current
    print('CONTROLLED_OCR',language,size,'errors',previous[-1],'reference_characters',len(expected))
    assert previous[-1]/len(expected)<=.02
