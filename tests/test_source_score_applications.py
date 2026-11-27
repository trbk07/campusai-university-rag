"""Literal typed bounds can verify user score inputs without making policy."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult

SCALE='Điểm rèn luyện được phân loại như sau:\nNổi bật: Từ 91 đến 100 điểm;\nVững: Từ 77 đến dưới 91 điểm;\nCần cải thiện: Từ 50 đến dưới 77 điểm;'
QUESTION='Điểm rèn luyện 84 đã thuộc loại Nổi bật chưa?'
ANSWER='Điểm rèn luyện 84 chưa thuộc loại Nổi bật. Nổi bật: Từ 91 đến 100 điểm; Vững: Từ 77 đến dưới 91 điểm.'


def finalize(question=QUESTION,answer=ANSWER,source=SCALE,claims=None):
    claims=claims or ['Nổi bật: Từ 91 đến 100 điểm;','Vững: Từ 77 đến dưới 91 điểm;']
    row=RetrievalResult('scale','manual',8,source,'text',1.,'fixture',{})
    return _grounding_finalize(answer,(Citation('scale','manual',8,source),),
        {'claims':[dict(claim_id=str(i),text=c,citation_ids=['scale']) for i,c in enumerate(claims)]},
        [row],'vi',question=question)


def test_score_band_labels_and_endpoints_are_source_defined():
    assert not finalize().abstained


@pytest.mark.parametrize('value,label',[(91,'Nổi bật'),(100,'Nổi bật'),(77,'Vững'),(90,'Vững')])
def test_half_open_and_inclusive_boundaries_are_distinct(value,label):
    q=f'Điểm rèn luyện {value} thuộc loại nào?'
    a=f'Điểm rèn luyện {value} thuộc loại {label}. '+ANSWER.partition('. ')[2]
    assert not finalize(q,a).abstained


@pytest.mark.parametrize('value,label',[(91,'Vững'),(77,'Cần cải thiện'),(100,'Vững')])
def test_a_literal_bound_still_cannot_be_assigned_to_the_wrong_band(value,label):
    q=f'Điểm rèn luyện {value} thuộc loại nào?'
    a=f'Điểm rèn luyện {value} thuộc loại {label}. '+ANSWER.partition('. ')[2]
    assert finalize(q,a).abstained


def test_a_known_endpoint_does_not_license_an_unknown_category():
    assert finalize('Điểm rèn luyện 91 thuộc loại nào?',
        'Điểm rèn luyện 91 thuộc loại Đặc biệt. '+ANSWER.partition('. ')[2]).abstained


@pytest.mark.parametrize('value,valid',[(38,True),(49,True),(50,False)])
def test_one_sided_source_bands_retain_the_strict_upper_boundary(value,valid):
    rule=SCALE+'\nChưa đạt: Dưới 50 điểm;'
    q=f'Điểm rèn luyện {value} thuộc loại nào?'
    a=f'Điểm rèn luyện {value} thuộc loại Chưa đạt. Chưa đạt: Dưới 50 điểm;'
    assert finalize(q,a,rule,['Chưa đạt: Dưới 50 điểm;']).abstained is not valid


@pytest.mark.parametrize('variant',['wrong_conclusion','different_input','new_fee','policy_substitution',
    'conflict','outside','unknown_field','discipline','unbound','two_inputs'])
def test_unsupported_scope_or_numeric_occurrences_remain_rejected(variant):
    q=QUESTION;a=ANSWER;s=SCALE;claims=None
    if variant=='wrong_conclusion':a=a.replace('chưa thuộc','thuộc')
    if variant=='different_input':q=q.replace('84','83')
    if variant=='new_fee':a+=' Lệ phí là 84 đồng.'
    if variant=='policy_substitution':a+=' Loại Nổi bật bắt đầu từ 84 điểm.'
    if variant=='conflict':s+='\nNổi bật: Từ 81 đến 100 điểm;'
    if variant=='outside':q=q.replace('84','101');a=a.replace('84','101')
    if variant=='unknown_field':q=q.replace('rèn luyện','kiểm tra');a=a.replace('rèn luyện','kiểm tra')
    if variant=='discipline':q+=' Nếu đang bị kỷ luật cảnh cáo thì sao?'
    if variant=='unbound':a='Với mức 84, chưa thuộc loại Nổi bật. '+ANSWER.partition('. ')[2]
    if variant=='two_inputs':q+=' Còn điểm rèn luyện 95?'
    assert finalize(q,a,s,claims).abstained


ATTENDANCE=('Học phần thực hành phải tham dự tối thiểu 100% số tiết; '
            'học phần lý thuyết phải tham dự tối thiểu 78% số tiết.')


def test_attendance_uses_the_explicit_teaching_scope_and_colloquial_verb():
    q='Em chỉ dự 69% số tiết lý thuyết thì có đủ chuyên cần không?'
    a=ATTENDANCE+' Sinh viên chỉ dự 69% số tiết lý thuyết là không đủ điều kiện chuyên cần.'
    assert not finalize(q,a,ATTENDANCE,[ATTENDANCE]).abstained


@pytest.mark.parametrize('variant',['wrong_scope','wrong_decision','input_as_policy','unknown_scope','output_scope'])
def test_attendance_cannot_borrow_another_activitys_bound(variant):
    q='Em chỉ dự 69% số tiết lý thuyết thì có đủ chuyên cần không?'
    a=ATTENDANCE+' Sinh viên chỉ dự 69% số tiết lý thuyết là không đủ điều kiện chuyên cần.'
    if variant=='wrong_scope':q=q.replace('lý thuyết','thực hành');a=a.replace('69% số tiết lý thuyết','69% số tiết thực hành').replace('không đủ','đủ')
    if variant=='wrong_decision':a=a.replace('không đủ','đủ')
    if variant=='input_as_policy':a+=' Theo quy định sinh viên phải dự 69% số tiết lý thuyết.'
    if variant=='unknown_scope':q=q.replace(' lý thuyết','');a=a.replace('69% số tiết lý thuyết','69% số tiết')
    if variant=='output_scope':a=a.replace('69% số tiết lý thuyết','69% số tiết thực hành')
    assert finalize(q,a,ATTENDANCE,[ATTENDANCE]).abstained


WARNING=('Sau mỗi học kỳ, sinh viên được cảnh báo học tập nếu điểm trung bình học kỳ đạt '
    'dưới 0,7 đối với học kỳ đầu của khóa học, dưới 1,2 đối với các học kỳ tiếp theo.')
WARNING_Q='Điểm trung bình học kỳ đầu khóa là 0,9 thì có bị cảnh báo theo riêng ngưỡng điểm học kỳ đầu không?'
WARNING_A='Điểm trung bình học kỳ đầu khóa là 0,9 sẽ không bị cảnh báo theo ngưỡng điểm học kỳ đầu. '+WARNING


@pytest.mark.parametrize('value,negative', [('0,9',True),('0,7',True),('0,6',False)])
def test_term_scoped_warning_uses_strict_source_threshold(value,negative):
    q=WARNING_Q.replace('0,9',value)
    a=WARNING_A.replace('0,9',value)
    if not negative:a=a.replace('không bị','bị')
    assert not finalize(q,a,WARNING,[WARNING]).abstained


@pytest.mark.parametrize('variant',['wrong_scope','wrong_input','wrong_decision','all_warnings',
    'new_fee','conflict','exception','unknown_term','threshold_as_input'])
def test_warning_premise_is_not_a_source_fact_or_overall_guarantee(variant):
    q=WARNING_Q;a=WARNING_A;s=WARNING
    if variant=='wrong_scope':q=q.replace('đầu khóa','tiếp theo').replace('học kỳ đầu','học kỳ tiếp theo')
    if variant=='wrong_input':q=q.replace('0,9','1,1')
    if variant=='wrong_decision':a=a.replace('không bị','bị')
    if variant=='all_warnings':a=a.replace('theo ngưỡng điểm học kỳ đầu','vì mọi lý do')
    if variant=='new_fee':a+=' Lệ phí là 0,9 đồng.'
    if variant=='conflict':s+=' Điểm trung bình học kỳ dưới 1,1 đối với học kỳ đầu của khóa học thì bị cảnh báo học tập.'
    if variant=='exception':s='Ngoại trừ sinh viên thuộc diện đặc biệt, '+s
    if variant=='unknown_term':q=q.replace('đầu khóa','').replace('học kỳ đầu','học kỳ')
    if variant=='threshold_as_input':a+=' Ngưỡng cảnh báo là dưới 0,9 đối với học kỳ đầu của khóa học.'
    assert finalize(q,a,s,[WARNING]).abstained


@pytest.mark.parametrize('course,expected_abstain',[('laboratory',True),('lecture',False)])
def test_english_attendance_also_binds_its_teaching_scope(course,expected_abstain):
    rule=f'For {course} courses, attendance must be at least 78%.'
    q='My attendance is 66% in the lecture course. Does it meet the minimum?'
    a=rule+' With attendance of 66%, this does not meet the attendance minimum.'
    assert finalize(q,a,rule,[rule]).abstained is expected_abstain
