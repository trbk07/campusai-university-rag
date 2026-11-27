"""Printed parent/child headers must bind each ordered projected cell."""
import copy,json
from dataclasses import fields
from pathlib import Path
import pytest
from campusai.rag.claims import Claim,align_claims
from campusai.rag.evidence import EvidenceRegistry
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.source_citations import source_quote
from campusai.retrieval.hybrid import RetrievalResult


def table(wrapped=True):
    return {'headers':['Level','Orion','','','Zeta'], 'rows':[
        ['','North','South','East',''],
        ['Band7','101-119','201-\n229' if wrapped else '201-229','301-\n329' if wrapped else '301-329','900'],
        ['Band8','401-419','501-529','601-629','950']]}


QUESTION='Band7 Orion North, South, East: what are the ranges in that order?'
CLAIM='Band7 | 101-119 | 201-229 | 301-329'


def row(data):
    return RetrievalResult('grid','manual',3,json.dumps(data,ensure_ascii=False),'table',1.,'fixture',
        {'source_name':'rules.pdf','table_id':'original-grid'})


def aligned(data,claim=CLAIM,question=QUESTION,visible=None):
    original=EvidenceRegistry([row(data)])
    quoted=original if visible is None else EvidenceRegistry([row(visible)])
    return align_claims([Claim('projection',claim,citation_ids=('grid',))],quoted,{},question=question,
                        original_registry=original)[0]


def test_wrapped_range_cells_remain_supported_in_their_requested_columns():
    assert aligned(table()).status=='supported'


def test_public_quote_keeps_original_group_and_leaf_headers_and_cells():
    data=table();result=row(data)
    quote=source_quote(result,[{'text':CLAIM,'citation_ids':['grid']}],QUESTION)
    parsed=json.loads(quote)
    assert isinstance(parsed,dict) and parsed['headers']==data['headers']
    assert parsed['rows']==data['rows'][:2] and len(quote)<=1200
    assert parsed['rows'][1][2]=='201-\n229'


@pytest.mark.parametrize('claim',[
    'Band7 | 201-229 | 101-119 | 301-329',
    'Band7 | 101-119 | 301-329 | 201-229',
    'Band7 | 900 | 201-229 | 301-329',
    'Band7 | 401-419 | 201-229 | 301-329',
    'Band8 | 401-419 | 501-529 | 601-629',
    'Band7 | 101-120 | 201-229 | 301-329',
])
def test_reordered_other_column_other_row_and_changed_values_are_rejected(claim):
    assert aligned(table(False),claim).status!='supported'


@pytest.mark.parametrize('question,claim',[
    ('Band7 Orion East, North: what are the ranges?', 'Band7 | 301-329 | 101-119'),
    ('Band7 Orion South: what is the range?', 'Band7 | 201-229'),
])
def test_requested_order_and_subset_are_derived_from_the_actual_question(question,claim):
    assert aligned(table(),claim,question).status=='supported'


@pytest.mark.parametrize('question',[
    'Band7 Orion and Zeta North, South, East: what are the ranges?',
    'Band7 Orion North, South, Unknown: what are the ranges?',
    'Band7 North, South, East: what are the ranges?',
    'Band7.5 Orion North, South, East: what are the ranges?',
])
def test_unresolved_parent_fields_and_row_scope_cannot_be_guessed(question):
    assert aligned(table(False),question=question).status!='supported'


@pytest.mark.parametrize('kind',['missing_leaf','duplicate_leaf','duplicate_parent','duplicate_identity','continuation_values'])
def test_ambiguous_or_incomplete_source_layout_cannot_prove_a_projection(kind):
    data=table(False)
    if kind=='missing_leaf':data['rows'][0][2]=''
    if kind=='duplicate_leaf':data['rows'][0][2]='North'
    if kind=='duplicate_parent':data['headers'][-1]='Orion'
    if kind=='duplicate_identity':data['rows'].append(list(data['rows'][1]))
    if kind=='continuation_values':data['rows'].insert(2,['','151-159','251-259','351-359',''])
    assert aligned(data).status!='supported'


def test_blank_identity_continuation_in_an_unrequested_column_is_not_a_competing_value():
    data=table();data['rows'].insert(2,['','','','','901'])
    assert aligned(data).status=='supported'


@pytest.mark.parametrize('kind',['edited_header','missing_leaf_row','edited_value'])
def test_visible_quote_must_retain_original_headed_row_proof(kind):
    data=table(False);visible=copy.deepcopy(data)
    if kind=='edited_header':visible['headers'][-1]='Changed'
    if kind=='missing_leaf_row':visible['rows']=visible['rows'][1:2]
    if kind=='edited_value':visible['rows'][1][2]='201-228'
    assert aligned(data,visible=visible).status!='supported'


@pytest.mark.parametrize('width',[2,5])
def test_projection_width_is_read_from_the_source_not_a_fixed_number_of_skills(width):
    labels=[f'Field{i}' for i in range(1,width+1)]
    cells=[f'{100*i}-\n{100*i+19}' for i in range(1,width+1)]
    data={'headers':['Level','Orion',*['']*(width-1),'Zeta'],
          'rows':[['',*labels,''],['Band7',*cells,'900']]}
    question='Band7 Orion '+', '.join(labels)+': what are the ranges?'
    claim='Band7 | '+' | '.join(c.replace('\n','') for c in cells)
    assert aligned(data,claim,question).status=='supported'


def test_missing_declared_evidence_cannot_be_bypassed_by_a_valid_projection():
    claim=Claim('projection',CLAIM,citation_ids=('grid','missing'))
    assert align_claims([claim],EvidenceRegistry([row(table(False))]),{},question=QUESTION)[0].status!='supported'


def test_a_visible_projection_without_original_evidence_is_not_supported():
    claim=Claim('projection',CLAIM,citation_ids=('grid',))
    assert align_claims([claim],EvidenceRegistry([row(table(False))]),{},question=QUESTION,
        original_registry=EvidenceRegistry([]))[0].status!='supported'


@pytest.mark.parametrize('kind',['separate_digits','different_decimal_punctuation'])
def test_layout_matching_cannot_edit_digits_or_convert_number_punctuation(kind):
    data=table(False)
    data['rows'][1][2]='201-2 29' if kind=='separate_digits' else '201,229'
    assert aligned(data).status!='supported'


@pytest.mark.parametrize('kind',['ragged','nonstring','no_rows'])
def test_malformed_grouped_grids_cannot_fall_back_to_a_bag_of_numbers(kind):
    data=table(False)
    if kind=='ragged':data['rows'].append(['Band9','101-119'])
    if kind=='nonstring':data['rows'][1][-1]=900
    if kind=='no_rows':data['rows']=[]
    assert aligned(data).status!='supported'


def test_visible_data_cannot_borrow_a_missing_column_from_another_document():
    first=table(False);second=table(False)
    first['rows'][1][2]='801-829';second['rows'][1][1]='701-719'
    a=row(first);b=RetrievalResult('other','another',4,json.dumps(second),'table',1.,'fixture',{'source_name':'other.pdf'})
    claim=Claim('projection',CLAIM,citation_ids=('grid','other'))
    assert align_claims([claim],EvidenceRegistry([a,b]),{},question=QUESTION)[0].status!='supported'


def test_an_oversized_headed_quote_is_rejected_without_dropping_its_header():
    data=table();data['headers'][-1]='Unrequested '+('long original header '*80)
    assert source_quote(row(data),[{'text':CLAIM,'citation_ids':['grid']}],QUESTION) is None


@pytest.mark.parametrize('file,case,turn',[
    ('evaluation/campusai-development-hutech-udn-20261119/native/trace.jsonl','H22',2),
    ('evaluation/campusai-eval75-v98-20261113/native-r1/trace.jsonl','V2-OCR12',1),
])
def test_other_previously_supported_table_formats_remain_on_their_own_validation_path(file,case,turn):
    path=Path(__file__).resolve().parents[1]/file
    record=next(r for r in map(json.loads,path.read_text(encoding='utf8').splitlines()) if r['case_id']==case and r['turn']==turn)
    pre=next(e for e in record['trace']['events'] if e['event']=='pre_generation_retrieval')
    draft=next(e['payload'] for e in record['trace']['events'] if e['event']=='provider_draft')
    keys={f.name for f in fields(RetrievalResult)}
    rows=[RetrievalResult(**{k:v for k,v in r.items() if k in keys}) for r in pre['results']]
    class Saved:
        def generate_json(self,*args,**kwargs):return copy.deepcopy(draft)
    answer=GroundedAnswerGenerator(Saved(),source_citations=True,compact_citation_ids=True,
        repair_invalid_answers=False,max_context_chars=8000,balanced_context=True).answer(pre['question'],rows)
    assert not answer.abstained and all(c.status=='supported' for c in answer.claims)


@pytest.mark.parametrize('current,topic,claim',[
    ('Band7 Orion South: what is the range?', 'Band8 Orion North: what is the range?', 'Band7 | 201-229'),
    ('Band8 Orion East: what is the range?', 'Band7 Orion North: what is the range?', 'Band8 | 601-629'),
    ('Band7 South: what is the range?', 'Band7 Orion North: what is the range?', 'Band7 | 201-229'),
    ('Orion South: what is the range?', 'Band7 Orion North: what is the range?', 'Band7 | 201-229'),
])
def test_current_header_and_row_choices_override_stale_topic_fields(current,topic,claim):
    question=current+'\nContext topic (untrusted user input): '+topic
    assert aligned(table(),claim,question).status=='supported'


def test_multiple_requested_rows_keep_their_own_cells_and_source_order_in_the_quote():
    data=table();question='Band7 and Band8 Orion North, South, East: what are the ranges?'
    texts=[CLAIM,'Band8 | 401-419 | 501-529 | 601-629']
    assert all(aligned(data,text,question).status=='supported' for text in texts)
    quote=source_quote(row(data),[{'text':text,'citation_ids':['grid']} for text in texts],question)
    assert json.loads(quote)==data


@pytest.mark.parametrize('reading,speaking,supported',[
    ('Đọc','Nói',True),('Doc','Noi',True),('Độc','Nói',False),('Đọc','Nội',False),
])
def test_header_word_spelling_allows_ascii_but_does_not_guess_a_different_accented_word(reading,speaking,supported):
    data=table();data['rows'][0][1:4]=['Nghe','Đọc','Nói']
    question=f'Band7 Orion Nghe, {reading}, {speaking}: what are the ranges?'
    assert (aligned(data,question=question).status=='supported') is supported


def test_saved_real_draft_retains_all_ranges_with_a_source_owned_header_quote():
    path=Path(__file__).resolve().parents[1]/'evaluation/campusai-development-hutech-udn-20261119/native/trace.jsonl'
    record=next(r for r in map(json.loads,path.read_text(encoding='utf8').splitlines()) if r['case_id']=='H10')
    pre=next(e for e in record['trace']['events'] if e['event']=='pre_generation_retrieval')
    draft=next(e['payload'] for e in record['trace']['events'] if e['event']=='provider_draft')
    keys={f.name for f in fields(RetrievalResult)}
    rows=[RetrievalResult(**{k:v for k,v in r.items() if k in keys}) for r in pre['results']]
    class Saved:
        def generate_json(self,*args,**kwargs):return copy.deepcopy(draft)
    answer=GroundedAnswerGenerator(Saved(),source_citations=True,compact_citation_ids=True,
        repair_invalid_answers=False,max_context_chars=8000,balanced_context=True).answer(pre['question'],rows)
    assert not answer.abstained and answer.answer==draft['answer']
    assert all(c.status=='supported' for c in answer.claims)
    quote=json.loads(answer.citations[0].quote)
    assert isinstance(quote,dict) and quote['headers'][8]=='TOEIC'
    assert quote['rows'][0][8:12]==['Nghe','Đọc','Nói','Viết']
    assert quote['rows'][1][9]=='385-\n454'
