"""Read an exact old producer without dropping records or accepting invented ones."""
from dataclasses import asdict
import hashlib
import json
import sqlite3

import pytest

from campusai.ingestion.background.state import (
    IngestionJob, JobStoreUnavailable, accepted_job_identities, job_identity, normalize_options)
from campusai.ingestion.background.journal import JobJournal


def producer(options, **changes):
    return {'source_sha256':'a'*64,'options':options,'text_coverage_version':4,
        'table_extractor_version':'table-v7-vertical-numeric-grid',
        'chunker_version':'structure-v10-running-header-continuity',
        'metadata_detector_version':'source-labelled-v3-field-provenance',
        'ocr_render_policy':'gray-small-print-symbol-v4',
        'ocr_symbol_policy':'raster-grade-label-v2-scalar-fields',**changes}


def identity(payload):
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()


@pytest.mark.parametrize('progressive',[False,True])
def test_exact_old_scalar_producer_is_readable_but_never_current(progressive):
    options=normalize_options({'enable_ocr':True,'ocr_backend':'tesseract','progressive_ocr':progressive})
    old={k:v for k,v in options.items() if k!='progressive_ocr' or v}
    digest=identity(producer(old))
    assert digest in accepted_job_identities('a'*64,options)
    assert digest!=job_identity('a'*64,options)


@pytest.mark.parametrize('field,value',[
    ('source_sha256','b'*64),('text_coverage_version',0),
    ('table_extractor_version','unrecognized-grid'),('chunker_version','unrecognized-chunker'),
    ('metadata_detector_version','unrecognized-metadata'),('ocr_render_policy','unrecognized-render'),
    ('ocr_symbol_policy','unrecognized-symbol'),
])
def test_modified_old_producer_is_not_accepted(field,value):
    options=normalize_options({'enable_ocr':True,'ocr_backend':'tesseract','progressive_ocr':True})
    assert identity(producer(options,**{field:value})) not in accepted_job_identities('a'*64,options)


@pytest.mark.parametrize('change',[{'enable_ocr':False},{'ocr_backend':'rapidocr'},{'ocr_backend':'vietocr'}])
def test_old_tesseract_format_cannot_authorize_other_recognition_modes(change):
    options=normalize_options({'enable_ocr':True,'ocr_backend':'tesseract','progressive_ocr':True,**change})
    assert identity(producer(options)) not in accepted_job_identities('a'*64,options)


@pytest.mark.parametrize('state',['succeeded','failed','cancelled'])
def test_real_journal_load_preserves_exact_historical_terminal_payload(tmp_path,state):
    options=normalize_options({'enable_ocr':True,'ocr_backend':'tesseract','progressive_ocr':True})
    job=IngestionJob('c'*32,str((tmp_path/'original.pdf').resolve()),state=state,
        source_sha256='a'*64,document_id='a'*64,identity=identity(producer(options)))
    path=tmp_path/'jobs.sqlite3';journal=JobJournal(path)
    journal.save(job,options)
    with sqlite3.connect(path) as connection:before=connection.execute('SELECT * FROM jobs').fetchall()
    try:
        loaded=journal.load_and_recover()
        assert len(loaded)==1 and asdict(loaded[0][0])==asdict(job) and loaded[0][1]==options
        with sqlite3.connect(path) as connection:assert connection.execute('SELECT * FROM jobs').fetchall()==before
    finally:journal.close()


def test_changed_journal_identity_stays_unreadable(tmp_path):
    options=normalize_options({'enable_ocr':True,'ocr_backend':'tesseract','progressive_ocr':True})
    job=IngestionJob('c'*32,str((tmp_path/'original.pdf').resolve()),state='succeeded',
        source_sha256='a'*64,identity=identity(producer(options,ocr_symbol_policy='unknown')))
    journal=JobJournal(tmp_path/'jobs.sqlite3');journal.save(job,options)
    try:
        with pytest.raises(JobStoreUnavailable,match='unreadable'):journal.load_and_recover()
    finally:journal.close()
