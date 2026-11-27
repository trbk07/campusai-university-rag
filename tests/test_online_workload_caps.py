"""Hypothetical online-workload comparisons need their own cited cap proof."""
import pytest
from campusai.rag.grounding import Citation, _grounding_finalize, GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

RULE='Trường sử dụng tối đa 25% tổng khối lượng của một chương trình đào tạo để thực hiện hoạt động dạy học trực tuyến.'
QUESTION='Giả sử chương trình có tổng khối lượng 80 tín chỉ trong điều kiện tổ chức bình thường. Chuyển 21 tín chỉ sang dạy trực tuyến có vượt mức tối đa không?'
APPLICATION='Với chương trình có tổng khối lượng 80 tín chỉ, mức tối đa là 20 tín chỉ, do đó việc chuyển 21 tín chỉ sang dạy trực tuyến là vượt mức tối đa.'


def finalize(application=APPLICATION, *, question=QUESTION, rule=RULE, original=None):
    row=RetrievalResult('cap','owner',4,original or rule,'text',1.,'fixture',{})
    feedback=[]
    result=_grounding_finalize(rule+' '+application,(Citation('cap','owner',4,rule),),
        {'claims':[dict(claim_id='c',text=rule,citation_ids=['cap'])]},[row],'vi',
        question=question,validation_feedback=feedback)
    return result,feedback


def test_correct_comparison_keeps_the_actual_derived_unit_and_user_operands():
    result,feedback=finalize()
    assert not result.abstained,feedback
    assert APPLICATION in result.answer


@pytest.mark.parametrize('total,proposal,percent,ceiling',[
    ('73','19','25','18,25'),('60','13','20','12'),('50','1','0','0'),('40','41','100','40'),
])
def test_source_percentage_and_exact_fractional_arithmetic_are_not_constants(total,proposal,percent,ceiling):
    q=QUESTION.replace('80 tín chỉ',total+' tín chỉ').replace('21 tín chỉ',proposal+' tín chỉ')
    a=APPLICATION.replace('80 tín chỉ',total+' tín chỉ').replace('20 tín chỉ',ceiling+' tín chỉ').replace('21 tín chỉ',proposal+' tín chỉ')
    r=RULE.replace('25%',percent+'%')
    assert not finalize(a,question=q,rule=r)[0].abstained


@pytest.mark.parametrize('variant',[
    'wrong_total','wrong_proposal','wrong_ceiling','wrong_comparison','not_hypothetical',
    'no_normal_conditions','force_majeure','different_denominator','conditional_cap',
    'conflicting_original','different_programme','uncited_cap','strict_cap','wrong_units',
    'unrelated_number','guaranteed_permission',
])
def test_scope_units_source_and_negative_comparisons_stay_fail_closed(variant):
    q=QUESTION;a=APPLICATION;r=RULE;o=None
    if variant=='wrong_total':a=a.replace('80 tín chỉ','81 tín chỉ')
    if variant=='wrong_proposal':a=a.replace('21 tín chỉ','22 tín chỉ')
    if variant=='wrong_ceiling':a=a.replace('20 tín chỉ','19 tín chỉ')
    if variant=='wrong_comparison':a=a.replace('là vượt mức','là không vượt mức')
    if variant=='not_hypothetical':q=q.replace('Giả sử','Thực tế')
    if variant=='no_normal_conditions':q=q.replace('trong điều kiện tổ chức bình thường','')
    if variant=='force_majeure':q=q.replace('bình thường','bình thường nhưng đang có thiên tai')
    if variant=='different_denominator':r=r.replace('tổng khối lượng của một chương trình đào tạo','tổng số giờ giảng của một học kỳ')
    if variant=='conditional_cap':r='Nếu có phê duyệt riêng, '+r
    if variant=='conflicting_original':o=r+'\n'+r.replace('25%','40%')
    if variant=='different_programme':r=r.replace('chương trình đào tạo','chương trình kỹ sư')
    if variant=='uncited_cap':o='Trường tổ chức giảng dạy trực tiếp.'
    if variant=='strict_cap':r=r.replace('tối đa','dưới')
    if variant=='wrong_units':a=a.replace('20 tín chỉ','20 giờ')
    if variant=='unrelated_number':a+=' Học phí là 20 đồng.'
    if variant=='guaranteed_permission':a=a.replace('là vượt mức tối đa','là vượt mức tối đa nhưng chắc chắn được phép triển khai')
    assert finalize(a,question=q,rule=r,original=o)[0].abstained


def test_policy_only_answer_is_completed_without_claiming_full_permission():
    result,feedback=finalize('')
    assert not result.abstained,feedback
    assert '20 tín chỉ' in result.answer and '21 tín chỉ' in result.answer
    assert 'bình thường' in result.answer


@pytest.mark.parametrize('proposal',['20','19'])
def test_equal_and_lower_proposals_are_only_within_this_quantity_limit(proposal):
    q=QUESTION.replace('21 tín chỉ',proposal+' tín chỉ')
    a=APPLICATION.replace('21 tín chỉ',proposal+' tín chỉ').replace('là vượt mức tối đa','không vượt mức tối đa riêng về số lượng này')
    result,feedback=finalize(a,question=q)
    assert not result.abstained,feedback


def test_full_original_exception_does_not_become_an_unconditional_permission():
    exception='Trong trường hợp thiên tai hoặc dịch bệnh phức tạp, chuyển hình thức giảng dạy theo hướng dẫn riêng của cơ quan có thẩm quyền.'
    result,feedback=finalize(original=RULE+'\n'+exception)
    assert not result.abstained,feedback
    assert 'chắc chắn' not in result.answer


def test_computation_is_not_attributed_to_the_other_pdf():
    other='Sinh viên nộp hồ sơ cho phòng đào tạo.'
    rows=[RetrievalResult('cap','one',4,RULE,'text',1.,'fixture',{'source_name':'first.pdf'}),
          RetrievalResult('other','two',8,other,'text',1.,'fixture',{'source_name':'second.pdf'})]
    class Draft:
        def __init__(self,owner):self.owner=owner
        def generate_json(self,*args,**kwargs):
            return dict(answer='first.pdf: '+RULE+'\n'+self.owner+': '+APPLICATION+'\nsecond.pdf: '+other,
                confidence='high',abstained=False,citations=[dict(chunk_id='cap'),dict(chunk_id='other')],
                claims=[dict(claim_id='c',text=RULE,citation_ids=['cap']),dict(claim_id='o',text=other,citation_ids=['other'])])
    assert not GroundedAnswerGenerator(Draft('first.pdf'),source_citations=True).answer(QUESTION,rows).abstained
    assert GroundedAnswerGenerator(Draft('second.pdf'),source_citations=True).answer(QUESTION,rows).abstained


@pytest.mark.parametrize('prefix',['Không áp dụng: ','Không được dùng quy tắc sau: ','Ví dụ sai: '])
def test_a_negated_or_rejected_rule_is_not_a_cap_premise(prefix):
    assert finalize(rule=prefix+RULE)[0].abstained


@pytest.mark.parametrize('prefix',['không ','không phải ','chưa ','không ở ','chưa ở '])
def test_negated_normal_condition_is_not_treated_as_normal(prefix):
    q=QUESTION.replace('trong điều kiện',prefix+'trong điều kiện')
    assert finalize(question=q)[0].abstained


def test_a_different_programme_cannot_borrow_the_given_total():
    q=QUESTION.replace('có vượt mức tối đa không','cho chương trình khác có vượt mức tối đa không')
    assert finalize(question=q)[0].abstained


def test_permission_claim_before_the_application_is_not_licensed_by_a_quantity_proof():
    a='Chắc chắn được phép triển khai toàn bộ. '+APPLICATION
    assert finalize(a)[0].abstained
