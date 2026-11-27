"""One proved counterexample refutes a premise; a comparison still needs both."""
import threading
import pytest
from campusai.rag.service import CampusAIQueryService
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult
A='TRƯỜNG ĐẠI HỌC SUỐI TRONG'
B='TRƯỜNG ĐẠI HỌC RỪNG XANH'
RULE='Kết quả học phần chỉ được xếp loại đạt khi có điểm đánh giá từ 6,7 điểm trở lên.'
QUESTION=f'Môn ở {A} chỉ cần4,0 điểm là được tích lũy như {B}, đúng chứ?'
ANSWER=f'Không đúng. Theo {A}, '+RULE
def run(question=QUESTION,answer=ANSWER,rule=RULE,claim=RULE,quote=RULE):
    rows=[RetrievalResult('a','a',1,rule,'text',1.,'fixture',{'institution':A})]
    grounded=_grounding_finalize(answer,(Citation('a','a',1,quote,page_range=(1,1)),),
        dict(claims=[dict(claim_id='c',text=claim,citation_ids=['a'])]),rows,'vi',question=question)
    docs=[dict(doc_id='a',items=[dict(chunk_id='a',doc_id='a',page=1,content=rule,content_type='text',metadata={'institution':A,'document_type':'regulation'})]),
          dict(doc_id='b',items=[dict(chunk_id='b',doc_id='b',page=1,content='Quy định đánh giá học phần.',content_type='text',metadata={'institution':B,'document_type':'regulation'})])]
    service=object.__new__(CampusAIQueryService);service._request_local=threading.local()
    service._request_local.temporal_documents=docs
    return service._disambiguate_institution_answer(grounded,question,'vi')
def test_verified_primary_counterexample_is_enough_to_refute_the_specific_premise():
    result=run()
    assert not result.abstained
    assert result.answer==ANSWER
@pytest.mark.parametrize('failure',['compare','each','not_refuted','above_limit','unproved_quote','wrong_policy','wrong_owner','extra_source_claim','assertion_without_question'])
def test_missing_second_source_still_blocks_without_a_proved_refutation(failure):
    q=QUESTION;a=ANSWER;r=RULE;c=RULE;quote=RULE
    if failure=='compare':q='So sánh hai trường: '+q
    if failure=='each':q+=' Mỗi trường giới hạn bao nhiêu?'
    if failure=='not_refuted':a=a.replace('Không đúng.','Đúng.')
    if failure=='above_limit':q=q.replace('4,0','7,0')
    if failure=='unproved_quote':quote=RULE.replace('6,7','5,7')
    if failure=='wrong_policy':r='Học phí chỉ từ 6,7 điểm trở lên.';c=r;quote=r;a=f'Không đúng. Theo {A}, '+r
    if failure=='wrong_owner':q=q.replace(A,'REPLACEMENT').replace(B,A).replace('REPLACEMENT',B)
    if failure=='extra_source_claim':a+=f' Quy định này áp dụng cho {B}.'
    if failure=='assertion_without_question':q=q.replace(', đúng chứ?','.')
    assert run(q,a,r,c,quote).abstained
