import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult
RULE='Điểm trung bình học kỳ đạt dưới 0,6 đối với học kỳ đầu của khóa học, dưới 0,9 đối với các học kỳ tiếp theo.'
QUESTION='Ở học kỳ chính sau kỳ đầu, điểm trung bình học kỳ là1,1. Riêng điểm này có thỏa điều kiện cảnh báo không?'
ANSWER=RULE+' Với dữ kiện điểm trung bình học kỳ là 1,1 ở học kỳ chính sau kỳ đầu (không thỏa điều kiện dưới 0,9), riêng điểm này không thỏa điều kiện cảnh báo.'
def check(answer=ANSWER,question=QUESTION,rule=RULE):
    row=RetrievalResult('s','d',1,rule,'text',1.,'fixture',{})
    return _grounding_finalize(answer,(Citation('s','d',1,rule),),
        dict(claims=[dict(claim_id='r',text=rule,citation_ids=['s'])]),[row],'vi',question=question)
def test_local_score_comparison_uses_the_explicit_term_and_quoted_threshold():
    assert not check().abstained
@pytest.mark.parametrize('failure',['score','threshold','negation','unit','term','unbound','fee','unknown_term'])
def test_local_comparison_does_not_license_other_values_or_terms(failure):
    a=ANSWER;q=QUESTION
    if failure=='score':a=a.replace('là 1,1','là 1,2')
    if failure=='threshold':a=a.replace('điều kiện dưới 0,9','điều kiện dưới 0,6')
    if failure=='negation':a=a.replace('(không thỏa','(thỏa')
    if failure=='unit':a=a.replace('là 1,1','là 1,1 tín chỉ')
    if failure=='term':a=a.replace('ở học kỳ chính sau kỳ đầu','ở học kỳ đầu')
    if failure=='unbound':a=a.replace('điểm trung bình học kỳ là 1,1','mức 1,1')
    if failure=='fee':a+=' Học phí là 1,1 đồng.'
    if failure=='unknown_term':q=q.replace('Ở học kỳ chính sau kỳ đầu, ','')
    assert check(a,q).abstained
