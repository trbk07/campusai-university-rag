import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult
RULE='Điểm học phần là tổng điểm thành phần nhân với trọng số tương ứng. Điểm quá trình có trọng số 40%, điểm thi kết thúc học phần có trọng số 60%.'
QUESTION='Một học phần chấm thông thường, điểm quá trình8,0 và thi kết thúc6,0: điểm học phần là bao nhiêu?'
ANSWER='Với điểm quá trình là 8,0 và điểm thi kết thúc là 6,0, điểm học phần tính được là 6,8.'
def check(answer=ANSWER,question=QUESTION,rule=RULE,claim=RULE):
    row=RetrievalResult('s','d',1,rule,'text',1.,'fixture',{})
    return _grounding_finalize(answer,(Citation('s','d',1,rule),),
        dict(claims=[dict(claim_id='r',text=claim,citation_ids=['s'])]),[row],'vi',question=question)
def test_source_coefficients_and_user_marks_are_separate_provenance_roles():
    assert not check().abstained
@pytest.mark.parametrize('process,final,result',[(9,7,'7,8'),(5,4,'4,4'),(0,10,'6,0')])
def test_exact_arithmetic_does_not_contain_a_fixed_benchmark_answer(process,final,result):
    q=QUESTION.replace('8,0',str(process)).replace('6,0',str(final))
    a=ANSWER.replace('8,0',str(process)).replace('6,0',str(final)).replace('6,8',result)
    assert not check(a,q).abstained
@pytest.mark.parametrize('failure',['result','input','swapped','fee','policy','unit','missing_weight','bad_sum','no_product','conditional','user_weights','other_subject'])
def test_wrong_operands_results_units_and_policy_scope_remain_rejected(failure):
    a=ANSWER;q=QUESTION;r=RULE;c=RULE
    if failure=='result':a=a.replace('6,8','6,9')
    if failure=='input':a=a.replace('8,0','8,1')
    if failure=='swapped':a=a.replace('quá trình là 8,0','quá trình là 6,0').replace('thi kết thúc là 6,0','thi kết thúc là 8,0')
    if failure=='fee':a+=' Học phí là 8,0 đồng.'
    if failure=='policy':a='Theo quy định, '+a
    if failure=='unit':a=a.replace('6,8','6,8 tín chỉ')
    if failure=='missing_weight':r=r.replace('60%','');c=r
    if failure=='bad_sum':r=r.replace('60%','50%');c=r
    if failure=='no_product':r=r.replace('nhân với trọng số tương ứng','là mức cao nhất');c=r
    if failure=='conditional':r='Ngoại trừ trường hợp đặc biệt: '+r;c=r
    if failure=='user_weights':q=q.replace('quá trình8,0','quá trình8,0 chiếm 50%')
    if failure=='other_subject':q=q.replace('quá trình','chuyên cần')
    assert check(a,q,r,c).abstained
