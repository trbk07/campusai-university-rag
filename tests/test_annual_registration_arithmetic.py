"""A hypothetical registration total is distinct from a printed policy limit."""
import pytest
from campusai.rag.grounding import Citation, _grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult

RULE = 'Học viên chính quy được đăng ký tối đa 27 TC trong một học kỳ nhưng không vượt quá 49 TC trong một năm học.'
QUESTION = 'Học viên chính quy đã đăng ký 26 tín kỳ đầu. Kỳ sau muốn thêm 25 tín nữa trong cùng năm học thì có hợp giới hạn không?'
CALC = 'Đăng ký 26 TC ở kỳ đầu và 25 TC ở kỳ sau trong cùng năm học tạo thành tổng số 51 TC, vượt quá mức tối đa 49 TC trong một năm học.'


def finalize(question=QUESTION, rule=RULE, calculation=CALC, extra=''):
    row=RetrievalResult('rule','manual',8,rule,'text',1.,'test',{})
    return _grounding_finalize(rule+' '+calculation+extra,(Citation('rule','manual',8,rule),),
        {'claims':[{'claim_id':'policy','text':rule,'citation_ids':['rule']},
                   {'claim_id':'total','text':calculation,'citation_ids':['rule']}]},
        [row],'vi',question=question)


def test_sum_of_user_operands_is_checked_against_cited_annual_cap():
    answer=finalize()
    assert not answer.abstained and answer.claims[1].status=='supported'


@pytest.mark.parametrize('variant', ['sum','operand','cap','year','mode','missing_scope','extra_fee','extra_policy','conflict','conditional','invented_cap'])
def test_unproved_or_wrong_application_still_fails(variant):
    q=QUESTION;rule=RULE;calc=CALC;extra=''
    if variant=='sum':calc=calc.replace('51 TC','52 TC')
    if variant=='operand':q=q.replace('25 tín','24 tín')
    if variant=='cap':calc=calc.replace('49 TC','48 TC')
    if variant=='year':q=q.replace('cùng năm học','hai năm học khác nhau')
    if variant=='mode':q=q.replace('chính quy','vừa làm vừa học')
    if variant=='missing_scope':q=q.replace('chính quy','')
    if variant=='extra_fee':extra=' Học phí là 51 đồng.'
    if variant=='extra_policy':calc+=' Mọi sinh viên được miễn học phí.'
    if variant=='conflict':rule+=' Học viên chính quy không vượt quá 55 TC trong một năm học.'
    if variant=='conditional':rule='Nếu được xét diện đặc biệt, '+rule
    if variant=='invented_cap':extra=' Theo quy định, tối đa 51 TC trong một năm học.'
    assert finalize(q,rule,calc,extra).abstained


def test_part_time_mode_and_distinct_numbers_use_their_own_bound():
    rule=RULE.replace('chính quy','vừa làm vừa học').replace('49 TC','47 TC')
    q=QUESTION.replace('chính quy','vừa làm vừa học')
    calc=CALC.replace('49 TC','47 TC')
    assert not finalize(q,rule,calc).abstained


def test_below_or_equal_annual_cap_does_not_prove_overall_eligibility():
    assert finalize(rule=RULE.replace('49 TC','51 TC'),calculation=CALC.replace('49 TC','51 TC')).abstained
