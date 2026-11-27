import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


BASE = ('Thời gian theo kế hoạch học tập chuẩn toàn khóa đối với hình thức đào tạo chính quy: '
        '5 năm đối với các ngành đào tạo kỹ sư; 3 năm đối với ngành đào tạo cử nhân kỹ thuật '
        'và 4,25 năm đối với các ngành còn lại.')
RULE = ('Thời gian theo kế hoạch học tập chuẩn toàn khóa đối với hình thức đào tạo vừa làm vừa học '
        'dài hơn tối thiểu 30% so với hình thức đào tạo chính quy của cùng chương trình đào tạo.')
QUESTION = 'Với các ngành còn lại, tính mốc thấp nhất theo năm cho hình thức vừa làm vừa học, nêu cả phép nhân.'
ANSWER = ('Đối với hình thức đào tạo chính quy, thời gian chuẩn đối với các ngành còn lại là 4,25 năm. '
          'Hình thức vừa làm vừa học dài hơn tối thiểu 30%, nên mốc thấp nhất là 4,25 nhân với 1,3 bằng 5,525 năm.')


def generate(answer=ANSWER, base=BASE, rule=RULE, question=QUESTION, other_owner=False):
    results = [RetrievalResult('base', 'manual', 7, base, 'text', 1., 'fixture', {}),
               RetrievalResult('rate', 'other' if other_owner else 'manual', 8, rule, 'text', 1., 'fixture', {})]
    class Draft:
        def generate_json(self, *args, **kwargs):
            return dict(answer=answer, confidence='high', abstained=False,
                        citations=[dict(chunk_id='base'), dict(chunk_id='rate')],
                        claims=[dict(claim_id='b', text=base, citation_ids=['base']),
                                dict(claim_id='r', text=rule, citation_ids=['rate'])])
    return GroundedAnswerGenerator(Draft(), source_citations=True, repair_invalid_answers=False).answer(question, results, 'vi')


@pytest.mark.parametrize('expression', ['4,25 nhân với 1,3 bằng 5,525', '4,25 × 1,3 = 5,525', '4.25 * 1.3 = 5.525'])
def test_source_duration_and_same_programme_minimum_prove_only_exact_expression(expression):
    answer = ANSWER.replace('4,25 nhân với 1,3 bằng 5,525', expression)
    result = generate(answer)
    assert not result.abstained and result.answer == answer and len(result.citations) == 2


@pytest.mark.parametrize('failure', [
    'wrong_factor', 'wrong_product', 'wrong_base', 'wrong_unit', 'wrong_bound', 'no_bound',
    'unrelated_amount', 'other_owner', 'conflicting_rule', 'conditional_rule', 'different_programme',
    'other_source_role', 'wrong_query_role', 'negated_rule', 'changed_target', 'conflicting_base',
])
def test_source_duration_expression_preserves_operands_roles_units_bound_and_source(failure):
    answer = ANSWER
    base = BASE
    rule = RULE
    question = QUESTION
    if failure == 'wrong_factor': answer = answer.replace('1,3', '1,4')
    if failure == 'wrong_product': answer = answer.replace('5,525', '5,625')
    if failure == 'wrong_base': answer = answer.replace('4,25 nhân', '5 nhân')
    if failure == 'wrong_unit': answer = answer.replace('5,525 năm', '5,525 tháng')
    if failure == 'wrong_bound': answer = answer.replace('tối thiểu', 'tối đa').replace('thấp nhất', 'cao nhất')
    if failure == 'no_bound': answer = answer.replace('tối thiểu', 'chính xác').replace('thấp nhất', 'chính xác')
    if failure == 'unrelated_amount': answer += ' Học phí là 5,525 triệu đồng.'
    if failure == 'conflicting_rule': rule += ' ' + RULE.replace('30%', '40%')
    if failure == 'conditional_rule': rule = 'Nếu có phê duyệt đặc biệt, ' + rule
    if failure == 'different_programme': rule = rule.replace('cùng chương trình', 'chương trình khác')
    if failure == 'other_source_role': answer = answer.replace('các ngành còn lại là 4,25', 'các ngành đào tạo kỹ sư là 4,25')
    if failure == 'wrong_query_role': question = question.replace('các ngành còn lại', 'các ngành đào tạo kỹ sư')
    if failure == 'negated_rule': rule = rule.replace('dài hơn', 'không dài hơn')
    if failure == 'changed_target': answer = answer.replace('Hình thức vừa làm vừa học', 'Hình thức trực tuyến')
    if failure == 'conflicting_base': base += ' ' + BASE.replace('4,25', '4,75')
    assert generate(answer, base, rule, question, failure == 'other_owner').abstained
