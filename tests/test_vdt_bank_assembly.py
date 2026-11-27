import copy
import hashlib
import json

import pymupdf
import pytest

from scripts.evaluation.assemble_bank import assemble


@pytest.fixture
def inputs(tmp_path):
    with pymupdf.open() as pdf:
        page=pdf.new_page()
        page.insert_text((40,40),'Source-owned original evidence for a fictional academic policy. '*3)
        raw=pdf.tobytes()
    (tmp_path/'original.pdf').write_bytes(raw)
    manifest={'sources':[dict(id='dev',split='development',filename='original.pdf',
        sha256=hashlib.sha256(raw).hexdigest()),dict(id='held',split='holdout',
        filename='original.pdf',sha256=hashlib.sha256(raw).hexdigest())]}
    seed=dict(aliases={'A':'dev','B':'held'},cases=[dict(id='new',question='What does the source say?',
        group='FACT',facts=['A source-owned rule.'],refs=[['A',1]])])
    return seed,manifest,tmp_path,tmp_path,'development'


def test_separate_inference_rows_have_no_gold_fields(inputs):
    questions,gold=assemble(*inputs)
    assert set(questions[0])=={'id','conversation_id','turn','question','selected_sources'}
    assert 'required_facts' in gold[0] and 'required_facts' not in questions[0]
    assert questions[0]['selected_sources']==['dev']
    ref=gold[0]['evidence'][0]
    with pymupdf.open(inputs[2]/'original.pdf') as pdf:
        text=pdf[0].get_text()
    assert ref['span_sha256']==hashlib.sha256(text.encode()).hexdigest()
    assert ref['char_end']==len(text) and ref['page']==1


def test_cross_split_source_cannot_enter_gold(inputs):
    inputs[0]['cases'][0]['refs']=[['B',1]]
    with pytest.raises(ValueError,match='source_split_leakage'):assemble(*inputs)


def test_replaced_original_pdf_cannot_enter_bank(inputs):
    (inputs[2]/'original.pdf').write_bytes(b'changed source')
    with pytest.raises(ValueError,match='source_hash_mismatch'):assemble(*inputs)


@pytest.mark.parametrize('number',[0,2,True])
def test_invalid_physical_page_is_rejected(inputs,number):
    inputs[0]['cases'][0]['refs']=[['A',number]]
    with pytest.raises(ValueError,match='invalid_source_page'):assemble(*inputs)


def test_duplicate_ids_are_rejected(inputs):
    inputs[0]['cases']*=2
    with pytest.raises(ValueError,match='question_gold_identity_mismatch'):assemble(*inputs)


def test_missing_intermediate_conversation_turn_is_rejected(inputs):
    inputs[0]['cases'][0].update(conversation_id='session',turn=2)
    with pytest.raises(ValueError,match='conversation_turns_invalid'):assemble(*inputs)


def test_quarantine_preserves_original_inputs_and_excludes_before_scoring(inputs):
    original=copy.deepcopy(inputs[0])
    questions,gold=assemble(*inputs,quarantine=['new'])
    assert questions==gold==[] and inputs[0]==original


def test_prior_question_with_answer_field_is_rejected(inputs):
    prior_q,prior_g=assemble(*inputs)
    prior_q[0]['expected_answer']='Must never be sent'
    seed=copy.deepcopy(inputs[0]);seed['cases']=[]
    with pytest.raises(ValueError,match='question_fields_not_inference_safe'):
        assemble(seed,*inputs[1:],prior_questions=prior_q,prior_gold=prior_g)


def test_prior_gold_cannot_smuggle_holdout_evidence(inputs):
    prior_q,prior_g=assemble(*inputs)
    prior_g[0]['evidence'][0]['source_id']='held'
    seed=copy.deepcopy(inputs[0]);seed['cases']=[]
    with pytest.raises(ValueError,match='source_split_leakage'):
        assemble(seed,*inputs[1:],prior_questions=prior_q,prior_gold=prior_g)


@pytest.mark.parametrize('change',['partial','source','page','text'])
def test_unbound_ocr_authoring_view_never_becomes_evidence(inputs,change):
    with pymupdf.open() as pdf:
        pdf.new_page();raw=pdf.tobytes()
    (inputs[2]/'original.pdf').write_bytes(raw)
    digest=hashlib.sha256(raw).hexdigest();inputs[1]['sources'][0]['sha256']=digest
    text='Authoring transcription only'
    transcript=dict(source_sha256=digest,complete=True,engine_version='fixture',scale=2.5,
        pages=[dict(page=1,text=text,text_sha256=hashlib.sha256(text.encode()).hexdigest(),render_sha256='r')])
    if change=='partial':transcript['complete']=False
    if change=='source':transcript['source_sha256']='other'
    if change=='page':transcript['pages'][0]['page']=2
    if change=='text':transcript['pages'][0]['text']='altered'
    (inputs[3]/'dev.json').write_text(json.dumps(transcript),encoding='utf-8')
    with pytest.raises(ValueError,match='unbound_or_partial|ocr_page_binding|ocr_text_hash'):
        assemble(*inputs)
