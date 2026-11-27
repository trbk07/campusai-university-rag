"""The visible conclusion must respect the source's strict/inclusive boundary."""
import pytest
from campusai.rag.grounding import Citation, _grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult


def finalize(bound='quá', *, negative=False, value='37,5', application=None):
    rule=('Sinh viên bị cảnh báo học tập nếu không dự kiểm tra/thi kết thúc môn học '
          +bound+' '+value+'% số môn học đăng ký trong năm học.')
    application=application or ('Do đó, việc không dự thi đúng '+value+
        '% số môn đăng ký trong năm '+('không ' if negative else '')+
        'sẽ khiến sinh viên bị cảnh báo học vụ.')
    row=RetrievalResult('rule','owner',4,rule,'text',1.,'fixture',{})
    feedback=[]
    result=_grounding_finalize(rule+' '+application,(Citation('rule','owner',4,rule),),
        {'claims':[dict(claim_id='rule',text=rule,citation_ids=['rule'])]},[row],'vi',
        question='Giả sử không dự thi đúng '+value+'% số môn đăng ký trong năm, riêng tỷ lệ này có gây cảnh báo không?',
        validation_feedback=feedback)
    return result,feedback


@pytest.mark.parametrize('bound',['quá','vượt quá','trên','dưới','ít hơn'])
def test_equality_cannot_trigger_a_strict_threshold_even_with_correct_hidden_claim(bound):
    result,feedback=finalize(bound)
    assert result.abstained
    assert any(item['code']=='percentage_boundary_contradiction' for item in feedback)


@pytest.mark.parametrize('bound',['ít nhất','tối thiểu','không dưới','không quá','tối đa'])
def test_equality_cannot_be_excluded_from_an_inclusive_threshold(bound):
    result,feedback=finalize(bound,negative=True)
    assert result.abstained
    assert any(item['code']=='percentage_boundary_contradiction' for item in feedback)


def test_correct_literal_policy_is_preserved():
    result,feedback=finalize(application='Quy định này đặt ra một điều kiện về tỷ lệ dự thi.')
    assert not result.abstained,feedback


def check(application, *, operator='quá', value='37,5', quote=None, status='supported'):
    from campusai.rag.claims import Claim
    from campusai.rag.percentage_boundaries import boundary_contradiction
    rule=('Sinh viên bị cảnh báo học tập nếu không dự thi '+operator+' '+value+
          '% số môn học đăng ký trong năm học.')
    claim=Claim('c',rule,citation_ids=('rule',),status=status)
    return boundary_contradiction(application,[claim],[Citation('rule','owner',4,quote or rule)])


@pytest.mark.parametrize('value',['0','1','22.75','82,5','100'])
def test_arbitrary_source_values_are_not_a_fixed_benchmark_threshold(value):
    assert check('Việc không dự thi đúng '+value+
        '% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.',value=value)


@pytest.mark.parametrize('application',[
    'Việc không dự thi đúng 37,5% số môn đăng ký trong năm không sẽ khiến sinh viên bị cảnh báo học vụ.',
    'Việc không dự thi đúng 37,5% số môn đăng ký trong năm chưa khiến sinh viên bị cảnh báo học vụ.',
    'Việc không dự thi đúng 37,5% số môn đăng ký trong học kỳ sẽ khiến sinh viên bị cảnh báo học vụ.',
    'Việc không dự thi đúng 37,5% số môn đăng ký trong năm sẽ khiến sinh viên bị đình chỉ học tập.',
    'Việc không hoàn thành đúng 37,5% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.',
    'Việc dự thi đúng 37,5% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.',
    'Việc không dự thi đúng 38% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.',
    'Việc không dự thi quá 37,5% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.',
    'Việc không dự thi đúng 37,5% số môn đăng ký trong năm vẫn bị cảnh báo do không đóng học phí.',
    'Không dự thi đúng 37,5% số môn đăng ký trong năm có khiến sinh viên bị cảnh báo học vụ không?',
])
def test_other_causes_scopes_and_noncontradictory_statements_are_not_rejected(application):
    assert not check(application)


def test_inclusive_boundary_is_retained_when_conclusion_is_positive():
    assert not check('Việc không dự thi đúng 37,5% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.',operator='ít nhất')


def test_unverified_claim_or_foreign_quote_cannot_supply_a_comparison():
    application='Việc không dự thi đúng 37,5% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.'
    assert not check(application,status='unsupported')
    assert not check(application,quote='Tỷ lệ hoàn thành tối thiểu 37,5% số tín chỉ trong học kỳ.')


def test_a_different_policy_in_another_citation_cannot_supply_the_bound():
    from campusai.rag.claims import Claim
    from campusai.rag.percentage_boundaries import boundary_contradiction
    rule='Sinh viên bị cảnh báo học tập nếu không dự thi quá 37,5% số môn đăng ký trong năm.'
    claim=Claim('c',rule,citation_ids=('own',),status='supported')
    citations=[Citation('own','one',1,'Sinh viên phải đóng học phí.'),Citation('other','two',2,rule)]
    assert not boundary_contradiction('Việc không dự thi đúng 37,5% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.',[claim],citations)


@pytest.mark.parametrize('modifier',['không','chưa','sẽ không','sẽ chưa'])
def test_negative_consequence_with_either_future_word_order(modifier):
    answer='Việc không dự thi đúng 37,5% số môn đăng ký trong năm '+modifier+' khiến sinh viên bị cảnh báo học vụ.'
    assert check(answer,operator='ít nhất')
    assert not check(answer,operator='quá')


def test_repair_receives_source_derived_details_and_can_keep_a_corrected_answer():
    from campusai.rag.grounding import GroundedAnswerGenerator
    rule='Sinh viên bị cảnh báo học tập nếu không dự thi quá 37,5% số môn học đăng ký trong năm học.'
    wrong=rule+' Việc không dự thi đúng 37,5% số môn đăng ký trong năm sẽ khiến sinh viên bị cảnh báo học vụ.'
    correct=wrong.replace('năm sẽ khiến','năm không khiến')
    class Drafts:
        def __init__(self):self.prompts=[]
        def generate_json(self,prompt,**kwargs):
            self.prompts.append(prompt)
            return dict(answer=wrong if len(self.prompts)==1 else correct,confidence='high',abstained=False,
                citations=[dict(chunk_id='rule')],claims=[dict(claim_id='c',text=rule,citation_ids=['rule'])])
    client=Drafts()
    row=RetrievalResult('rule','owner',4,rule,'text',1.,'fixture',{})
    result=GroundedAnswerGenerator(client,source_citations=True,repair_invalid_answers=True).answer(
        'Giả sử không dự thi đúng 37,5% số môn đăng ký trong năm, riêng tỷ lệ này có khiến bị cảnh báo chưa?',[row],'vi')
    assert len(client.prompts)==2
    assert 'percentage_boundary_contradiction' in client.prompts[1]
    assert 'equality_satisfies_condition' in client.prompts[1]
    assert not result.abstained
    assert 'năm không khiến' in result.answer
