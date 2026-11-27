"""Source-verified joined OCR bounds are quantities, not new answer facts."""
import pytest
from campusai.rag.grounding import Citation, _grounding_finalize
from campusai.rag.presentation import quantity_spacing
from campusai.retrieval.hybrid import RetrievalResult


def finalize(source='Từ27 đến dưới 54: Sinh viên năm hai.', answer=None):
    answer = answer or 'Từ 27 đến dưới 54 tín chỉ thuộc sinh viên năm hai.'
    row = RetrievalResult('row', 'source', 4, source, 'text', 1., 'fixture', {})
    feedback = []
    result = _grounding_finalize(answer, (Citation('row', 'source', 4, source),),
        {'claims': [dict(claim_id='c', text=source, citation_ids=['row'])]}, [row], 'vi',
        question='Khoảng từ 27 đến dưới 54 tín chỉ thuộc năm nào?', validation_feedback=feedback)
    return result, feedback


def test_source_joined_lower_bound_survives_original_verified_claim():
    result, feedback = finalize()
    assert not result.abstained, feedback
    assert '27' in result.answer


@pytest.mark.parametrize('joined,spaced', [
    ('Từ27', 'Từ 27'), ('dưới54', 'dưới 54'), ('đến54', 'đến 54'),
    ('trên105', 'trên 105'), ('from27', 'from 27'), ('below54', 'below 54'),
    ('under54', 'under 54'), ('above54', 'above 54'),
])
def test_only_explicit_bound_word_spacing_changes(joined, spaced):
    assert quantity_spacing(joined) == spaced


@pytest.mark.parametrize('source', [
    'Từ27 đến dưới 54: Sinh viên năm hai.',
    'Từ27 đến dưới54: Sinh viên năm hai.',
    'Từ 27 đến dưới54: Sinh viên năm hai.',
])
def test_both_bounds_remain_source_owned(source):
    assert not finalize(source)[0].abstained


@pytest.mark.parametrize('text', ['TU105', 'TU27', 'FROM105', 'FROM27', 'CS105', 'MAT2024', 'mã54', 'abc27', 'notfrom27'])
def test_identifiers_and_unknown_prefixes_are_not_split(text):
    assert quantity_spacing(text) == text


@pytest.mark.parametrize('answer', [
    'Từ 28 đến dưới 54 tín chỉ thuộc sinh viên năm hai.',
    'Từ 27 đến dưới 55 tín chỉ thuộc sinh viên năm hai.',
    'Từ 27 đến dưới 54 tín chỉ thuộc sinh viên năm hai. Học phí là 99 đồng.',
])
def test_new_bounds_or_unrelated_values_still_fail(answer):
    assert finalize(answer=answer)[0].abstained


def test_claim_with_an_invented_bound_is_not_verified_by_spacing():
    source = 'Từ27 đến dưới 54: Sinh viên năm hai.'
    row = RetrievalResult('row', 'source', 4, source, 'text', 1., 'fixture', {})
    result = _grounding_finalize('Từ 28 đến dưới 54 thuộc sinh viên năm hai.',
        (Citation('row', 'source', 4, source),), {'claims': [dict(claim_id='c',
            text='Từ28 đến dưới 54: Sinh viên năm hai.', citation_ids=['row'])]}, [row], 'vi')
    assert result.abstained
