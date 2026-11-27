"""A duration increase uses the source's roles, rate and inclusive minimum."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize,GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

RULE='Đào tạo hệ linh hoạt dài hơn hệ tập trung tối thiểu 25% của cùng chương trình đào tạo.'
QUESTION='Giả sử chương trình hệ tập trung kéo dài 4 năm. Với cùng chương trình, hệ linh hoạt chỉ kéo dài 4,6 năm thì đã đáp ứng thời gian tối thiểu chưa?'
APPLICATION='Với chương trình hệ tập trung kéo dài 4 năm, hệ linh hoạt phải kéo dài tối thiểu 5 năm, do đó thời gian 4,6 năm chưa đáp ứng thời gian tối thiểu.'

def finalize(application=APPLICATION,*,question=QUESTION,rule=RULE,original=None):
    row=RetrievalResult('rule','owner',3,original or rule,'text',1.,'fixture',{})
    feedback=[]
    result=_grounding_finalize(rule+' '+application,(Citation('rule','owner',3,rule),),
        {'claims':[dict(claim_id='c',text=rule,citation_ids=['rule'])]},[row],'vi',question=question,validation_feedback=feedback)
    return result,feedback

def test_computed_minimum_and_typed_observation_survive_source_validation():
    result,feedback=finalize()
    assert not result.abstained,feedback
    assert APPLICATION in result.answer

@pytest.mark.parametrize('base,target,percent,minimum',[
    ('3','3,5','30','3,9'),('6','6,1','12,5','6,75'),('2','3','100','4'),
])
def test_values_and_fractional_minima_come_from_question_and_source(base,target,percent,minimum):
    q=QUESTION.replace('4 năm',base+' năm').replace('4,6 năm',target+' năm')
    a=(f'Với chương trình hệ tập trung kéo dài {base} năm, hệ linh hoạt phải kéo dài tối thiểu {minimum} năm, '
       f'do đó thời gian {target} năm chưa đáp ứng thời gian tối thiểu.')
    r=RULE.replace('25%',percent+'%')
    assert not finalize(a,question=q,rule=r)[0].abstained

@pytest.mark.parametrize('target',['5','5,2'])
def test_equal_or_longer_duration_meets_only_the_stated_time_minimum(target):
    q=QUESTION.replace('4,6 năm',target+' năm')
    a=APPLICATION.replace('4,6 năm',target+' năm').replace('chưa đáp ứng','đã đáp ứng')
    assert not finalize(a,question=q)[0].abstained

@pytest.mark.parametrize('variant',[
    'wrong_base','wrong_target','wrong_minimum','wrong_comparison','wrong_unit',
    'not_hypothetical','not_same_programme','different_programme','swapped_source_roles',
    'conflicting_original','uncited_rule','conditional_rule','negated_rule','graduation_guarantee','extra_quantity',
])
def test_unproved_arithmetic_units_roles_conditions_and_permissions_stay_rejected(variant):
    q=QUESTION;a=APPLICATION;r=RULE;o=None
    if variant=='wrong_base':a=a.replace('4 năm','4,1 năm')
    if variant=='wrong_target':a=a.replace('4,6 năm','4,7 năm')
    if variant=='wrong_minimum':a=a.replace('5 năm','4,9 năm')
    if variant=='wrong_comparison':a=a.replace('chưa đáp ứng','đã đáp ứng')
    if variant=='wrong_unit':a=a.replace('4,6 năm','4,6 tháng')
    if variant=='not_hypothetical':q=q.replace('Giả sử','Thực tế')
    if variant=='not_same_programme':q=q.replace('Với cùng chương trình','Không phải cùng chương trình')
    if variant=='different_programme':q=q.replace('Với cùng chương trình','Với chương trình khác')
    if variant=='swapped_source_roles':r=r.replace('linh hoạt','TEMP').replace('tập trung','linh hoạt').replace('TEMP','tập trung')
    if variant=='conflicting_original':o=r+'\n'+r.replace('25%','40%')
    if variant=='uncited_rule':o='Chương trình được tổ chức theo học kỳ.'
    if variant=='conditional_rule':r='Nếu được phê duyệt riêng, '+r
    if variant=='negated_rule':r='Không áp dụng: '+r
    if variant=='graduation_guarantee':a+=' Do đó chắc chắn được tốt nghiệp.'
    if variant=='extra_quantity':a+=' Học phí là 5 đồng.'
    assert finalize(a,question=q,rule=r,original=o)[0].abstained

def test_correct_comparison_does_not_need_the_derived_minimum_to_be_printed():
    a=APPLICATION.replace('hệ linh hoạt phải kéo dài tối thiểu 5 năm, do đó ','')
    # Keep the observed mode explicit when no calculated target was named.
    a=a.replace('thời gian 4,6 năm','thời gian hệ linh hoạt 4,6 năm')
    assert not finalize(a)[0].abstained

def test_role_names_are_read_from_the_source_instead_of_a_fixed_training_mode_list():
    r=RULE.replace('linh hoạt','bán thời gian').replace('tập trung','toàn thời gian')
    q=QUESTION.replace('linh hoạt','bán thời gian').replace('tập trung','toàn thời gian')
    a=APPLICATION.replace('linh hoạt','bán thời gian').replace('tập trung','toàn thời gian')
    assert not finalize(a,question=q,rule=r)[0].abstained

def test_inclusive_nonconditional_parenthesis_does_not_change_the_compared_mode():
    r=RULE.replace('hệ linh hoạt','hệ linh hoạt (bao gồm cả ngành chuyên sâu)')
    assert not finalize(rule=r)[0].abstained

def test_minimum_is_not_completed_by_replacing_an_existing_wrong_application():
    assert finalize(APPLICATION.replace('5 năm','4,9 năm'))[0].abstained

def test_a_computed_duration_cannot_be_attributed_to_a_different_pdf():
    other='Sinh viên nộp hồ sơ tại Khoa.'
    rows=[RetrievalResult('rule','one',3,RULE,'text',1.,'fixture',{'source_name':'one.pdf'}),
          RetrievalResult('other','two',4,other,'text',1.,'fixture',{'source_name':'two.pdf'})]
    class Draft:
        def __init__(self,owner):self.owner=owner
        def generate_json(self,*args,**kwargs):
            return dict(answer='one.pdf: '+RULE+'\n'+self.owner+': '+APPLICATION+'\ntwo.pdf: '+other,
                confidence='high',abstained=False,citations=[dict(chunk_id='rule'),dict(chunk_id='other')],
                claims=[dict(claim_id='r',text=RULE,citation_ids=['rule']),dict(claim_id='o',text=other,citation_ids=['other'])])
    assert not GroundedAnswerGenerator(Draft('one.pdf'),source_citations=True).answer(QUESTION,rows).abstained
    assert GroundedAnswerGenerator(Draft('two.pdf'),source_citations=True).answer(QUESTION,rows).abstained

@pytest.mark.parametrize('text,unit',[('4 năm','years'),('4 years','years'),('4 tháng','months'),('4 tuần','weeks')])
def test_duration_units_are_owned_quantities_for_cross_pdf_checks(text,unit):
    from decimal import Decimal
    from campusai.rag.presentation import quantities
    assert quantities(text)[Decimal(4)]=={unit}

def test_bare_observed_duration_keeps_the_unique_target_from_the_question():
    a='Với chương trình hệ tập trung kéo dài 4 năm, thời gian 4,6 năm chưa đáp ứng thời gian tối thiểu.'
    assert not finalize(a)[0].abstained

def test_bare_observed_duration_can_use_the_proven_hypothetical_base_in_the_question():
    assert not finalize('Thời gian 4,6 năm chưa đáp ứng thời gian tối thiểu.')[0].abstained

@pytest.mark.parametrize('application',[
    'Với chương trình hệ tập trung kéo dài 4 năm, thời gian 4,7 năm chưa đáp ứng thời gian tối thiểu.',
    'Thời gian hệ tập trung 4,6 năm chưa đáp ứng thời gian tối thiểu.',
    'Thời gian 4,6 năm đã đáp ứng thời gian tối thiểu.',
])
def test_an_implicit_role_cannot_change_the_quantity_explicit_mode_or_conclusion(application):
    assert finalize(application)[0].abstained

def test_same_unit_month_operands_need_no_invented_year_conversion():
    assert not finalize(APPLICATION.replace('năm','tháng'),question=QUESTION.replace('năm','tháng'))[0].abstained

def test_a_complete_mode_name_is_not_replaced_by_a_shorter_mode_name_inside_it():
    r=RULE.replace('linh hoạt','nâng cao tập trung')
    q=QUESTION.replace('linh hoạt','nâng cao tập trung')
    a=APPLICATION.replace('linh hoạt','nâng cao tập trung')
    assert not finalize(a,question=q,rule=r)[0].abstained
