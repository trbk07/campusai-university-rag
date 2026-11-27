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


@pytest.mark.parametrize('answer', [
    'Số tín chỉ trao đổi không vượt quá 0% tổng khối lượng của chương trình đào tạo.',
    'Exchange credits must not exceed 37.5% of the total programme workload.',
])
def test_relative_quantity_preserves_zero_and_decimal_values(answer):
    question = ('How many exchange credits are permitted under the cap?' if answer.startswith('Exchange')
                else 'Số tín chỉ trao đổi có trần bao nhiêu?')
    assert requested_credit_value_present(question, answer)


@pytest.mark.parametrize('answer', [
    'Số tín chỉ trao đổi không vượt quá 5/0 tổng khối lượng của chương trình đào tạo.',
    'Số tín chỉ trao đổi không vượt quá -37% tổng khối lượng của chương trình đào tạo.',
    'Số tín chỉ trao đổi được nêu trong quy định. Học phí giảm 37% tổng học phí.',
    'Số tín chỉ trao đổi và học phí không vượt quá 37% tổng khối lượng của chương trình đào tạo.',
    'Tín chỉ: 37%',
    'TC=5/8',
])
def test_invalid_or_financial_relative_values_do_not_fill_the_credit_slot(answer):
    assert not requested_credit_value_present('Số tín chỉ trao đổi có trần bao nhiêu?', answer)


@pytest.mark.parametrize('question', [
    'Số tín chỉ trao đổi có trần chính xác bao nhiêu tín chỉ?',
    'Nếu chương trình có 160 tín chỉ, số tín chỉ trao đổi có trần bao nhiêu?',
])
def test_explicit_absolute_or_calculation_request_still_needs_a_credit_count(question):
    assert not requested_credit_value_present(question,
        'Số tín chỉ trao đổi không vượt quá 37% tổng khối lượng của chương trình đào tạo.')


@pytest.mark.parametrize('variant', ['invented_value', 'wrong_denominator', 'wrong_cited_owner', 'visible_only', 'uncited_scope'])
def test_typed_relative_slot_never_bypasses_source_validation(variant):
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.retrieval.hybrid import RetrievalResult
    template = 'Số tín chỉ trao đổi không vượt quá {rate}% {denominator}.'
    program = 'tổng khối lượng của chương trình đào tạo'
    semester = 'khối lượng trung bình một học kỳ'
    answer = template.format(rate=37, denominator=program)
    source = template.format(rate=37 if variant in {'wrong_denominator', 'visible_only', 'uncited_scope'} else 41,
        denominator=semester if variant in {'wrong_denominator', 'visible_only', 'uncited_scope'} else program)
    rows = [RetrievalResult('cited', 'first', 2, source, 'text', 1., 'fixture', {})]
    if variant in {'wrong_cited_owner', 'uncited_scope'}:
        rows.append(RetrievalResult('other', 'second', 2, answer, 'text', 1., 'fixture', {}))
    class Payload:
        def generate_json(self, *args, **kwargs):
            return {'answer': answer, 'confidence': 'high', 'abstained': False,
                'citations': [{'chunk_id': 'cited'}],
                'claims': [{'claim_id': 'cap', 'text': source if variant == 'visible_only' else answer,
                            'citation_ids': ['cited']}]}
    result = GroundedAnswerGenerator(Payload(), source_citations=True).answer(
        'Số tín chỉ trao đổi có trần bao nhiêu?', rows)
    assert result.abstained


@pytest.mark.parametrize('base', ['tổng khối lượng của chương trình đào tạo', 'khối lượng trung bình một học kỳ'])
def test_source_proved_workload_base_remains_answerable(base):
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.retrieval.hybrid import RetrievalResult
    text = 'Khối lượng học tập tối đa không vượt quá 5/8 ' + base + '.'
    rows = [RetrievalResult('scope', 'owner', 2, text, 'text', 1., 'fixture', {})]
    class Payload:
        def generate_json(self, *args, **kwargs):
            return {'answer': text, 'confidence': 'high', 'abstained': False,
                'citations': [{'chunk_id': 'scope'}],
                'claims': [{'claim_id': 'cap', 'text': text, 'citation_ids': ['scope']}]}
    result = GroundedAnswerGenerator(Payload(), source_citations=True).answer(
        'Số tín chỉ đăng ký có trần bao nhiêu?', rows)
    assert not result.abstained
    assert result.claims[0].status == 'supported'
