"""Administrative roles and relative school descriptions are not new names."""
import unicodedata

import pytest

from campusai.retrieval.institution_scope import (
    resolve_institution_request, unresolved_institution_reference,
)

A='Trường Đại học Suối Trong'
B='Trường Đại học Đồi Thông'


def documents(*names):
    return [dict(doc_id=str(i),items=[dict(chunk_id=f'{i}-cover',doc_id=str(i),page=1,
        content=name,metadata={'institution':name,'document_type':'regulation'})])
        for i,name in enumerate(names or (A,B))]


@pytest.mark.parametrize('role',[
    'trưởng khoa','Trưởng khoa','TRƯỞNG KHOA','trưởng bộ môn',
    'trưởng phòng','trưởng ban','trưởng đơn vị','phó trưởng khoa',
    'truong khoa','truong bo mon','truong phong','truong ban',
])
def test_administrator_is_not_a_school_in_an_explicit_source_question(role):
    question=f'Theo quy chế {A}, {role} có quyền duyệt hồ sơ đăng ký học không?'
    for text in [question,unicodedata.normalize('NFD',question)]:
        assert not unresolved_institution_reference(text,documents())
        result=resolve_institution_request(text,documents())
        assert not result.needs_clarification and result.doc_ids=={'0'}
        assert result.question==text,'Identity masking must not alter retrieval or generation text'


@pytest.mark.parametrize('description',[
    'trường đang theo học','trường đang học','trường hiện theo học',
    'trường hiện đang học','trường theo học','truong dang theo hoc',
])
def test_relative_school_description_does_not_override_an_explicit_owner(description):
    question=f'Theo quy chế {A}, hồ sơ đăng ký học nộp cho {description} có gì?'
    assert not unresolved_institution_reference(question,documents())
    result=resolve_institution_request(question,documents())
    assert not result.needs_clarification and result.doc_ids=={'0'}
    assert result.question==question


@pytest.mark.parametrize('description',['trưởng khoa','trường đang theo học','truong khoa'])
def test_a_role_does_not_choose_an_owner_when_multiple_schools_are_selected(description):
    result=resolve_institution_request(f'Quy chế đăng ký học yêu cầu {description} duyệt hồ sơ không?',documents())
    assert result.needs_clarification and not result.unknown_name and not result.doc_ids


@pytest.mark.parametrize('name',[
    'Trường Đại học Khoa Sơn','Trường Đại học Phòng Vân','Trường Đại học Đang Theo Học',
    'Trường Đại học Trưởng Khoa','Trường Đại học Trưởng Phòng',
])
def test_role_looking_source_names_are_still_names_even_when_written_lowercase(name):
    query_name=name.replace('Trường Đại học ','Trường ',1) if 'Trưởng' not in name else name
    question=f'Theo quy chế {query_name.lower()}, đăng ký học cần điều kiện gì?'
    result=resolve_institution_request(question,documents(name,B))
    assert not result.needs_clarification and result.doc_ids=={'0'}


@pytest.mark.parametrize('name',[
    'Trường Khoa Sơn','Trường Đang Theo Học','Trường Đại học Trưởng Khoa',
])
def test_unknown_proper_name_is_not_hidden_by_a_role_heuristic(name):
    question=f'So với {A}, quy chế đăng ký học tại {name} khác gì?'
    assert resolve_institution_request(question,documents()).needs_clarification


def test_unknown_separately_named_school_remains_visible_after_masking_a_role():
    question=f'Theo {A}, trưởng khoa có duyệt chuyển tín chỉ từ Trường XYZ không?'
    result=resolve_institution_request(question,documents())
    assert result.needs_clarification and result.unknown_name


def test_relative_description_retains_prior_user_scope_and_ignores_assistant_school():
    history=[dict(role='user',content=f'Theo {A}, điều kiện đăng ký học là gì?'),
             dict(role='assistant',content='Untrusted answer mentioning '+B)]
    question='Trường đang theo học có giới hạn đăng ký học bao nhiêu tín chỉ?'
    from campusai.rag.context import resolve_query
    resolved=resolve_query(question,history=history)
    result=resolve_institution_request(resolved.resolved,documents(),resolved.history)
    assert not result.needs_clarification and result.doc_ids=={'0'}


def test_ordinary_questions_do_not_eagerly_scan_source_headers_for_role_masking():
    from campusai.retrieval.identity_nouns import mask_academic_roles
    def forbidden():
        pytest.fail('No role trigger: do not scan document titles')
        yield 'unreachable'
    question='Hồ sơ đăng ký gồm những giấy tờ gì?'
    assert mask_academic_roles(question,forbidden())==question
