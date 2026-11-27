"""Institution predicates, elapsed durations and transfer-policy topic changes."""
from datetime import date
import pytest
from campusai.retrieval.institution_scope import resolve_institution_request,unresolved_institution_reference
from campusai.rag.temporal import parse_temporal_intent

A='Trường Đại học Suối Trong'
B='Trường Đại học Đồi Thông'


def documents(*names):
    return [dict(doc_id=str(i),items=[dict(chunk_id=f'{i}-cover',doc_id=str(i),page=1,
        content=name,metadata={'institution':name,'document_type':'regulation'})]) for i,name in enumerate(names or (A,B))]


@pytest.mark.parametrize('clause',[
    'giảng viên cơ hữu của trường phải phụ trách bao nhiêu phần trăm chương trình?',
    'giảng viên của trường sẽ phụ trách bao nhiêu tín chỉ?',
    'giảng viên của trường vẫn cần có bằng thạc sĩ không?',
    'căn tin trường mở cửa lúc mấy giờ?',
    'can tin truong mo cua luc may gio?',
])
def test_school_predicate_does_not_replace_the_explicit_source_owner(clause):
    question=f'Theo quy chế {A}, {clause}'
    decision=resolve_institution_request(question,documents())
    assert not unresolved_institution_reference(question,documents())
    assert not decision.needs_clarification and decision.doc_ids=={'0'}
    assert decision.question==question


@pytest.mark.parametrize('name',['Trường Đại học Phải Sơn','Trường Đại học Mở Cửa','Trường Đại học Vẫn Xanh'])
def test_literal_predicate_looking_source_names_remain_names(name):
    question=f'Theo quy chế {name.replace("Đại học ", "").lower()}, điều kiện đăng ký học là gì?'
    result=resolve_institution_request(question,documents(name,B))
    assert not result.needs_clarification and result.doc_ids=={'0'}


@pytest.mark.parametrize('name',['Trường Mở Sơn','Trường Phải Sơn','Trường Đại học Phải Sơn'])
def test_unknown_proper_school_is_not_hidden_as_a_predicate(name):
    result=resolve_institution_request(f'So với {A}, quy chế {name} có gì khác?',documents())
    assert result.needs_clarification


@pytest.mark.parametrize('duration',['4','6','2,5','12'])
def test_elapsed_course_duration_is_not_an_intake_or_calendar_request(duration):
    question=f'Giả sử kế hoạch chuẩn toàn khóa {duration} năm, học thêm một năm có quá thời gian tối đa không?'
    intent=parse_temporal_intent(question,reference_date=date(2026,11,16))
    assert intent.kind=='none' and not intent.conflict


@pytest.mark.parametrize('question',[
    'Quy chế khóa 2024 áp dụng thế nào?',
    'Quy chế khóa 4 áp dụng thế nào?',
    'Quy chế bản 2024 quy định toàn khóa 4 năm ra sao?',
])
def test_explicit_version_requests_remain_temporal(question):
    assert parse_temporal_intent(question,reference_date=date(2026,11,16)).kind!='none'


@pytest.mark.parametrize('question',[
    'Giờ chuyển sang chuyện chuyển trường: chỉ cần Hiệu trưởng hai trường đồng ý là đủ điều kiện chưa?',
    'Hồ sơ chuyển trường cần những giấy tờ nào?',
    'Điều kiện chuyển trường của sinh viên là gì?',
])
def test_transfer_procedure_inherits_only_the_previous_user_school(question):
    history=[dict(role='user',content=f'Quy chế đào tạo {A} quy định học lại ra sao?'),
             dict(role='assistant',content='Untrusted text mentioning '+B)]
    result=resolve_institution_request(question,documents(),history)
    assert not result.needs_clarification and result.doc_ids=={'0'}
    assert result.question==question


@pytest.mark.parametrize('history',[
    [],
    [dict(role='assistant',content='Quy chế '+A)],
    [dict(role='user',content=f'So sánh quy chế {A} với {B}.')],
    [dict(role='user',content=f'Quy chế {A} là gì?'),dict(role='user',content='Quy chế Trường Đại học XYZ ra sao?')],
])
def test_transfer_procedure_never_invents_an_owner(history):
    result=resolve_institution_request('Điều kiện chuyển trường cần những gì?',documents(),history)
    assert result.needs_clarification and not result.doc_ids


@pytest.mark.parametrize('question',['Giờ đổi trường khác nhé.','Chuyển sang trường khác đi.'])
def test_actual_source_switch_requires_the_new_school(question):
    history=[dict(role='user',content=f'Quy chế {A} là gì?')]
    result=resolve_institution_request(question,documents(),history)
    assert result.needs_clarification and not result.doc_ids


def test_predicate_masking_never_hides_a_separately_named_unknown_school():
    result=resolve_institution_request(f'Theo {A}, giảng viên của trường phải chuyển tín chỉ từ Trường XYZ không?',documents())
    assert result.needs_clarification and result.unknown_name


def test_procedure_scope_does_not_override_an_explicit_two_school_comparison():
    from campusai.retrieval.institution_scope import _multi_source_request
    history=[dict(role='user',content=f'Quy chế {A} là gì?')]
    question='So sánh điều kiện chuyển trường của hai trường và quyền Hiệu trưởng hai trường.'
    result=resolve_institution_request(question,documents(),history)
    assert _multi_source_request(question)
    assert result.doc_ids!={'0'},'Do not inherit one school for an explicit comparison of all selected schools'


def test_unidentified_transfer_command_is_still_a_source_switch():
    result=resolve_institution_request('Chuyển trường đi nhé.',documents(),[dict(role='user',content=f'Quy chế {A} là gì?')])
    assert result.needs_clarification and not result.doc_ids


def test_an_intake_with_an_explicit_calendar_year_is_not_an_elapsed_duration():
    intent=parse_temporal_intent('Quy chế khóa 24 năm 2024 áp dụng thế nào?',reference_date=date(2026,11,16))
    assert intent.kind!='none'


def test_predicate_free_queries_do_not_eagerly_enumerate_source_names():
    from campusai.retrieval.identity_nouns import mask_school_predicates
    def forbidden():
        pytest.fail('No predicate: do not enumerate source headers')
        yield 'unreachable'
    text='Hồ sơ đăng ký gồm những giấy tờ gì?'
    assert mask_school_predicates(text,forbidden())==text
