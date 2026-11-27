"""A hypothetical recognition amount is checked against the source's actual cap."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult

RULE='Số tín chỉ được công nhận từ cơ sở đào tạo khác không được vượt quá 35% tổng số tín chỉ của chương trình từ xa.'
QUESTION='Giả sử chương trình từ xa có tổng cộng 80 tín chỉ, mình muốn xin công nhận 29 tín chỉ đã tích lũy ở trường khác. Số lượng đó có vượt trần không?'
APPLICATION='Với chương trình 80 tín chỉ, trần tối đa là 28 tín chỉ, do đó việc đề nghị công nhận 29 tín chỉ đã vượt quá giới hạn cho phép.'


def finalize(application=APPLICATION,*,question=QUESTION,rule=RULE,original=None):
    row=RetrievalResult('rule','owner',5,original or rule,'text',1.,'fixture',{})
    feedback=[]
    answer=_grounding_finalize(rule+' '+application,(Citation('rule','owner',5,rule),),
        {'claims':[dict(claim_id='c',text=rule,citation_ids=['rule'])]},[row],'vi',question=question,
        validation_feedback=feedback)
    return answer,feedback


def test_correct_typed_hypothetical_calculation_survives_without_loosening_source_checks():
    answer,feedback=finalize()
    assert not answer.abstained,feedback
    assert APPLICATION in answer.answer


@pytest.mark.parametrize('proposal,total,percent,cap',[
    ('47','123','37,5','46,125'),('11','50','20','10'),('1','20','0','0'),('101','100','100','100'),
])
def test_values_and_fractional_results_are_read_instead_of_assuming_a_standard_cap(proposal,total,percent,cap):
    rule=RULE.replace('35%',percent+'%')
    question=QUESTION.replace('80 tín chỉ',total+' tín chỉ').replace('29 tín chỉ',proposal+' tín chỉ')
    application=APPLICATION.replace('80 tín chỉ',total+' tín chỉ').replace('28 tín chỉ',cap+' tín chỉ').replace('29 tín chỉ',proposal+' tín chỉ')
    assert not finalize(application,question=question,rule=rule)[0].abstained


@pytest.mark.parametrize('variant',[
    'wrong_cap','wrong_proposal','wrong_total','wrong_comparison','no_hypothesis','foreign_program',
    'other_quantity','conditional_rule','conflicting_rule','other_denominator','invented_rounding',
])
def test_arithmetic_scope_conditions_and_units_remain_fail_closed(variant):
    q=QUESTION;a=APPLICATION;r=RULE;original=None
    if variant=='wrong_cap':a=a.replace('28 tín chỉ','27 tín chỉ')
    if variant=='wrong_proposal':a=a.replace('29 tín chỉ','30 tín chỉ')
    if variant=='wrong_total':a=a.replace('80 tín chỉ','81 tín chỉ')
    if variant=='wrong_comparison':a=a.replace('đã vượt quá','không vượt quá')
    if variant=='no_hypothesis':q=q.replace('Giả sử','Thực tế')
    if variant=='foreign_program':q=q.replace('từ xa','chính quy')
    if variant=='other_quantity':a=a.replace('trần tối đa là 28 tín chỉ','học phí là 28 đồng')
    if variant=='conditional_rule':r=r.replace('Số tín chỉ','Nếu có chấp thuận riêng, số tín chỉ')
    if variant=='conflicting_rule':original=r+'\n'+r.replace('35%','40%')
    if variant=='other_denominator':r=r.replace('của chương trình từ xa','đăng ký trong học kỳ')
    if variant=='invented_rounding':a=a.replace('28 tín chỉ','28,5 tín chỉ')
    assert finalize(a,question=q,rule=r,original=original)[0].abstained


def test_policy_only_draft_is_completed_from_the_actual_source_and_question():
    answer,feedback=finalize(application='')
    assert not answer.abstained,feedback
    assert 'trần tối đa là 28 tín chỉ' in answer.answer
    assert 'công nhận 29 tín chỉ vượt quá' in answer.answer


@pytest.mark.parametrize('proposal',['28','27'])
def test_equal_or_lower_amount_does_not_imply_recognition_is_guaranteed(proposal):
    question=QUESTION.replace('29 tín chỉ',proposal+' tín chỉ')
    application=APPLICATION.replace('29 tín chỉ',proposal+' tín chỉ').replace('đã vượt quá giới hạn cho phép','không vượt quá giới hạn riêng về số lượng này')
    answer,feedback=finalize(application,question=question)
    assert not answer.abstained,feedback
    assert 'không vượt quá' in answer.answer


@pytest.mark.parametrize('variant',['strict_cap','wrong_role','no_external_scope','unlimited_recognition','other_programme'])
def test_unproved_assumptions_and_strict_bounds_are_never_licensed(variant):
    question=QUESTION;rule=RULE;application=APPLICATION
    if variant=='strict_cap':rule=rule.replace('không được vượt quá','dưới')
    if variant=='wrong_role':question=question.replace('xin công nhận','học lại')
    if variant=='no_external_scope':question=question.replace('ở trường khác','tại chính trường mình')
    if variant=='unlimited_recognition':application=application.replace('đã vượt quá giới hạn cho phép','không vượt quá giới hạn và chắc chắn được công nhận')
    if variant=='other_programme':rule=rule.replace('chương trình từ xa','chương trình kỹ sư')
    assert finalize(application,question=question,rule=rule)[0].abstained


def test_meeting_a_quantity_limit_cannot_guarantee_recognition():
    question=QUESTION.replace('29 tín chỉ','28 tín chỉ')
    application=APPLICATION.replace('29 tín chỉ','28 tín chỉ').replace('đã vượt quá giới hạn cho phép',
        'không vượt quá giới hạn riêng về số lượng và chắc chắn được công nhận')
    assert finalize(application,question=question)[0].abstained


def test_another_occurrence_of_a_derived_number_in_a_fee_is_not_whitelisted():
    assert finalize(APPLICATION+' Học phí là 28 đồng.')[0].abstained


def test_policy_completion_does_not_replace_an_existing_wrong_calculation():
    from campusai.rag.proportional_credit_caps import complete_application
    assert complete_application(APPLICATION.replace('28 tín chỉ','27 tín chỉ'),[RULE],QUESTION,
        evidence=[RULE],original=[RULE]) is None


def test_source_bound_completion_does_not_use_a_different_programme():
    from campusai.rag.proportional_credit_caps import complete_application
    assert complete_application(RULE.replace('từ xa','kỹ sư'),[RULE],QUESTION,
        evidence=[RULE],original=[RULE]) is None


def test_a_source_owned_computation_cannot_be_attributed_to_a_different_pdf():
    from campusai.rag.grounding import GroundedAnswerGenerator
    other='Sinh viên nộp hồ sơ cho phòng đào tạo.'
    rows=[RetrievalResult('rule','one',5,RULE,'text',1.,'fixture',{'source_name':'first.pdf'}),
          RetrievalResult('other','two',6,other,'text',1.,'fixture',{'source_name':'second.pdf'})]
    class Draft:
        def __init__(self,owner):self.owner=owner
        def generate_json(self,*args,**kwargs):
            return dict(answer='first.pdf: '+RULE+'\n'+self.owner+': '+APPLICATION+'\nsecond.pdf: '+other,
                confidence='high',abstained=False,citations=[dict(chunk_id='rule'),dict(chunk_id='other')],
                claims=[dict(claim_id='c',text=RULE,citation_ids=['rule']),dict(claim_id='o',text=other,citation_ids=['other'])])
    assert not GroundedAnswerGenerator(Draft('first.pdf'),source_citations=True).answer(QUESTION,rows,'vi').abstained
    assert GroundedAnswerGenerator(Draft('second.pdf'),source_citations=True).answer(QUESTION,rows,'vi').abstained
