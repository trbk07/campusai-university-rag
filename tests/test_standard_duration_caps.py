import pytest

from campusai.rag.grounding import Citation, _grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult


RULE = 'Thời gian tối đa để người học hoàn thành chương trình: không vượt quá 3 lần thời gian theo kế hoạch học tập chuẩn toàn khóa.'
QUESTION = 'Nếu thời gian chuẩn là 2,5 năm thì thời gian tối đa là bao nhiêu năm?'
APPLICATION = 'Với thời gian chuẩn toàn khóa là 2,5 năm, thời gian tối đa là 7,5 năm.'


def finalize(answer=APPLICATION, question=QUESTION, rule=RULE, original=None):
    row = RetrievalResult('policy', 'owner', 7, original or rule, 'text', 1., 'fixture', {})
    feedback = []
    result = _grounding_finalize(rule + ' ' + answer, (Citation('policy', 'owner', 7, rule),),
        {'claims': [dict(claim_id='rule', text=rule, citation_ids=['policy'])]},
        [row], 'vi', question=question, validation_feedback=feedback)
    return result, feedback


def test_valid_hypothetical_duration_cap_keeps_the_calculation():
    result, feedback = finalize()
    assert not result.abstained, feedback
    assert APPLICATION in result.answer


@pytest.mark.parametrize('base,rate,maximum,unit', [
    ('1,2', '2,5', '3', 'năm'), ('7', '1,5', '10,5', 'tháng'),
    ('13', '4', '52', 'tuần'), ('3,75', '2', '7,5', 'năm'),
])
def test_derived_values_and_units_are_read_from_question_and_policy(base, rate, maximum, unit):
    rule = RULE.replace('3 lần', rate + ' lần')
    q = QUESTION.replace('2,5', base).replace('năm', unit)
    a = APPLICATION.replace('2,5', base).replace('7,5', maximum).replace('năm', unit)
    result, feedback = finalize(a, q, rule)
    assert not result.abstained, feedback


@pytest.mark.parametrize('variant', [
    'wrong_result', 'wrong_operand', 'wrong_unit', 'no_hypothesis', 'elapsed_not_standard',
    'two_bases', 'negative_base', 'extra_quantity', 'guaranteed_graduation',
    'uncited_original', 'conflicting_multiplier', 'absolute_competing_cap',
    'conditional_policy', 'negated_policy', 'wrong_denominator', 'missing_scope_exclusion',
])
def test_unproved_duration_application_stays_rejected(variant):
    a, q, r, o = APPLICATION, QUESTION, RULE, None
    if variant == 'wrong_result': a = a.replace('7,5', '7,6')
    if variant == 'wrong_operand': a = a.replace('2,5', '2,6')
    if variant == 'wrong_unit': a = a.replace('7,5 năm', '7,5 tháng')
    if variant == 'no_hypothesis': q = q.replace('Nếu', 'Thực tế')
    if variant == 'elapsed_not_standard': q = q.replace('thời gian chuẩn', 'thời gian đã học')
    if variant == 'two_bases': q += ' Thời gian chuẩn là 4 năm.'
    if variant == 'negative_base': q = q.replace('2,5', '-2,5')
    if variant == 'extra_quantity': a += ' Học phí là 7,5 đồng.'
    if variant == 'guaranteed_graduation': a += ' Do đó chắc chắn được tốt nghiệp.'
    if variant == 'uncited_original': o = 'Người học đăng ký tại đơn vị quản lý.'
    if variant == 'conflicting_multiplier': o = r + '\n' + r.replace('3 lần', '4 lần')
    if variant == 'absolute_competing_cap': o = r + '\nThời gian tối đa là 6 năm.'
    if variant == 'conditional_policy': r = 'Nếu được phê duyệt riêng, ' + r
    if variant == 'negated_policy': r = 'Không áp dụng: ' + r
    if variant == 'wrong_denominator': r = r.replace('thời gian theo kế hoạch học tập chuẩn toàn khóa', 'thời gian đã học')
    if variant == 'missing_scope_exclusion': o = r + '\nĐối với người học chuyển tiếp được miễn học phần, thời gian tối đa giảm tương ứng.'
    assert finalize(a, q, r, o)[0].abstained


def test_source_defined_exception_is_excluded_explicitly_in_the_question():
    original = RULE + '\nĐối với người học chuyển tiếp được miễn học phần, thời gian tối đa giảm tương ứng.'
    q = 'Người học không thuộc diện chuyển tiếp. ' + QUESTION
    result, feedback = finalize(question=q, original=original)
    assert not result.abstained, feedback


def test_unknown_extra_condition_does_not_disappear_from_the_original():
    original = RULE + '\nNếu thuộc chương trình đặc thù, thời gian tối đa cần phê duyệt riêng.'
    assert finalize(original=original)[0].abstained


def test_a_valid_result_does_not_license_another_unbound_duration():
    assert finalize(APPLICATION + ' Hạn nộp hồ sơ là 7,5 năm.')[0].abstained


@pytest.mark.parametrize('condition', [
    'Chỉ áp dụng cho chương trình được phê duyệt.',
    'Nếu có xác nhận của hiệu trưởng.',
    'Không áp dụng cho người học đang bị kỷ luật.',
])
def test_conditions_without_repeating_the_duration_label_still_veto_application(condition):
    assert finalize(original=RULE + '\n' + condition)[0].abstained


def test_same_value_with_a_different_numeric_role_is_not_licensed():
    assert finalize(APPLICATION + ' Số năm đã học là 7,5 năm.')[0].abstained


def test_two_pdf_policies_cannot_supply_each_others_duration_application():
    from campusai.rag.grounding import GroundedAnswerGenerator
    other = 'Người học nộp hồ sơ tại khoa.'
    rows = [RetrievalResult('policy', 'one', 7, RULE, 'text', 1., 'fixture', {'source_name': 'one.pdf'}),
            RetrievalResult('other', 'two', 8, other, 'text', 1., 'fixture', {'source_name': 'two.pdf'})]
    class Draft:
        def __init__(self, owner): self.owner = owner
        def generate_json(self, *args, **kwargs):
            return dict(answer='one.pdf: ' + RULE + '\n' + self.owner + ': ' + APPLICATION + '\ntwo.pdf: ' + other,
                confidence='high', abstained=False, citations=[dict(chunk_id='policy'), dict(chunk_id='other')],
                claims=[dict(claim_id='r', text=RULE, citation_ids=['policy']),
                        dict(claim_id='o', text=other, citation_ids=['other'])])
    assert not GroundedAnswerGenerator(Draft('one.pdf'), source_citations=True).answer(QUESTION, rows).abstained
    assert GroundedAnswerGenerator(Draft('two.pdf'), source_citations=True).answer(QUESTION, rows).abstained
