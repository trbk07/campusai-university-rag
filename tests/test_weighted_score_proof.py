"""Hypothetical grades need a source-bound arithmetic proof, not a whitelist."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult

RULE=('Điểm trung bình của học phần là trung bình trọng số điểm của các thành phần. '
      'Điểm trung bình học phần được làm tròn đến một chữ số thập phân theo thang điểm 10.')
QUESTION=('Giả sử kiểm tra được 7,0 chiếm 40%, thi kết thúc được 8,0 chiếm 60%, '
          'không có thành phần khác. Điểm trung bình học phần thang 10 là bao nhiêu?')
APPLICATION=('Với điểm kiểm tra là 7,0 (chiếm 40%) và điểm thi kết thúc là 8,0 (chiếm 60%), '
             'điểm trung bình học phần được tính là (7,0 * 0,4) + (8,0 * 0,6) = 7,6.')


def finalize(question=QUESTION,application=APPLICATION,rule=RULE,source=None):
    source=source or rule
    result=RetrievalResult('rule','owner',2,source,'text',1.,'fixture',
        {'source_name':'rules.pdf','page_range':[2,2]})
    feedback=[]
    answer=_grounding_finalize(rule+' '+application,
        (Citation('rule','owner',2,source,source_name='rules.pdf',page_range=(2,2)),),
        {'claims':[dict(claim_id='rule',text=rule,citation_ids=['rule'])]},
        [result],'vi',question=question,validation_feedback=feedback)
    return answer,feedback


def test_actual_weighted_result_is_kept_with_its_user_operands_and_source_citation():
    result,feedback=finalize()
    assert not result.abstained,feedback
    assert APPLICATION in result.answer and result.citations[0].chunk_id=='rule'


@pytest.mark.parametrize('expression',[
    '(7,0 × 0,4) + (8,0 × 0,6) = 7,6',
    '7.0 * 0.4 + 8.0 * 0.6 = 7.6',
    '(8,0 * 0,6) + (7,0 * 0,4) = 7,6',
    '(7,0 * 40%) + (8,0 * 60%) = 7,6',
])
def test_equivalent_visible_arithmetic_does_not_require_one_fixed_layout(expression):
    result,feedback=finalize(application='Điểm trung bình học phần: '+expression+'.')
    assert not result.abstained,feedback


def test_three_components_and_source_rounding_are_used():
    q='Giả sử bài tập được 6,2 chiếm 25%, kiểm tra được 7,3 chiếm 25%, thi kết thúc được 8,6 chiếm 50%. Điểm trung bình học phần thang 10?'
    a='Điểm trung bình học phần: (6,2 * 0,25) + (7,3 * 0,25) + (8,6 * 0,5) = 7,7.'
    result,feedback=finalize(q,a)
    assert not result.abstained,feedback


def test_english_hypothetical_marks_and_weighted_mean_can_be_proved():
    rule='The course grade is the weighted average of its components. It is rounded to one decimal place on scale 10.'
    q='Suppose coursework is 7.0 weighted at 40%, final exam is 8.0 weighted at 60%. What is the course grade on scale 10?'
    result,feedback=finalize(q,'The course grade is 7.0 * 0.4 + 8.0 * 0.6 = 7.6.',rule)
    assert not result.abstained,feedback


@pytest.mark.parametrize('variant',[
    'wrong_result','wrong_score','wrong_weight','swapped_weights','missing_component',
    'duplicate_component','unrelated_fee','invented_policy','wrong_input','wrong_input_weight',
    'weights_do_not_sum','missing_weight','duplicate_label','different_scale','score_outside_scale',
    'unweighted_source','unsupported_rounding','conflicting_source_weight','hidden_formula',
    'invented_result_policy','unrelated_formula_context',
    'negative_operand','negative_parenthesized_operand','formula_fee_unit','scalar_credit_unit',
])
def test_a_score_proof_cannot_authorize_wrong_or_unrelated_quantities(variant):
    q=QUESTION;a=APPLICATION;rule=RULE;source=None
    if variant=='wrong_result':a=a.replace('= 7,6','= 7,7')
    if variant=='wrong_score':a=a.replace('(7,0 *','(7,1 *')
    if variant=='wrong_weight':a=a.replace('0,4','0,5')
    if variant=='swapped_weights':a=a.replace('0,4','X').replace('0,6','0,4').replace('X','0,6')
    if variant=='missing_component':a='Điểm trung bình học phần: 7,0 * 0,4 = 2,8.'
    if variant=='duplicate_component':a='Điểm trung bình học phần: 7,0 * 0,4 + 7,0 * 0,4 = 5,6.'
    if variant=='unrelated_fee':a+=' Lệ phí là 7,6 đồng.'
    if variant=='invented_policy':a='Theo quy định, kiểm tra được 7,0 chiếm 40%, thi kết thúc được 8,0 chiếm 60%. '+a
    if variant=='wrong_input':q=q.replace('7,0','7,1')
    if variant=='wrong_input_weight':q=q.replace('40%','30%').replace('60%','70%')
    if variant=='weights_do_not_sum':q=q.replace('60%','50%')
    if variant=='missing_weight':q=q.replace('chiếm 60%','')
    if variant=='duplicate_label':q=q.replace('thi kết thúc','kiểm tra')
    if variant=='different_scale':q=q.replace('thang 10','thang 4')
    if variant=='score_outside_scale':q=q.replace('7,0','17,0');a=a.replace('7,0','17,0').replace('7,6','11,6')
    if variant=='unweighted_source':rule=rule.replace('trung bình trọng số','trung bình cộng')
    if variant=='unsupported_rounding':rule=rule.replace('một chữ số','hai chữ số');a=a.replace('7,6','7,64')
    if variant=='conflicting_source_weight':source=rule+' Kiểm tra chiếm 50%, thi kết thúc chiếm 50%.'
    if variant=='hidden_formula':a+=' Công thức khác: 7,0 * 0,6 + 8,0 * 0,4 = 7,4.'
    if variant=='invented_result_policy':a='Theo quy định, điểm trung bình học phần là 7,6.'
    if variant=='unrelated_formula_context':a='Lệ phí: 7,0 * 0,4 + 8,0 * 0,6 = 7,6.'
    if variant=='negative_operand':a='Điểm trung bình học phần: -7,0 * 0,4 + 8,0 * 0,6 = 7,6.'
    if variant=='negative_parenthesized_operand':a='Điểm trung bình học phần: -(7,0 * 0,4) + (8,0 * 0,6) = 7,6.'
    if variant=='formula_fee_unit':a='Điểm trung bình học phần: 7,0 * 0,4 + 8,0 * 0,6 = 7,6 USD.'
    if variant=='scalar_credit_unit':a='Điểm trung bình học phần theo giả thiết là 7,6 tín chỉ.'
    assert finalize(q,a,rule,source)[0].abstained


def test_a_result_only_statement_still_needs_the_same_verified_inputs():
    result,feedback=finalize(application='Điểm trung bình học phần theo giả thiết là 7,6.')
    assert not result.abstained,feedback
    assert finalize(application='Điểm trung bình học phần theo giả thiết là 7,7.')[0].abstained


def test_round_half_up_follows_the_printed_decimal_precision():
    q=QUESTION.replace('8,0','7,5').replace('40%','50%').replace('60%','50%')
    a='Điểm trung bình học phần: 7,0 * 0,5 + 7,5 * 0,5 = 7,3.'
    result,feedback=finalize(q,a)
    assert not result.abstained,feedback
    assert finalize(q,a.replace('= 7,3','= 7,2'))[0].abstained


@pytest.mark.parametrize('application',[
    APPLICATION,
    'Điểm trung bình học phần: 7,0 * 0,4 + 8,0 * 0,6 = 7,6.',
    'Điểm trung bình học phần theo giả thiết là 7,6.',
])
def test_another_document_cannot_borrow_the_weighted_grade_policy(application):
    from campusai.rag.grounding import GroundedAnswerGenerator
    source=RULE;other='Hồ sơ đăng ký cần có chữ ký người nộp.'
    rows=[RetrievalResult('rule','one',2,source,'text',1.,'fixture',{'source_name':'first.pdf'}),
          RetrievalResult('other','two',3,other,'text',1.,'fixture',{'source_name':'second.pdf'})]
    class Payload:
        def __init__(self,owner):self.owner=owner
        def generate_json(self,*args,**kwargs):
            return dict(answer='first.pdf: '+RULE+'\n'+self.owner+': '+application+'\nsecond.pdf: '+other,
                confidence='high',abstained=False,citations=[dict(chunk_id='rule'),dict(chunk_id='other')],
                claims=[dict(claim_id='rule',text=RULE,citation_ids=['rule']),
                        dict(claim_id='other',text=other,citation_ids=['other'])])
    def generate(owner):
        return GroundedAnswerGenerator(Payload(owner),source_citations=True,
            repair_invalid_answers=True).answer(QUESTION,rows,'vi')
    assert not generate('first.pdf').abstained
    assert generate('second.pdf').abstained
