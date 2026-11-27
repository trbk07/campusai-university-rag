"""User operands/denied proposals need a typed proof, never a number whitelist."""
import pytest

from campusai.rag.grounding import Citation, _grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult


ATTENDANCE='Đối với học phần chỉ có lý thuyết: sinh viên phải tham gia học tập trên lớp từ 72% trở lên thời gian quy định cho mỗi học phần đó.'
QUESTION='Em học môn chỉ có lý thuyết, em đi học được 65% thời gian thì đạt ngưỡng chuyên cần chưa?'
ANSWER=ATTENDANCE+' Do bạn mới đi học được 65% thời gian, bạn chưa đạt ngưỡng chuyên cần để dự thi.'
FORMULA='Điểm học phần = 0,4 * QT + 0,6 * KT'
WEIGHTS='Hệ số điểm học phần có phải 0,2 với 0,8 không?'


def finalize(rule,question,answer,*,source=None,claims=None):
    source=source or rule
    row=RetrievalResult('rule','owner',2,source,'text',1.,'fixture',{'source_name':'rules.pdf','page_range':[2,2]})
    return _grounding_finalize(answer,(Citation('rule','owner',2,source,source_name='rules.pdf',page_range=(2,2)),),
        {'claims':[{'claim_id':str(i),'text':text,'citation_ids':['rule']} for i,text in enumerate(claims or [rule])]},
        [row],'vi',question=question)


def test_user_reported_attendance_is_compared_without_becoming_a_policy_threshold():
    result=finalize(ATTENDANCE,QUESTION,ANSWER)
    assert not result.abstained and '65%' in result.answer and '72%' in result.answer
    assert 'chưa đạt ngưỡng chuyên cần' in result.answer


@pytest.mark.parametrize('variant',[
    'wrong_conclusion','different_input','fabricated_policy','unrelated_fee',
    'untyped_question','conflicting_bound','exception','all_eligibility',
])
def test_attendance_proof_does_not_license_wrong_or_unrelated_numbers(variant):
    q=QUESTION;a=ANSWER;rule=ATTENDANCE;source=None
    if variant=='wrong_conclusion':a=a.replace('chưa đạt ngưỡng','đã đạt ngưỡng')
    if variant=='different_input':q=q.replace('65%','66%')
    if variant=='fabricated_policy':a=a+' Theo quy định ngưỡng chuyên cần là 65%.'
    if variant=='unrelated_fee':a=a+' Học phí là 65 đồng.'
    if variant=='untyped_question':q='Kết quả đánh giá 65% thì sao?'
    if variant=='conflicting_bound':source=rule+'\nSinh viên phải tham gia học tập trên lớp từ 62% trở lên thời gian quy định.'
    if variant=='exception':rule='Nếu được khoa xác nhận hoàn cảnh đặc biệt, '+rule
    if variant=='all_eligibility':
        q=q.replace('65%','85%');a=rule+' Do bạn mới đi học được 85% thời gian, bạn chắc chắn đủ mọi điều kiện dự thi.'
    assert finalize(rule,q,a,source=source).abstained


def test_meeting_attendance_minimum_proves_only_that_criterion():
    q=QUESTION.replace('65%','85%')
    a=ATTENDANCE+' Do bạn đi học được 85% thời gian, bạn đạt riêng tiêu chí chuyên cần; còn phải kiểm tra các điều kiện dự thi khác.'
    assert not finalize(ATTENDANCE,q,a).abstained


def test_wrapped_visible_quote_cannot_hide_a_conflicting_attendance_limit():
    second='Sinh viên phải tham gia học tập trên lớp từ\n62% trở lên thời gian quy định.'
    assert finalize(ATTENDANCE,QUESTION,ANSWER,source=ATTENDANCE+'\n'+second).abstained


def test_inclusive_attendance_boundary_and_wrong_decision_are_checked():
    q=QUESTION.replace('65%','72%')
    yes=ATTENDANCE+' Do bạn đi học được 72% thời gian, bạn đạt riêng tiêu chí chuyên cần.'
    assert not finalize(ATTENDANCE,q,yes).abstained
    no=ATTENDANCE+' Do bạn đi học được 72% thời gian, bạn chưa đạt ngưỡng chuyên cần.'
    assert finalize(ATTENDANCE,q,no).abstained


def test_english_attendance_input_keeps_the_same_numeric_proof():
    rule='Attendance must be at least 78%.'
    q='My attendance is 66%, does it meet the minimum?'
    a=rule+' With attendance of 66%, this does not meet the attendance minimum.'
    assert not finalize(rule,q,a).abstained


def test_attendance_premise_cannot_borrow_a_different_document_owner():
    from campusai.rag.grounding import GroundedAnswerGenerator
    rule='Attendance must be at least 72%.';fee='Fees are 65 USD.'
    rows=[RetrievalResult('rule','one',2,rule,'text',1.,'fixture',{'source_name':'first.pdf'}),
          RetrievalResult('fee','two',3,fee,'text',1.,'fixture',{'source_name':'second.pdf'})]
    class Payload:
        def __init__(self,owner):self.owner=owner
        def generate_json(self,*args,**kwargs):
            return {'answer':'first.pdf: '+rule+'\n'+self.owner+': Your attendance is 65%, so it does not meet the attendance minimum.\nsecond.pdf: '+fee,
                'confidence':'high','abstained':False,'citations':[{'chunk_id':'rule'},{'chunk_id':'fee'}],
                'claims':[{'claim_id':'attendance','text':rule,'citation_ids':['rule']},
                          {'claim_id':'fee','text':fee,'citation_ids':['fee']}]}
    q='My attendance is 65%, does it meet the minimum?'
    def generate(owner):return GroundedAnswerGenerator(Payload(owner),source_citations=True,
        repair_invalid_answers=True).answer(q,rows,'en')
    assert not generate('first.pdf').abstained
    assert generate('second.pdf').abstained


def test_negated_proposed_weights_are_proved_from_the_complete_verified_formula():
    a=FORMULA+' (không phải 0,2 và 0,8).'
    result=finalize(FORMULA,WEIGHTS,a)
    assert not result.abstained and 'không phải 0,2 và 0,8' in result.answer


@pytest.mark.parametrize('variant',[
    'deny_actual_weights','different_proposal','wrong_formula','unrelated_fee',
    'unbound_negation','no_proposal','two_supported_formulas',
])
def test_weight_contrast_is_not_permission_for_arbitrary_visible_values(variant):
    q=WEIGHTS;a=FORMULA+' (không phải 0,2 và 0,8).';claims=None;source=None
    if variant=='deny_actual_weights':q=q.replace('0,2 với 0,8','0,4 với 0,6');a=FORMULA+' (không phải 0,4 và 0,6).'
    if variant=='different_proposal':a=FORMULA+' (không phải 0,1 và 0,9).'
    if variant=='wrong_formula':a='Điểm học phần = 0,2 * QT + 0,8 * KT (không phải 0,2 và 0,8).'
    if variant=='unrelated_fee':a+=' Học phí là 0,2 đồng.'
    if variant=='unbound_negation':a=FORMULA+'. Học phí không phải 0,2 và 0,8.'
    if variant=='no_proposal':q='Hệ số điểm học phần được tính ra sao?'
    if variant=='two_supported_formulas':
        second='Điểm học phần = 0,3 * QT + 0,7 * KT';source=FORMULA+'\n'+second;claims=[FORMULA,second]
    assert finalize(FORMULA,q,a,source=source,claims=claims).abstained
