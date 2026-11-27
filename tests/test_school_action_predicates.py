import pytest
from campusai.retrieval.institution_scope import resolve_institution_request, unresolved_institution_reference

NAME = 'Trường Đại học Rừng Tràm'

def docs(name=NAME):
    return [dict(doc_id='one', items=[dict(doc_id='one', chunk_id='cover', page=1,
        content=name, metadata={'institution':name,'document_type':'regulation'})])]

@pytest.mark.parametrize('predicate', [
    'tính số ngày xử lý thế nào', 'tính điểm trung bình ra sao',
    'tính học phí theo cách nào', 'xác định thời hạn nộp đơn ra sao',
    'tinh so tin chi the nao', 'xac dinh ty le mien giam ra sao',
])
def test_school_action_is_not_a_second_school(predicate):
    question = f'Theo {NAME}, trường {predicate}?'
    assert not unresolved_institution_reference(question, docs())
    result = resolve_institution_request(question, docs())
    assert not result.needs_clarification and result.doc_ids == {'one'}
    assert result.question == question

@pytest.mark.parametrize('name', ['Trường Tính Số Ngày', 'Trường Đại học Tính Điểm', 'Trường XYZ'])
def test_unknown_proper_school_names_still_need_confirmation(name):
    assert resolve_institution_request(f'Theo {NAME}, so với {name} thì học phí thế nào?', docs()).needs_clarification

def test_source_attested_action_looking_name_is_protected():
    name = 'Trường Đại học Tính Số Ngày'
    result = resolve_institution_request('Theo trường tính số ngày, học phí thế nào?', docs(name))
    assert not result.needs_clarification and result.doc_ids == {'one'}

def test_ordinary_school_action_does_not_select_one_of_two_sources():
    other = dict(doc_id='two', items=[dict(doc_id='two',chunk_id='other',page=1,
        content='Trường Đại học Bờ Tre',metadata={'institution':'Trường Đại học Bờ Tre','document_type':'regulation'})])
    result = resolve_institution_request('Theo quy chế đào tạo, trường tính số ngày xử lý hồ sơ thế nào?', docs()+[other])
    assert result.needs_clarification and not result.doc_ids
