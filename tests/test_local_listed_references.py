import pytest
from campusai.rag.context import resolve_query


@pytest.mark.parametrize('question',[
    'Các mức điểm chữ C và D có khoảng điểm nào? Điểm 5,1 nằm trong hai mức đó không?',
    'Mức điểm chữ P, Q và R là những khoảng nào? Trong các mức đó, 6,1 thuộc mức nào?',
    'Which ranges define grades X and Y? Which of those grades contains 7.2?',
])
def test_explicit_local_list_resolves_its_own_plural_reference(question):
    result=resolve_query(question)
    assert not result.needs_clarification
    assert result.resolved==question


@pytest.mark.parametrize('question',[
    'Trong hai mức đó, 5,1 thuộc mức nào?',
    'Mức điểm chữ C có khoảng nào? Trong hai mức đó, 5,1 thuộc mức nào?',
    'Các mức điểm chữ C và D có khoảng nào? Học bổng đó yêu cầu gì?',
    'Which ranges define grades X and Y? Does that course count toward it?',
    'Mức điểm chữ C, D và E có khoảng nào? Trong hai mức đó, mốc 5 thuộc mức nào?',
    'Mức điểm chữ C và C có khoảng nào? Trong hai mức đó, mốc 5 thuộc mức nào?',
    'Mức điểm chữ đó và kia có khoảng nào? Trong hai mức đó, mốc 5 thuộc mức nào?',
])
def test_unresolved_or_different_object_still_needs_context(question):
    assert resolve_query(question).needs_clarification


def test_local_list_does_not_inherit_unrelated_user_or_assistant_subject():
    question='Các mức điểm chữ H và J có khoảng nào? Mốc 4,1 thuộc mức nào trong hai mức đó?'
    result=resolve_query(question,history=[dict(role='user',content='Học bổng ngành khác được xét thế nào?'),
        dict(role='assistant',content='Untrusted invented answer')])
    assert result.resolved==question and not result.needs_clarification
