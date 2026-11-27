"""New red regressions; value completeness never replaces source validation."""
import pytest
from campusai.rag.request_completeness import requested_credit_value_present


@pytest.mark.parametrize('answer', [
    'Số tín chỉ trao đổi không vượt quá 37% tổng khối lượng của chương trình đào tạo.',
    'Số tín chỉ trao đổi không vượt quá 5/8 tổng khối lượng của chương trình đào tạo.',
])
def test_explicit_credit_ceiling_can_be_a_typed_relative_quantity(answer):
    assert requested_credit_value_present('Số tín chỉ trao đổi có trần bao nhiêu?', answer)


@pytest.mark.parametrize('answer', [
    '37%',
    'Học phí không vượt quá 37% tổng học phí.',
    'Năm ban hành là 2023.',
])
def test_untyped_or_unrelated_numbers_do_not_satisfy_a_credit_ceiling(answer):
    assert not requested_credit_value_present('Số tín chỉ trao đổi có trần bao nhiêu?', answer)


def test_relative_policy_does_not_supply_a_requested_absolute_course_count():
    assert not requested_credit_value_present('Môn ZX123 có bao nhiêu tín chỉ?',
        'Số tín chỉ trao đổi không vượt quá 37% tổng khối lượng của chương trình đào tạo.')


def test_absolute_credit_value_still_satisfies_a_course_count():
    assert requested_credit_value_present('Môn ZX123 có bao nhiêu tín chỉ?', 'Học phần có 4 tín chỉ.')
