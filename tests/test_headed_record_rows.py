import copy
import json
import pytest
from campusai.rag.claims import Claim,align_claims
from campusai.rag.evidence import EvidenceRegistry
from campusai.rag.source_citations import source_quote
from campusai.retrieval.hybrid import RetrievalResult


def grid():
    return dict(headers=['No.','Course code','Course name','Description','Workload','','','','Prerequisite',''],rows=[
        ['','','','','Credits','Lecture (periods)','Self study (periods)','Total (periods)','Prior','Parallel'],
        ['1','ZX\nR.417','Data structures\n(DS)','Foundations and applications','4','52','104','156','None',''],
        ['2','R418','Discrete mathematics','Mathematical foundations','2','31','62','93','None','']])


QUESTION='For Data structures, how many credits and self study periods are listed?'
FULL='1 | ZXR.417 | Data structures (DS) | Foundations and applications | 4 | 52 | 104 | 156 | None'
GROUP='Data structures | 4 | 52 | 104 | 156'


def result(data):
    return RetrievalResult('grid','manual',7,json.dumps(data,ensure_ascii=False),'table',1.,'fixture',{})


def verdict(data,text,visible=None,question=QUESTION):
    original=EvidenceRegistry([result(data)])
    shown=original if visible is None else EvidenceRegistry([result(visible)])
    return align_claims([Claim('record',text,citation_ids=('grid',))],shown,{},question=question,original_registry=original)[0].status


@pytest.mark.parametrize('text',[FULL,GROUP,FULL+' |  |', '| '+FULL+' |  | '])
def test_source_owned_serial_code_name_and_grouped_columns_keep_the_exact_row(text):
    data=grid()
    quote=source_quote(result(data),[dict(text=text,citation_ids=['grid'])],QUESTION)
    assert quote is not None
    visible=json.loads(quote)
    assert visible['headers']==data['headers'] and visible['rows']==data['rows'][:2]
    assert verdict(data,text,visible)=='supported'


def test_line_wraps_in_prose_are_spaces_while_wrapped_alphanumeric_code_is_one_cell():
    data=grid()
    data['rows'][1][2]='Data\nstructures\n(DS)'
    data['rows'][1][3]='Foundations and\napplications'
    quote=source_quote(result(data),[dict(text=FULL,citation_ids=['grid'])],QUESTION)
    assert quote is not None and verdict(data,FULL,json.loads(quote))=='supported'


@pytest.mark.parametrize('kind',[
    'duplicate_identity','wrong_code','digits_split','edited_units','edited_visible_cell',
    'missing_visible_header','different_original_header','other_group','continuation','entity_prefix',
    'missing_source_leaf','duplicate_leaf','different_accent','oversized_quote',
])
def test_record_proof_cannot_borrow_or_rewrite_source_cells(kind):
    import copy
    data=grid();visible=None;text=GROUP;question=QUESTION
    if kind=='duplicate_identity':data['rows'].append(list(data['rows'][1]))
    if kind=='wrong_code':text=FULL.replace('ZXR.417','ZXR.418')
    if kind=='digits_split':data['rows'][1][1]='ZXR.4 17';text=FULL
    if kind=='edited_units':visible=copy.deepcopy(data);visible['rows'][0][2]='Self study credits'
    if kind=='edited_visible_cell':visible=copy.deepcopy(data);visible['rows'][1][6]='105'
    if kind=='missing_visible_header':visible=copy.deepcopy(data);visible['rows']=visible['rows'][1:]
    if kind=='different_original_header':visible=copy.deepcopy(data);visible['headers'][4]='Different group'
    if kind=='other_group':text='Data structures | None | None'
    if kind=='continuation':data['rows'].insert(2,['','','','','','','105','','',''])
    if kind=='entity_prefix':question=QUESTION.replace('Data structures','OtherData structures')
    if kind=='missing_source_leaf':data['rows'][0][6]=''
    if kind=='duplicate_leaf':data['rows'].insert(0,list(data['rows'][0]))
    if kind=='different_accent':text=GROUP.replace('Data','Dáta')
    if kind=='oversized_quote':data['rows'][1][3]='very long source '*100
    if kind=='oversized_quote':
        assert source_quote(result(data),[dict(text=text,citation_ids=['grid'])],question) is None
    else:
        assert verdict(data,text,visible,question)!='supported'


@pytest.mark.parametrize('text',[
    'Data structures | 104 | 52 | 4 | 156',
    'Data structures | 4 | 52 | 105 | 156',
    'Data structures | 2 | 31 | 62 | 93',
    'Discrete mathematics | 2 | 31 | 62 | 93',
    'Data structures | 4 | 52 | 104 | 156 | 999',
    FULL.replace('ZXR.417','ZXR.418'),
    FULL.replace('4 | 52','4 | 53'),
])
def test_reordered_wrong_row_modified_and_unproved_cells_cannot_pass(text):
    assert verdict(grid(),text)!='supported'


@pytest.mark.parametrize('mutation',['header','leaf','value','duplicate','missing'])
def test_visible_quote_and_original_must_prove_the_same_source_record(mutation):
    data=grid();visible=copy.deepcopy(data)
    if mutation=='header':visible['headers'][4]='Different workload'
    if mutation=='leaf':visible['rows'][0][6]='Lecture (periods)'
    if mutation=='value':visible['rows'][1][6]='105'
    if mutation=='duplicate':data['rows'].append(copy.deepcopy(data['rows'][1]))
    if mutation=='missing':visible['rows']=visible['rows'][1:]
    assert verdict(data,GROUP,visible)!='supported'


def test_a_different_group_cannot_be_named_as_workload():
    assert verdict(grid(),GROUP,question='For Data structures, what are the prior and parallel prerequisites?')!='supported'


def test_separate_digit_cells_cannot_be_joined_as_layout_whitespace():
    data=grid();data['rows'][1][6]='10 4'
    assert verdict(data,GROUP)!='supported'


def test_quote_size_guard_remains_effective():
    data=grid();data['rows'][1][3]='Original long source '+('detail '*250)
    assert source_quote(result(data),[dict(text=GROUP,citation_ids=['grid'])],QUESTION) is None
