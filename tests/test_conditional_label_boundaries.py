"""Source-owned categorical caps must survive explanatory prose."""
import pytest

from campusai.rag.presentation import conditional_labels_supported
from campusai.rag.grounding import Citation, _grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult


SOURCE = ('Trong thời gian sinh viên bị kỷ luật mức cảnh báo, khi đánh giá kết quả '
          'rèn luyện không được vượt quá loại trung bình.')


@pytest.mark.parametrize('suffix', [
    ', do đó không được xếp loại cao hơn.',
    ', vì vậy không được xếp loại cao hơn.',
    ', nên không thể vượt mức này.',
])
def test_explanatory_clause_is_not_part_of_source_category(suffix):
    assertion = SOURCE.rstrip('.') + suffix
    assert conditional_labels_supported(assertion, [SOURCE])


def test_actual_grounding_keeps_supported_cap_with_explanation():
    row = RetrievalResult('rule', 'manual', 9, SOURCE, 'text', 1., 'test', {})
    answer = SOURCE.rstrip('.') + ', do đó không được xếp loại cao hơn.'
    result = _grounding_finalize(answer, (Citation('rule', 'manual', 9, SOURCE),),
        {'claims': [{'claim_id': 'cap', 'text': SOURCE, 'citation_ids': ['rule']}]},
        [row], 'vi', question='Đang bị cảnh báo có được xếp vượt mức trần không?')
    assert not result.abstained and result.citations[0].quote == SOURCE


def test_then_connector_separates_condition_label_from_consequence():
    assertion = ('Sinh viên đang chịu kỷ luật mức cảnh báo thì khi đánh giá kết quả '
                 'rèn luyện không được vượt quá loại trung bình, do đó không được xếp loại cao hơn.')
    assert conditional_labels_supported(assertion, [SOURCE])


@pytest.mark.parametrize('assertion,source', [
    (SOURCE.replace('trung bình', 'tốt'), SOURCE),
    (SOURCE.replace('cảnh báo', 'đình chỉ'), SOURCE),
    (SOURCE.replace('trung bình', 'trung bình, tốt'), SOURCE),
    (SOURCE, SOURCE.replace('trung bình', 'tốt')),
    (SOURCE, '1. '+SOURCE.replace('trung bình', 'tốt')+'\n2. '+SOURCE.replace('cảnh báo', 'đình chỉ')),
])
def test_other_condition_or_outcome_cannot_supply_cap(assertion, source):
    assert not conditional_labels_supported(assertion, [source])


def test_appended_unsupported_fact_is_still_rejected_by_grounding():
    row = RetrievalResult('rule', 'manual', 9, SOURCE, 'text', 1., 'test', {})
    added = 'Sinh viên được nhận khoản hỗ trợ 987 đồng.'
    result = _grounding_finalize(SOURCE+' '+added, (Citation('rule', 'manual', 9, SOURCE),),
        {'claims': [{'claim_id': 'cap', 'text': SOURCE, 'citation_ids': ['rule']},
                    {'claim_id': 'extra', 'text': added, 'citation_ids': ['rule']}]},
        [row], 'vi', question='Đang bị cảnh báo được xếp loại gì?')
    assert result.abstained
