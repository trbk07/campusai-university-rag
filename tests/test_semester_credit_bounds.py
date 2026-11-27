"""Hypothetical per-term bounds require the actual source rule and exclusions."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult

RULE=('Khối lượng đăng ký học tập: Trường hợp tổ chức học kỳ chính: '
    'Số tín chỉ đăng ký học trong mỗi học kỳ chính (không bao gồm các học phần giáo dục thể chất, '
    'giáo dục quốc phòng và an ninh) đảm bảo khối lượng đăng ký tối thiểu không ít hơn 1/2 '
    'khối lượng trung bình một học kỳ theo kế hoạch học tập chuẩn; khối lượng tối đa không vượt quá '
    '7/4 khối lượng trung bình một học kỳ theo kế hoạch học tập chuẩn (không tính học kỳ cuối khóa). '
    'Khối lượng học tập tối thiểu không áp dụng khi không có lớp bắt buộc hoặc tín chỉ còn lại ít hơn tối thiểu.')
CLAIM=RULE.split('Khối lượng học tập tối thiểu không áp dụng')[0].strip()
QUESTION=('Giả sử khối lượng trung bình theo kế hoạch chuẩn là24 tín chỉ/kỳ. Ở kỳ chính không phải kỳ cuối, '
    'không thuộc ngoại lệ tối thiểu và không tính GDTC,GDQP-AN, khoảng tín chỉ đăng ký là bao nhiêu? '
    '43 tín chỉ có vượt trần không?')
ANSWER=('Ở kỳ chính không phải kỳ cuối, không thuộc ngoại lệ tối thiểu và không tính GDTC, GDQP-AN, '
    'khoảng tín chỉ đăng ký là từ 12 đến 42 tín chỉ. Với mức khối lượng trung bình theo kế hoạch chuẩn '
    'là 24 tín chỉ/kỳ, 43 tín chỉ là vượt trần.')

def finalize(answer=ANSWER,question=QUESTION,rule=RULE,claim=CLAIM,quote=CLAIM,other=None):
    rows=[RetrievalResult('policy','one',7,rule,'text',1.,'fixture',{})]
    cites=[Citation('policy','one',7,quote)]
    if other:
        rows.append(RetrievalResult('extra','two',3,other,'text',1.,'fixture',{}))
        cites.append(Citation('extra','two',3,other))
    feedback=[]
    result=_grounding_finalize(answer,tuple(cites),{'claims':[dict(claim_id='policy',text=claim,citation_ids=['policy'])]},
        rows,'vi',question=question,validation_feedback=feedback)
    return result,feedback

def test_exact_source_closed_semester_interval_survives_policy_only_claim():
    result,feedback=finalize()
    assert not result.abstained,feedback
    assert result.answer==ANSWER

@pytest.mark.parametrize('base,low,high,proposal',[(20,10,35,36),(32,16,56,57),(8,4,14,15)])
def test_calculation_uses_actual_premise_and_source_values(base,low,high,proposal):
    q=QUESTION.replace('là24',f'là{base}').replace('43 tín',f'{proposal} tín')
    a=ANSWER.replace('12 đến 42',f'{low} đến {high}').replace('là 24 tín',f'là {base} tín').replace('43 tín',f'{proposal} tín')
    assert not finalize(a,q)[0].abstained

@pytest.mark.parametrize('failure',[
    'wrong_min','wrong_max','wrong_base','wrong_proposal','wrong_comparison','guaranteed_registration',
    'fee_reuses_bound','fee_reuses_input','no_hypothesis','negated_hypothesis','final_term','supplementary_term',
    'exception_unresolved','excluded_courses_unresolved','wrong_unit','wrong_denominator','conflicting_original',
    'uncited_upper','source_condition','strict_upper','zero_denominator','foreign_source',
])
def test_wrong_values_scope_unresolved_conditions_and_unrelated_occurrences_reject(failure):
    a=ANSWER;q=QUESTION;r=RULE;c=CLAIM;quote=CLAIM;other=None
    if failure=='wrong_min':a=a.replace('12 đến','11 đến')
    if failure=='wrong_max':a=a.replace('đến 42','đến 41')
    if failure=='wrong_base':a=a.replace('là 24 tín','là 25 tín')
    if failure=='wrong_proposal':a=a.replace('43 tín','44 tín')
    if failure=='wrong_comparison':a=a.replace('là vượt','là không vượt')
    if failure=='guaranteed_registration':a+=' Bạn chắc chắn được đăng ký.'
    if failure=='fee_reuses_bound':a+=' Học phí là 42 đồng.'
    if failure=='fee_reuses_input':a+=' Học phí là 24 đồng.'
    if failure=='no_hypothesis':q=q.replace('Giả sử','Thực tế')
    if failure=='negated_hypothesis':q=q.replace('Giả sử','Không giả sử')
    if failure=='final_term':q=q.replace('không phải kỳ cuối','là kỳ cuối')
    if failure=='supplementary_term':q=q.replace('kỳ chính','kỳ phụ')
    if failure=='exception_unresolved':q=q.replace('không thuộc ngoại lệ tối thiểu','chưa biết có thuộc ngoại lệ tối thiểu không')
    if failure=='excluded_courses_unresolved':q=q.replace('không tính GDTC,GDQP-AN','tính cả GDTC,GDQP-AN')
    if failure=='wrong_unit':a=a.replace('12 đến 42 tín chỉ','12 đến 42 tháng')
    if failure=='wrong_denominator':r=r.replace('trung bình một học kỳ','tổng số tín chỉ chương trình');c=r;quote=r
    if failure=='conflicting_original':r+='\n'+RULE.replace('7/4','3/2')
    if failure=='uncited_upper':c=c.split(';')[0]+'.';quote=c
    if failure=='source_condition':r='Nếu được chấp thuận riêng: '+r;c=r;quote=r
    if failure=='strict_upper':r=r.replace('không vượt quá','dưới');c=r;quote=r
    if failure=='zero_denominator':r=r.replace('7/4','7/0');c=r;quote=r
    if failure=='foreign_source':other=RULE.replace('7/4','3/2')
    assert finalize(a,q,r,c,quote,other)[0].abstained

def test_equal_to_upper_bound_is_inclusive_without_granting_other_eligibility():
    q=QUESTION.replace('43 tín','42 tín')
    a=ANSWER.replace('43 tín','42 tín').replace('là vượt trần','là không vượt trần')
    assert not finalize(a,q)[0].abstained

def test_nonterminating_fraction_is_never_rounded_into_an_exact_credit_limit():
    r=RULE.replace('1/2','1/7');q=QUESTION.replace('là24','là10')
    a=ANSWER.replace('12 đến 42','1,43 đến 17,5').replace('là 24 tín','là 10 tín')
    assert finalize(a,q,r,r,r)[0].abstained


def test_fractional_credit_results_are_exact_not_truncated():
    q=QUESTION.replace('là24','là10').replace('43 tín','18 tín')
    a=ANSWER.replace('12 đến 42','5 đến 17,5').replace('là 24 tín','là 10 tín').replace('43 tín','18 tín')
    assert not finalize(a,q)[0].abstained


@pytest.mark.parametrize('prefix',[
    'Chỉ áp dụng đối với học viên học lực giỏi: ',
    'Đối với chương trình đặc biệt: ',
    'Nếu đã được trưởng khoa phê duyệt: ',
])
def test_source_heading_conditions_cannot_be_dropped_from_arithmetic(prefix):
    r=prefix+RULE
    assert finalize(rule=r,claim=prefix+CLAIM,quote=prefix+CLAIM)[0].abstained


def test_unparsed_competing_ceiling_cannot_hide_behind_a_recognized_fraction():
    r=RULE+' Khối lượng tối đa không vượt quá 40 tín chỉ.'
    assert finalize(rule=r)[0].abstained


def test_ascii_question_and_answer_preserve_the_same_source_bound_proof():
    from campusai.rag.course_credits import folded
    assert not finalize(folded(ANSWER),folded(QUESTION))[0].abstained


@pytest.mark.parametrize('form',[
    'khối lượng đăng ký là từ 12 đến 42 tín chỉ',
    'khối lượng tín chỉ đăng ký từ 12 đến 42 tín chỉ',
    'khoảng tín chỉ đăng ký là từ 12 tín chỉ đến 42 tín chỉ',
    'tối thiểu 12 tín chỉ và tối đa 42 tín chỉ',
])
def test_equivalent_explicit_interval_and_named_bound_forms_keep_their_roles(form):
    answer=ANSWER.replace('khoảng tín chỉ đăng ký là từ 12 đến 42 tín chỉ',form)
    assert not finalize(answer)[0].abstained


@pytest.mark.parametrize('form',[
    'tối thiểu 42 tín chỉ và tối đa 12 tín chỉ',
    'tối thiểu 11 tín chỉ và tối đa 42 tín chỉ',
    'tối thiểu 12 tín chỉ và tối đa 41 tín chỉ',
])
def test_named_bound_roles_cannot_be_swapped_or_rounded(form):
    answer=ANSWER.replace('khoảng tín chỉ đăng ký là từ 12 đến 42 tín chỉ',form)
    assert finalize(answer)[0].abstained
