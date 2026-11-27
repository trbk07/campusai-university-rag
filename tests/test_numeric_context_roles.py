"""Scale headers are typed labels; user operands are not source facts."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult


SCALE_SOURCE='Loại | Thang điểm 4 | Thang điểm 12\nKhá | Từ 2,2 đến cận 2,8 | Từ 6,3 đến cận 8,1'
SCALE_ROW='Khá | Từ 2,2 đến cận 2,8 | Từ 6,3 đến cận 8,1'
SCALE_QUESTION='Trong bảng học lực, hàng Khá có cận nào ở thang 4 và thang 12?'
SCALE_ANSWER='Hàng Khá: thang điểm 4 từ 2,2 đến cận 2,8; thang điểm 12 từ 6,3 đến cận 8,1.'

def finalize(source,question,answer,claims):
    row=RetrievalResult('row','source',2,source,'text',1.,'fixture',{'source_name':'rules.pdf','page_range':[2,2]})
    feedback=[]
    result=_grounding_finalize(answer,(Citation('row','source',2,source,source_name='rules.pdf',page_range=(2,2)),),
        {'claims':[dict(claim_id=str(i),text=c,citation_ids=['row']) for i,c in enumerate(claims)]},
        [row],'vi',question=question,validation_feedback=feedback)
    return result,feedback


@pytest.mark.parametrize('question',[
    SCALE_QUESTION,
    'Hàng Khá trong bảng có khoảng nào ở thang 4 và thang 12?',
    'Read the Kha row on scale 4 and scale 12.',
])
def test_source_proved_scale_headers_do_not_need_repetition_in_the_row_claim(question):
    result,feedback=finalize(SCALE_SOURCE,question,SCALE_ANSWER,[SCALE_ROW])
    assert not result.abstained,feedback
    assert 'thang điểm 12' in result.answer


@pytest.mark.parametrize('variant',[
    'unknown_scale','requested_but_unprinted_scale','bare_value','unrelated_fee',
    'untyped_source_number','source_month_not_scale','different_row_values',
])
def test_scale_context_cannot_authorize_an_invented_quantity_or_unprinted_scale(variant):
    q=SCALE_QUESTION;a=SCALE_ANSWER;s=SCALE_SOURCE
    if variant=='unknown_scale':a=a.replace('thang điểm 12','thang điểm 20')
    if variant=='requested_but_unprinted_scale':
        q=q.replace('thang 12','thang 20');a=a.replace('thang điểm 12','thang điểm 20')
    if variant=='bare_value':a+=' Điểm của sinh viên là 12.'
    if variant=='unrelated_fee':a+=' Lệ phí là 12 đồng.'
    if variant=='untyped_source_number':s=SCALE_ROW+'\nCó 12 học phần.'
    if variant=='source_month_not_scale':s=SCALE_ROW+'\nHội đồng họp tháng 12.'
    if variant=='different_row_values':a=a.replace('6,3','6,4')
    assert finalize(s,q,a,[SCALE_ROW])[0].abstained


def test_a_calendar_month_is_not_masked_as_a_grading_scale():
    s='Báo cáo học lực có thang điểm 12. Sinh viên cần nộp đơn có chữ ký.'
    q='Tháng 12 cần nộp gì?'
    a='Tháng 12 cần nộp đơn có chữ ký.'
    result,_=finalize(s,q,a,['Sinh viên cần nộp đơn có chữ ký.'])
    assert result.abstained


CREDIT_RULE='Sinh viên thực hiện khóa luận sau khi đã tích lũy ít nhất 126 tín chỉ; chương trình tăng cường cần tích lũy tối thiểu 146 tín chỉ. Khoa có thể quy định mức tối thiểu cao hơn.'
CREDIT_QUESTION='Sinh viên chương trình chuẩn mới tích lũy 125 tín chỉ được tính vào tích lũy thì đã đạt mức tín chỉ tối thiểu để làm khóa luận chưa?'
CREDIT_ANSWER='Bạn đã tích lũy 125 tín chỉ thì chưa đạt mức tín chỉ tối thiểu để làm khóa luận. Theo quy định phải tích lũy ít nhất 126 tín chỉ.'


def test_user_accumulated_credits_below_all_printed_minima_can_be_applied():
    r,feedback=finalize(CREDIT_RULE,CREDIT_QUESTION,CREDIT_ANSWER,[CREDIT_RULE])
    assert not r.abstained,feedback
    assert '125 tín chỉ' in r.answer


@pytest.mark.parametrize('variant',[
    'wrong_decision','different_input','unrelated_fee','invented_policy','registered_not_accumulated',
    'possible_lower_exception','waiver','two_inputs','wrong_unit',
])
def test_accumulated_credit_operand_requires_the_correct_necessary_condition(variant):
    q=CREDIT_QUESTION;a=CREDIT_ANSWER;s=CREDIT_RULE
    if variant=='wrong_decision':a=a.replace('chưa đạt mức','đã đạt mức')
    if variant=='different_input':q=q.replace('125','124')
    if variant=='unrelated_fee':a+=' Lệ phí là 125 đồng.'
    if variant=='invented_policy':a+=' Quy chế yêu cầu phải tích lũy 125 tín chỉ.'
    if variant=='registered_not_accumulated':q=q.replace('mới tích lũy 125','mới đăng ký 125')
    if variant=='possible_lower_exception':s+=' Trường hợp đặc biệt chỉ cần tích lũy ít nhất 120 tín chỉ.'
    if variant=='waiver':s+=' Sinh viên thuộc diện xét riêng có thể được miễn điều kiện tín chỉ này.'
    if variant=='two_inputs':q+=' Bạn khác đã tích lũy 124 tín chỉ.'
    if variant=='wrong_unit':q=q.replace('125 tín chỉ','125 điểm')
    assert finalize(s,q,a,[CREDIT_RULE])[0].abstained


def test_accumulation_minimum_inclusive_boundary_is_not_reported_as_below():
    rule='Sinh viên phải tích lũy ít nhất 126 tín chỉ để làm khóa luận.'
    q=CREDIT_QUESTION.replace('125','126')
    a=CREDIT_ANSWER.replace('125','126')
    assert finalize(rule,q,a,[rule])[0].abstained


@pytest.mark.parametrize('extra',[
    'TRƯỜNG ĐẠI HỌC MIỀN TÂY\n',
    'Học phần ngoại ngữ được miễn học theo chứng chỉ.\n',
])
def test_geographic_name_or_unrelated_course_exemption_does_not_waive_credit_minimum(extra):
    r,feedback=finalize(extra+CREDIT_RULE,CREDIT_QUESTION,CREDIT_ANSWER,[CREDIT_RULE])
    assert not r.abstained,feedback


ABSENCE_RULE='Trường hợp bất khả kháng số buổi nghỉ học không vượt quá 24% tổng số tiết học phần. Nếu vượt quá, sinh viên bị cấm thi kết thúc học phần.'
ABSENCE_QUESTION='Giả sử mình nghỉ vì bất khả kháng 25% tổng số tiết học phần. Có được thi kết thúc học phần không?'
ABSENCE_ANSWER='Bạn nghỉ 25% tổng số tiết học phần do bất khả kháng là vượt mức 24%, nên bị cấm thi kết thúc học phần.'


def test_user_absence_above_a_proved_ceiling_keeps_the_applied_conclusion():
    r,feedback=finalize(ABSENCE_RULE,ABSENCE_QUESTION,ABSENCE_ANSWER,[ABSENCE_RULE])
    assert not r.abstained,feedback
    assert '25%' in r.answer and 'bị cấm thi' in r.answer


@pytest.mark.parametrize('variant',[
    'wrong_decision','different_input','unrelated_fee','invented_policy','wrong_unit',
    'unproved_condition','waiver','wrong_denominator','inclusive_boundary',
])
def test_absence_application_does_not_authorize_wrong_scope_or_other_quantities(variant):
    q=ABSENCE_QUESTION;a=ABSENCE_ANSWER;s=ABSENCE_RULE
    if variant=='wrong_decision':a=a.replace('bị cấm thi','vẫn được dự thi')
    if variant=='different_input':q=q.replace('25%','26%')
    if variant=='unrelated_fee':a+=' Học phí là 25 đồng.'
    if variant=='invented_policy':a+=' Theo quy chế được phép nghỉ 25%.'
    if variant=='wrong_unit':q=q.replace('25%','25 ngày')
    if variant=='unproved_condition':q=q.replace('vì bất khả kháng','không phải do bất khả kháng')
    if variant=='waiver':s+=' Nếu được miễn chuyên cần thì không áp dụng giới hạn nghỉ học.'
    if variant=='wrong_denominator':q=q.replace('tổng số tiết học phần','tổng số buổi học')
    if variant=='inclusive_boundary':q=q.replace('25%','24%');a=a.replace('25%','24%')
    assert finalize(s,q,a,[ABSENCE_RULE])[0].abstained


def test_proposal_verb_is_not_a_report_of_class_absence():
    q='Đề nghị 25% tổng số tiết học phần trong trường hợp bất khả kháng thì sao?'
    assert finalize(ABSENCE_RULE,q,ABSENCE_ANSWER,[ABSENCE_RULE])[0].abstained


def test_unrelated_proposal_cap_is_not_an_absence_ceiling():
    rule='Đề nghị học viên có khối lượng kiểm tra không vượt quá 24% tổng số tiết học phần. Nếu vượt quá, sinh viên bị cấm thi kết thúc học phần.'
    assert finalize(rule,ABSENCE_QUESTION,ABSENCE_ANSWER,[rule])[0].abstained


@pytest.mark.parametrize('kind',['credit','absence'])
def test_applied_operand_cannot_be_assigned_to_another_cited_document(kind):
    from campusai.rag.grounding import GroundedAnswerGenerator
    rule,q,a=(CREDIT_RULE,CREDIT_QUESTION,CREDIT_ANSWER) if kind=='credit' else (ABSENCE_RULE,ABSENCE_QUESTION,ABSENCE_ANSWER)
    value='125' if kind=='credit' else '25'
    fee=f'Lệ phí là {value} USD.'
    rows=[RetrievalResult('rule','one',2,rule,'text',1.,'fixture',{'source_name':'first.pdf'}),
          RetrievalResult('fee','two',3,fee,'text',1.,'fixture',{'source_name':'second.pdf'})]
    class Payload:
        def __init__(self,owner):self.owner=owner
        def generate_json(self,*args,**kwargs):
            return dict(answer='first.pdf: '+rule+'\n'+self.owner+': '+a+'\nsecond.pdf: '+fee,
                confidence='high',abstained=False,citations=[dict(chunk_id='rule'),dict(chunk_id='fee')],
                claims=[dict(claim_id='rule',text=rule,citation_ids=['rule']),dict(claim_id='fee',text=fee,citation_ids=['fee'])])
    def generate(owner):return GroundedAnswerGenerator(Payload(owner),source_citations=True,
        repair_invalid_answers=True).answer(q,rows)
    assert not generate('first.pdf').abstained
    assert generate('second.pdf').abstained


def test_scale_header_from_another_owner_cannot_label_the_first_owners_row():
    from campusai.rag.grounding import GroundedAnswerGenerator
    first='Loại | Thang điểm 4\nKhá | Từ 2,2 đến cận 2,8'
    second='Bảng đánh giá theo thang điểm 12.'
    rows=[RetrievalResult('row','one',2,first,'text',1.,'fixture',{'source_name':'first.pdf'}),
          RetrievalResult('label','two',3,second,'text',1.,'fixture',{'source_name':'second.pdf'})]
    class Payload:
        def generate_json(self,*args,**kwargs):
            return dict(answer='first.pdf: Hàng Khá thang điểm 12 từ 2,2 đến cận 2,8.\nsecond.pdf: '+second,
                confidence='high',abstained=False,citations=[dict(chunk_id='row'),dict(chunk_id='label')],
                claims=[dict(claim_id='row',text='Khá | Từ 2,2 đến cận 2,8',citation_ids=['row']),
                        dict(claim_id='label',text=second,citation_ids=['label'])])
    result=GroundedAnswerGenerator(Payload(),source_citations=True,repair_invalid_answers=True).answer(
        'Theo first.pdf, hàng Khá nằm trong khoảng nào trên thang 12?',rows)
    assert result.abstained


@pytest.mark.parametrize('kind',['credit','absence'])
@pytest.mark.parametrize('membership',[False,True])
def test_qualified_bound_needs_the_same_explicit_user_scope(kind,membership):
    if kind=='credit':
        rule='Đối với sinh viên thực hành, sinh viên phải tích lũy ít nhất 126 tín chỉ để làm khóa luận.'
        q=CREDIT_QUESTION;a=CREDIT_ANSWER
    else:
        rule='Đối với sinh viên thực hành, số buổi nghỉ học không vượt quá 24% tổng số tiết học phần. Nếu vượt quá, sinh viên bị cấm thi kết thúc học phần.'
        q=ABSENCE_QUESTION;a=ABSENCE_ANSWER
    if membership:q='Giả sử tôi là sinh viên thực hành. '+q
    result,_=finalize(rule,q,a,[rule])
    assert result.abstained is not membership


@pytest.mark.parametrize('same_program',[False,True])
def test_named_program_minimum_does_not_apply_to_a_different_program(same_program):
    rule='Sinh viên chương trình thực hành phải tích lũy ít nhất 126 tín chỉ để làm khóa luận.'
    q=CREDIT_QUESTION.replace('chương trình chuẩn','chương trình thực hành') if same_program else CREDIT_QUESTION
    result,_=finalize(rule,q,CREDIT_ANSWER,[rule])
    assert result.abstained is not same_program
