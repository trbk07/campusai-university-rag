import copy
import json
import pytest
from campusai.rag.claims import Claim,align_claims
from campusai.rag.evidence import EvidenceRegistry
from campusai.rag.grounding import GroundedAnswerGenerator,validate_citation
from campusai.rag.source_citations import source_quote
from campusai.retrieval.hybrid import RetrievalResult


QUESTION='For Scientific methods, give the course code, credits, lecture, practice, self study and total periods.'
VALUES='3 | 43 | 7 | 86 | 136'


def table():
    return dict(headers=['No.','Course code','Course name','Description','Workload','','','','','Prerequisites','',''],rows=[
        ['','','','','Credits','Lecture (periods)','Practice (periods)','Self study (periods)','Total (periods)','Prior','Before','Parallel'],
        ['1','ABST\n.413','Scientific methods\n(Research methods)','Concepts and practical applications','3','43','7','86','136','None','',''],
        ['2','ABST.414','Scientific methods laboratory','Experimental practice','2','20','10','40','70','ABST.413','','']])


def result(data):
    return RetrievalResult('source','guide',4,json.dumps(data,ensure_ascii=False),'table',1.,'fixture',{})


def status(data,text,shown=None,question=QUESTION):
    original=EvidenceRegistry([result(data)])
    visible=original if shown is None else EvidenceRegistry([result(shown)])
    return align_claims([Claim('fields',text,citation_ids=('source',))],visible,{},question=question,original_registry=original)[0].status


@pytest.mark.parametrize('code',['ABST.413','ABST .413','ABST\n.413'])
@pytest.mark.parametrize('serial',['','1 | '])
def test_code_and_name_bind_a_complete_ordered_numeric_group(code,serial):
    data=table();text=serial+code+' | Scientific methods | '+VALUES
    quote=source_quote(result(data),[dict(text=text,citation_ids=['source'])],QUESTION)
    assert quote is not None
    shown=json.loads(quote)
    assert shown['headers']==data['headers'] and shown['rows']==data['rows'][:2]
    assert status(data,text,shown)=='supported'
    assert validate_citation(dict(chunk_id='source',page=4,quote=quote),result(data)).valid


def test_code_name_and_projected_values_survive_the_full_generation_validator():
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer='Scientific methods has code ABST.413, 3 credits, 43 lecture periods, 7 practice periods, 86 self study periods and 136 total periods.',
                confidence='high',abstained=False,citations=[dict(chunk_id='source')],
                claims=[dict(claim_id='fields',text='ABST .413 | Scientific methods | '+VALUES,citation_ids=['source'])])
    answer=GroundedAnswerGenerator(Draft(),source_citations=True,repair_invalid_answers=False).answer(QUESTION,[result(table())],'en')
    assert not answer.abstained and len(answer.citations)==1
    assert all(claim.status=='supported' for claim in answer.claims)


@pytest.mark.parametrize('change',[
    'code','name','digits','serial','order','value','other_row','extra_value','duplicate',
    'visible_header','visible_leaf','visible_value','missing_leaf','duplicate_leaf','continuation','prefix_name',
])
def test_identified_projection_requires_the_same_original_record_and_field_order(change):
    data=table();text='ABST.413 | Scientific methods | '+VALUES;shown=None;question=QUESTION
    if change=='code':text=text.replace('ABST.413','ABST.414')
    if change=='name':text=text.replace('Scientific methods','Scientific methods laboratory')
    if change=='digits':text=text.replace('ABST.413','ABST.4 13')
    if change=='serial':text='2 | '+text
    if change=='order':text=text.replace('43 | 7','7 | 43')
    if change=='value':text=text.replace('86','87')
    if change=='other_row':text=text.replace(VALUES,'2 | 20 | 10 | 40 | 70')
    if change=='extra_value':text+=' | 999'
    if change=='duplicate':data['rows'].append(copy.deepcopy(data['rows'][1]))
    if change=='visible_header':shown=copy.deepcopy(data);shown['headers'][4]='Other group'
    if change=='visible_leaf':shown=copy.deepcopy(data);shown['rows'][0][5]='Lecture (credits)'
    if change=='visible_value':shown=copy.deepcopy(data);shown['rows'][1][5]='44'
    if change=='missing_leaf':data['rows'][0][7]=''
    if change=='duplicate_leaf':data['rows'].insert(0,list(data['rows'][0]))
    if change=='continuation':data['rows'].insert(2,['','','','','','','','87','','','',''])
    if change=='prefix_name':question=QUESTION.replace('Scientific methods','OtherScientific methods')
    assert status(data,text,shown,question)!='supported'
