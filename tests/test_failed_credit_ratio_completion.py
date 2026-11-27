import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult
RULE='Cảnh báo học tập nếu đồng thời: tổng số tín chỉ không đạt trong học kỳ vượt quá 47% khối lượng đã đăng ký học trong học kỳ; điểm trung bình học kỳ dưới 0,6.'
QUESTION='Em không đạt24 trong40 tín chỉ đã đăng ký. Chỉ dữ kiện này đủ cảnh báo học tập chưa?'
ANSWER=RULE+' Chỉ dữ kiện này chưa đủ để kết luận cảnh báo học tập.'
def run(question=QUESTION,answer=ANSWER,rule=RULE,claim=RULE,quote=RULE):
    row=RetrievalResult('r','one',2,rule,'text',1.,'fixture',{})
    return _grounding_finalize(answer,(Citation('r','one',2,quote),),
        dict(claims=[dict(claim_id='r',text=claim,citation_ids=['r'])]),[row],'vi',question=question)
@pytest.mark.parametrize('failed,total,ratio',[(24,40,'60'),(8,40,'20'),(12,30,'40')])
def test_missing_ratio_is_completed_without_turning_one_ground_into_overall_warning(failed,total,ratio):
    result=run(QUESTION.replace('24',str(failed)).replace('40',str(total)))
    assert not result.abstained
    assert f'{failed}/{total} = {ratio}%' in result.answer
    assert 'chưa đủ để kết luận' in result.answer
    assert any(c.claim_type=='calculation' for c in result.claims)
@pytest.mark.parametrize('failure',['unit','over_total','no_registration','no_warning','unquoted','conflict','inclusive'])
def test_incomplete_or_competing_proofs_do_not_invent_a_ratio(failure):
    q=QUESTION;r=RULE;c=RULE;quote=RULE
    if failure=='unit':q=q.replace('tín chỉ','ngày')
    if failure=='over_total':q=q.replace('24','44')
    if failure=='no_registration':q=q.replace('đã đăng ký','của chương trình')
    if failure=='no_warning':q=q.replace('cảnh báo học tập','công nhận học phần')
    if failure=='unquoted':c='Điểm trung bình học kỳ dưới 0,6.';quote=c
    if failure=='conflict':r+=' '+RULE.replace('47%','42%');c=r;quote=r
    if failure=='inclusive':r=r.replace('vượt quá','từ');c=r;quote=r
    result=run(question=q,answer=ANSWER if c==RULE else c,rule=r,claim=c,quote=quote)
    assert '24/40' not in result.answer

def test_nonterminating_ratio_is_explicitly_approximate():
    result=run(QUESTION.replace('24','3').replace('40','7'))
    assert not result.abstained
    assert '3/7 ≈ 42.857143%' in result.answer
    assert 'không vượt ngưỡng 47%' in result.answer

def test_equal_ratio_does_not_satisfy_a_strict_source_bound():
    result=run(QUESTION.replace('24','47').replace('40','100'))
    assert not result.abstained
    assert '47/100 = 47%' in result.answer
    assert 'không vượt ngưỡng 47%' in result.answer
