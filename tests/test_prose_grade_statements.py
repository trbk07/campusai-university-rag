import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


SOURCE='Thang điểm chữ:\nB (7,3 – 8,6): Khá\nC (5,2 – 6,8): Trung bình\nD (từ 3,1 đến cận 5,2): Đạt\nF (dưới 3,1): Không đạt'
QUESTION='Mức điểm chữ B và C có khoảng nào? Điểm 6,8 thuộc mức nào trong hai mức đó?'
CLAIMS=['B (7,3 – 8,6): Khá','C (5,2 – 6,8): Trung bình']
ANSWER='Mức điểm chữ B tương ứng với khoảng điểm từ 7,3 đến 8,6 (Khá) và mức điểm chữ C tương ứng với khoảng điểm từ 5,2 đến 6,8 (Trung bình). Điểm 6,8 thuộc mức điểm C.'


def generate(answer=ANSWER,source=SOURCE,question=QUESTION,claims=CLAIMS):
    result=RetrievalResult('source','manual',2,source,'text',1.,'fixture',{})
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer=answer,confidence='high',abstained=False,citations=[dict(chunk_id='source')],
                claims=[dict(claim_id=str(i),text=text,citation_ids=['source']) for i,text in enumerate(claims)])
    return GroundedAnswerGenerator(Draft(),source_citations=True,repair_invalid_answers=False).answer(question,[result],'vi')


@pytest.mark.parametrize('answer',[ANSWER,ANSWER.replace(' và mức điểm chữ C','; mức điểm chữ C'),ANSWER.replace(' và mức điểm chữ C','. Mức điểm chữ C')])
def test_literal_prose_ranges_and_inclusive_endpoint_keep_the_correct_answer(answer):
    result=generate(answer)
    assert not result.abstained and result.answer==answer and result.citations


@pytest.mark.parametrize('failure',[
    'swapped_ranges','wrong_endpoint_grade','different_input','changed_bound','wrong_category',
    'negated_application','unrelated_number','invented_scale','contradictory_source','missing_source_range',
])
def test_literal_correct_hidden_claims_cannot_license_a_wrong_visible_application(failure):
    answer=ANSWER;source=SOURCE
    if failure=='swapped_ranges':answer=answer.replace('7,3 đến 8,6','5,2 đến 6,8')
    if failure=='wrong_endpoint_grade':answer=answer.replace('thuộc mức điểm C','thuộc mức điểm B')
    if failure=='different_input':answer=answer.replace('Điểm 6,8','Điểm 6,7')
    if failure=='changed_bound':answer=answer.replace('5,2 đến 6,8','5,2 đến 6,9')
    if failure=='wrong_category':answer=answer.replace('(Trung bình)','(Giỏi)')
    if failure=='negated_application':answer=answer.replace('thuộc mức điểm C','không thuộc mức điểm C')
    if failure=='unrelated_number':answer+=' Học phí là 123 triệu.'
    if failure=='invented_scale':answer=answer.replace('6,8 (Trung bình)','6,8 trên thang điểm 4 (Trung bình)')
    if failure=='contradictory_source':source+='\nC (5,3 – 6,8): Trung bình'
    if failure=='missing_source_range':source=source.replace('C (5,2 – 6,8): Trung bình','')
    assert generate(answer,source).abstained


@pytest.mark.parametrize('value,grade,correct',[('5,2','C',True),('5,2','D',False),('3,0','F',True),('3,1','F',False)])
def test_open_bound_and_strict_below_are_source_owned(value,grade,correct):
    question=f'Điểm {value} thuộc mức nào khi so C, D và F? Đổi thành điểm chữ giúp tôi.'
    answer=f'C có khoảng điểm từ 5,2 đến 6,8. D có khoảng điểm từ 3,1 đến cận 5,2. F là dưới 3,1. Điểm {value} thuộc mức điểm {grade}.'
    claims=SOURCE.splitlines()[2:]
    result=generate(answer,question=question,claims=claims)
    assert result.abstained is not correct
