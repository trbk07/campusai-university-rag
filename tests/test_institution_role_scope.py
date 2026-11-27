"""Ordinary role/award-level prose must not manufacture school aliases."""
import pytest
from campusai.retrieval.institution_scope import resolve_institution_request, unresolved_institution_reference


def documents():
    return [{'doc_id':i,'items':[{'page':1,'content':title,'metadata':{'institution':title}}]}
        for i,title in [('north','TRƯỜNG ĐẠI HỌC SAO BẮC'),('south','TRƯỜNG ĐẠI HỌC MÂY NAM')]]


@pytest.mark.parametrize('question',[
    'Kế hoạch của Đại học Sao Bắc phải được Hiệu trưởng phê duyệt trước bao lâu?',
    'Tại Đại học Sao Bắc, HIỆU TRƯỞNG quyết định hội đồng ra sao?',
    'Đề tài cấp trường loại khá tại Đại học Sao Bắc được xét thế nào?',
    'Đề tài cấp trường loại khá tại Đại học Sao Bắc: mức cao nhất dành cho trưởng nhóm là gì?',
    'Đại học Sao Bắc có giải cấp Trường và cấp Quốc gia khác nhau thế nào?',
])
def test_role_and_award_level_preserve_full_named_source_and_question(question):
    docs=documents()
    assert unresolved_institution_reference(question,docs)==''
    result=resolve_institution_request(question,docs)
    assert not result.needs_clarification and result.doc_ids=={'north'}
    assert ('phê duyệt' not in question or 'phê duyệt' in result.question)
    assert ('loại khá' not in question or 'loại khá' in result.question)


@pytest.mark.parametrize('question',[
    'Hiệu trưởng Trường Đại học Biển Tím quy định gì, so với Đại học Sao Bắc?',
    'Đại học Sao Bắc và trường XYZ có cùng điều kiện không?',
    'Đại học Sao Bắc và trường abc e có được học tiếp không?',
    'Trưởng nhóm ở Trường Đại học Biển Tím và Đại học Sao Bắc có cùng quy tắc không?',
])
def test_unknown_school_after_role_or_beside_known_school_still_requires_identity(question):
    result=resolve_institution_request(question,documents())
    assert result.needs_clarification and result.unknown_name
