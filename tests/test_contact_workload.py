import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


SOURCE=('Một tín chỉ yêu cầu thực hiện tối thiểu 18 giờ giảng hoặc 36 giờ thực hành đối với hoạt động dạy học trên lớp. '
        'Trong đó một giờ trên lớp được tính bằng 48 phút.')
QUESTION='Giả sử một học phần lý thuyết có 4 tín chỉ, số giờ giảng trên lớp tối thiểu và số phút tương ứng là bao nhiêu?'
ANSWER=('Một tín chỉ yêu cầu tối thiểu 18 giờ giảng. Học phần lý thuyết có 4 tín chỉ có tối thiểu 72 giờ giảng trên lớp. '
        'Một giờ trên lớp tính bằng 48 phút, nên số giờ tối thiểu này tương ứng 3.456 phút.')


def generate(answer=ANSWER,source=SOURCE,question=QUESTION):
    result=RetrievalResult('rule','manual',6,source,'text',1.,'fixture',{})
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer=answer,confidence='high',abstained=False,citations=[dict(chunk_id='rule')],
                claims=[dict(claim_id='rate',text=source.split('. ')[0]+'.',citation_ids=['rule']),
                        dict(claim_id='duration',text=source.split('. ')[1],citation_ids=['rule'])])
    return GroundedAnswerGenerator(Draft(),source_citations=True,repair_invalid_answers=False).answer(question,[result],'vi')


@pytest.mark.parametrize('minutes',['3.456','3456'])
def test_source_rate_and_hour_definition_prove_hypothetical_theory_workload(minutes):
    answer=ANSWER.replace('3.456',minutes)
    result=generate(answer)
    assert not result.abstained and result.answer==answer and result.citations


@pytest.mark.parametrize('failure',[
    'wrong_hours','wrong_minutes','wrong_input','practical_rate','clock_hour','other_fee','missing_minimum',
    'maximum','conditional_source','conflicting_rate','changed_scope','unsupported_personal_record',
])
def test_exact_source_roles_units_scope_and_minimum_are_required(failure):
    answer=ANSWER;source=SOURCE;question=QUESTION
    if failure=='wrong_hours':answer=answer.replace('72 giờ','73 giờ')
    if failure=='wrong_minutes':answer=answer.replace('3.456','3.457')
    if failure=='wrong_input':answer=answer.replace('4 tín chỉ','5 tín chỉ')
    if failure=='practical_rate':answer=answer.replace('72 giờ','144 giờ').replace('3.456','6.912')
    if failure=='clock_hour':answer=answer.replace('3.456','4.320')
    if failure=='other_fee':answer+=' Học phí là 3456 đồng.'
    if failure=='missing_minimum':answer=answer.replace('tối thiểu','chính xác')
    if failure=='maximum':answer=answer.replace('tối thiểu','tối đa')
    if failure=='conditional_source':source='Nếu chương trình đặc biệt được phê duyệt, '+source
    if failure=='conflicting_rate':source+=' Một tín chỉ yêu cầu thực hiện tối thiểu 19 giờ giảng.'
    if failure=='changed_scope':question=question.replace('lý thuyết','thực hành')
    if failure=='unsupported_personal_record':question=question.replace('Giả sử','Kiểm tra hồ sơ thật:')
    assert generate(answer,source,question).abstained
