import json
import pytest
from campusai.rag.context import resolve_query
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.service import CampusAIQueryService
from campusai.rag.observation import observe

A='TRƯỜNG ĐẠI HỌC HẢI ĐĂNG MIỀN ĐÔNG'
B='WESTERN INSTITUTE OF METEOROLOGY'

def documents():
    return [dict(doc_id=str(i),items=[dict(chunk_id=str(i)+'-cover',doc_id=str(i),page=1,
        content=name,metadata={'institution':name,'document_type':'regulation'})]) for i,name in enumerate([A,B])]

class Model:
    def __init__(self, result):self.result=result;self.calls=[]
    def generate_json(self,prompt,**kwargs):
        self.calls.append((prompt,kwargs));return self.result
    def close(self):pass

def decision(model, question, history):
    resolved=resolve_query(question,history=history)
    service=CampusAIQueryService(object(),GroundedAnswerGenerator(model),confirm_institution_scope=True)
    try:return service._institution_request(resolved.resolved,documents(),history),resolved
    finally:service.close()

def confirmed(reference='ưu',role='predicate'):
    return dict(role=role,reference=reference)

@pytest.mark.parametrize('predicate',['ưu tiên','thẩm định','cân nhắc','lựa chọn','xử lý'])
def test_explicit_prior_user_source_is_available_for_predicate_disambiguation(predicate):
    history=[dict(role='user',content=f'Theo {A}, hồ sơ học bổng cần những điều kiện gì?'),
             dict(role='assistant',content='UNTRUSTED_ASSISTANT')]
    question=f'Sau đó trường {predicate} hồ sơ thế nào?'
    model=Model(confirmed(predicate.split()[0]))
    result,resolved=decision(model,question,history)
    assert result.doc_ids=={'0'} and not result.needs_clarification
    assert question in result.question
    if model.calls:
        assert 'UNTRUSTED_ASSISTANT' not in model.calls[0][0]
        assert json.loads(model.calls[0][0].split('\n')[-1])['prior_user_institution']==A
        assert model.calls[0][1]['schema']['properties']['role']

@pytest.mark.parametrize('response',[
    confirmed(role='institution'),confirmed(role='unknown'),dict(confirmed(),candidate_id='c1'),
    confirmed(reference='INVENTED'),
])
def test_predicate_confirmation_cannot_choose_wrong_source_or_guess_name(response):
    result,_=decision(Model(response),'Sau đó trường ưu tiên hồ sơ thế nào?',[
        dict(role='user',content=f'Theo {A}, điều kiện học bổng là gì?')])
    assert result.needs_clarification and not result.doc_ids

def test_assistant_only_source_cannot_establish_prior_owner():
    result,_=decision(Model(confirmed()),'Sau đó trường ưu tiên hồ sơ thế nào?',[
        dict(role='user',content='Hồ sơ cần giấy tờ gì?'),dict(role='assistant',content=A)])
    assert result.needs_clarification and not result.doc_ids

def test_prior_comparison_cannot_establish_one_owner():
    result,_=decision(Model(confirmed()),'Sau đó trường ưu tiên hồ sơ thế nào?',[
        dict(role='user',content=f'So sánh học bổng của {A} và {B}.')])
    assert result.needs_clarification and not result.doc_ids

def test_fresh_unknown_school_is_not_hidden_by_an_earlier_user_source():
    result,_=decision(Model(confirmed()),'Theo Trường ZYX, học bổng cần hồ sơ gì?',[
        dict(role='user',content=f'Theo {A}, học bổng cần hồ sơ gì?')])
    assert result.needs_clarification and not result.doc_ids

def test_current_other_school_cannot_be_masked_as_a_predicate():
    result,_=decision(Model(confirmed(role='institution')),'Sau đó trường zyx ưu tiên hồ sơ thế nào?',[
        dict(role='user',content=f'Theo {A}, học bổng cần hồ sơ gì?')])
    assert result.needs_clarification and not result.doc_ids

def test_alias_observation_is_request_local_and_retains_raw_identity_result():
    events=[]
    with observe(events.append):
        decision(Model(confirmed()),'Sau đó trường ưu tiên hồ sơ thế nào?',[
            dict(role='user',content=f'Theo {A}, học bổng cần hồ sơ gì?')])
    draft=next(e for e in events if e['event']=='institution_alias_draft')
    assert draft['payload']==confirmed() and 'schema' in draft and 'prompt' in draft

def test_scope_does_not_cross_an_institution_clarification_boundary():
    from campusai.retrieval.institution_scope import resolve_institution_request
    history=[dict(role='user',content=f'Theo {A}, điều kiện học bổng là gì?'),
        dict(role='assistant',content=resolve_institution_request('Điều kiện học bổng?',documents()).clarification())]
    result,_=decision(Model(confirmed()),'Sau đó trường ưu tiên hồ sơ thế nào?',history)
    assert result.needs_clarification and not result.doc_ids

def test_predicate_cache_is_bound_to_prior_explicit_user_institution():
    model=Model(confirmed())
    service=CampusAIQueryService(object(),GroundedAnswerGenerator(model),confirm_institution_scope=True)
    try:
        for name,ident,candidate in [(A,'0','c0'),(B,'1','c1')]:
            history=[dict(role='user',content=f'Theo {name}, điều kiện học bổng là gì?')]
            question=resolve_query('Sau đó trường ưu tiên hồ sơ thế nào?',history=history).resolved
            model.result=confirmed()
            result=service._institution_request(question,documents(),history)
            assert result.doc_ids=={ident} and not result.needs_clarification
        assert len(model.calls)==2
    finally:service.close()

def test_dependent_middle_turn_keeps_the_original_user_owner():
    history=[dict(role='user',content=f'Theo {A}, điều kiện học bổng là gì?'),
             dict(role='assistant',content='UNTRUSTED_ONE'),
             dict(role='user',content='Vậy đợt sau cũng áp dụng như vậy à?'),
             dict(role='assistant',content='UNTRUSTED_TWO')]
    result,_=decision(Model(confirmed()),'Sau đó trường ưu tiên hồ sơ thế nào?',history)
    assert result.doc_ids=={'0'} and not result.needs_clarification
