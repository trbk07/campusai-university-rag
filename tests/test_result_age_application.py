"""Reported age is an operand; only the cited policy supplies the age limit."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult

RULE='Thời điểm hoàn thành không quá 07 năm tính tới thời điểm xét công nhận, chuyển đổi.'
QUESTION='Riêng về tuổi kết quả, môn hoàn thành cách 8 năm còn trong hạn công nhận không?'
ANSWER='Kết quả chỉ được xét khi thời điểm hoàn thành không quá 07 năm tính tới thời điểm xét công nhận, chuyển đổi. Kết quả hoàn thành cách đây 8 năm không còn trong hạn để được xem xét công nhận.'

def check(answer=ANSWER,question=QUESTION,rule=RULE,claim=RULE):
    row=RetrievalResult('policy','owner',1,rule,'text',1.,'fixture',{})
    return _grounding_finalize(answer,(Citation('policy','owner',1,rule),),
        dict(claims=[dict(claim_id='rule',text=claim,citation_ids=['policy'])]),[row],'vi',question=question)

@pytest.mark.parametrize('age,cap',[(8,7),(11,9),(4,3)])
def test_reported_age_exceeds_the_source_defined_maximum(age,cap):
    assert not check(ANSWER.replace('07',str(cap)).replace('8 năm',f'{age} năm'),
        QUESTION.replace('8 năm',f'{age} năm'),RULE.replace('07',str(cap)),RULE.replace('07',str(cap))).abstained

@pytest.mark.parametrize('failure',['operand','unit','policy','decision','in_limit','new_number','foreign_policy'])
def test_wrong_operands_units_scope_and_decisions_are_rejected(failure):
    a=ANSWER;q=QUESTION;r=RULE;c=RULE
    if failure=='operand':a=a.replace('8 năm','9 năm')
    if failure=='unit':a=a.replace('8 năm','8 tháng')
    if failure=='policy':a+=' Bắt buộc hoàn thành cách đây 8 năm.'
    if failure=='decision':a=a.replace('không còn trong hạn','vẫn còn trong hạn')
    if failure=='in_limit':q=q.replace('8 năm','6 năm');a=a.replace('8 năm','6 năm')
    if failure=='new_number':a+=' Học phí là 8 đồng.'
    if failure=='foreign_policy':r='Thời gian học tập tối đa là 07 năm.';c=r
    assert check(a,q,r,c).abstained
