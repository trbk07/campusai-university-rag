"""An unknown grade cell needs two pixel-bound readers, never a grade lookup."""
import copy
import pytest

IDENTITY={'package':'rapidocr-onnxruntime1.4.4'}


def example():
    text='Table 3: Course assessment\nINDEX LETTER GRADE RANGE VALUE\n1 One 9.1 - 12 A 4.2\n2 Two 7.2 - 9.0 B 3.1\n3 Group 5.3 - 7.1 @ 2.4'
    lines=[dict(text=line,bbox=[0,i*24,280,i*24+18]) for i,line in enumerate(text.splitlines())]
    symbol=dict(text='@',bbox=[180,98,191,111],confidence=.92)
    observations=[dict(text='H',confidence=.99,bbox=[179,97,192,112])]
    isolated=dict(text='H',confidence=.94,bbox=[180,98,191,111],raster_sha256='a'*64)
    return text,lines,[symbol],observations,isolated


def recover(text,lines,symbols,observations,isolated,**options):
    from campusai.ingestion.ocr_grade_cells import recover_cells
    from campusai.ingestion.ocr_assets import RAPIDOCR_SHA256
    identity={**IDENTITY,'model_sha256':dict(RAPIDOCR_SHA256)}
    return recover_cells(text,lines,symbols,lambda box:(observations,identity),lambda box:isolated,**options)


@pytest.mark.parametrize('letter',['A','D','H','P','Z'])
def test_unknown_cell_can_be_any_independently_read_letter_with_all_other_bytes_preserved(letter):
    text,lines,symbols,observed,isolated=example();before=copy.deepcopy(lines)
    observed[0]['text']=isolated['text']=letter
    updated,layout,audit=recover(text,lines,symbols,observed,isolated)
    assert updated==text.replace('@',letter) and lines==before
    assert layout[-1]['text']==lines[-1]['text'].replace('@',letter)
    assert audit['checked_cells']==1 and len(audit['corrections'])==1


@pytest.mark.parametrize('variant',[
    'no_letter_header','no_caption','not_a_row_run','missing_primary','duplicate_primary',
    'outside_line','weak_primary','weak_detector','weak_isolated','reader_disagreement',
    'neighboring_cell','split_modifier','two_detector_choices','nan_confidence',
    'duplicate_row_text','skip_prior_change','budget','unknown_char_remains',
])
def test_ambiguous_or_unbound_readings_preserve_primary_text(variant):
    text,lines,symbols,observed,isolated=example();options={}
    if variant=='no_letter_header':text=text.replace('LETTER GRADE','MONEY AMOUNT');lines[1]['text']=lines[1]['text'].replace('LETTER GRADE','MONEY AMOUNT')
    if variant=='no_caption':text=text.replace('Table 3:','Notes:');lines[0]['text']=lines[0]['text'].replace('Table 3:','Notes:')
    if variant=='not_a_row_run':text=text.replace('2 Two','7 Two');lines[3]['text']=lines[3]['text'].replace('2 Two','7 Two')
    if variant=='missing_primary':symbols=[]
    if variant=='duplicate_primary':symbols=symbols*2
    if variant=='outside_line':symbols[0]['bbox']=[281,122,290,135]
    if variant=='weak_primary':symbols[0]['confidence']=.5
    if variant=='weak_detector':observed[0]['confidence']=.97
    if variant=='weak_isolated':isolated['confidence']=.89
    if variant=='reader_disagreement':isolated['text']='J'
    if variant=='neighboring_cell':observed[0]['bbox']=[230,121,243,136]
    if variant=='split_modifier':observed[0]['text']=isolated['text']='H+'
    if variant=='two_detector_choices':observed=observed*2
    if variant=='nan_confidence':observed[0]['confidence']=float('nan')
    if variant=='duplicate_row_text':text+='\n'+lines[-1]['text']
    if variant=='skip_prior_change':options['skip_lines']=[lines[-1]['text']]
    if variant=='budget':options['limit']=0
    if variant=='unknown_char_remains':observed[0]['text']=isolated['text']='@'
    updated,_,audit=recover(text,lines,symbols,observed,isolated,**options)
    assert updated==text and not audit['corrections']


def test_protocol_rejects_fact_changes_or_unbound_glyphs():
    from campusai.ingestion.ocr_grade_cells import validate_cell_review
    text,lines,symbols,observed,isolated=example()
    updated,_,audit=recover(text,lines,symbols,observed,isolated)
    assert validate_cell_review(audit,[0,0,300,180],updated)==audit
    for fault in ['numbers','confidence','offset','outside','identity','reader','raster','count']:
        bad=copy.deepcopy(audit);row=bad['corrections'][0]
        if fault=='numbers':row['replacement']=row['replacement'].replace('2.4','9.4')
        if fault=='confidence':row['observations'][0]['confidence']=True
        if fault=='offset':row['offset']=0
        if fault=='outside':row['primary']['bbox']=[301,2,310,10]
        if fault=='identity':bad['model_identity']['package']='unknown-reader'
        if fault=='reader':row['observations'][1]['text']='Q'
        if fault=='raster':row['raster_sha256']='not a source digest'
        if fault=='count':bad['checked_cells']=0
        with pytest.raises(ValueError):validate_cell_review(bad,[0,0,300,180],updated)


@pytest.mark.parametrize('version',['structure-v11-literal-clock-rows','structure-v12-captioned-numeric-rows'])
def test_previous_comparison_ocr_jobs_remain_readable_after_the_grade_cell_policy(version):
    from campusai.ingestion.background import state
    options=state.normalize_options(dict(enable_ocr=True,ocr_backend='tesseract'))
    previous=state._producer_identity('e'*64,options,current=True,chunker_version=version,
        render_policy='gray-small-print-tail-relations-v6')
    assert previous!=state.job_identity('e'*64,options)
    assert previous in state.accepted_job_identities('e'*64,options)


def test_optional_reader_failure_preserves_all_original_source_text():
    from campusai.ingestion.ocr_grade_cells import recover_cells
    text,lines,symbols,_,_=example()
    def unavailable(_):raise RuntimeError('controlled unavailable local reader')
    updated,layout,audit=recover_cells(text,lines,symbols,unavailable,unavailable)
    assert updated==text and layout==lines and audit['status']=='unavailable' and not audit['corrections']


def test_protocol_cannot_transfer_a_valid_glyph_proof_to_an_unrelated_table():
    from campusai.ingestion.ocr_grade_cells import validate_cell_review
    text,lines,symbols,observed,isolated=example()
    updated,_,audit=recover(text,lines,symbols,observed,isolated)
    with pytest.raises(ValueError):validate_cell_review(audit,[0,0,300,180],updated.replace('LETTER GRADE','MONEY AMOUNT'))
