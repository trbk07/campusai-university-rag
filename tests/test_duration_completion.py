import pytest
from test_source_duration_arithmetic import BASE, RULE, generate


QUESTION = 'Tính mốc thấp nhất của hình thức vừa làm vừa học cho ngành kỹ sư và ngành cử nhân kỹ thuật; nêu hai phép nhân riêng.'
ANSWER = (BASE + ' Hình thức vừa làm vừa học dài hơn tối thiểu 30%. '
          'Mốc thấp nhất cho ngành kỹ sư là 5 năm nhân với 1,3 và cho ngành cử nhân kỹ thuật là 3 năm nhân với 1,3.')


def test_source_proved_two_category_products_are_completed_independently():
    result = generate(answer=ANSWER, question=QUESTION)
    assert not result.abstained
    assert '6,5 năm' in result.answer and '3,9 năm' in result.answer
    assert 'tối thiểu' in result.answer and result.citations


@pytest.mark.parametrize('operator',['nhân với','×','*'])
def test_each_requested_category_keeps_its_own_duration_and_exact_decimal_product(operator):
    result=generate(answer=ANSWER.replace('nhân với',operator),question=QUESTION)
    assert not result.abstained
    assert '6,5 năm' in result.answer and '3,9 năm' in result.answer


def test_source_values_and_percent_are_not_fixed_to_a_fixture():
    base=BASE.replace(': 5 năm',': 6,25 năm').replace('; 3 năm','; 2,5 năm')
    rule=RULE.replace('30%','12%')
    answer=ANSWER.replace(BASE,base).replace('30%','12%').replace('5 năm nhân','6,25 năm nhân').replace('3 năm nhân','2,5 năm nhân').replace('1,3','1,12')
    result=generate(answer=answer,base=base,rule=rule,question=QUESTION)
    assert not result.abstained
    assert '7 năm' in result.answer and '2,8 năm' in result.answer


def test_comparison_reference_to_base_mode_does_not_change_the_target_mode():
    answer=ANSWER.replace('Hình thức vừa làm vừa học dài hơn tối thiểu 30%.',RULE)
    result=generate(answer=answer,question=QUESTION)
    assert not result.abstained
    assert '6,5 năm' in result.answer and '3,9 năm' in result.answer


def test_existing_source_bound_expression_without_repeating_category_in_followup_stays_supported():
    from test_source_duration_arithmetic import ANSWER as computed
    result=generate(answer=computed,question='Tính mốc thấp nhất theo năm cho hình thức vừa làm vừa học; nêu cả phép nhân.')
    assert not result.abstained and result.answer==computed


def test_unrequested_source_rows_do_not_invalidate_two_explicitly_claimed_source_categories():
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.retrieval.hybrid import RetrievalResult
    results=[RetrievalResult('base','manual',7,BASE,'text',1.,'fixture',{}),
        RetrievalResult('rate','manual',8,RULE,'text',1.,'fixture',{})]
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer=ANSWER.replace(BASE,BASE.rsplit(' và ',1)[0]+'.'),confidence='high',abstained=False,
                citations=[dict(chunk_id='base'),dict(chunk_id='rate')],
                claims=[dict(claim_id='b',text=BASE.rsplit(' và ',1)[0],citation_ids=['base']),
                    dict(claim_id='r',text=RULE,citation_ids=['rate'])])
    result=GroundedAnswerGenerator(Draft(),source_citations=True,repair_invalid_answers=False).answer(QUESTION,results,'vi')
    assert not result.abstained
    assert '6,5 năm' in result.answer and '3,9 năm' in result.answer


@pytest.mark.parametrize('failure',[None,'wrong_fragment_value','changed_mode','ambiguous_mode'])
@pytest.mark.parametrize('joined',[False,True])
def test_fragment_claims_bind_to_the_unique_printed_source_mode_for_ascii_products(failure,joined):
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.retrieval.hybrid import RetrievalResult
    base=BASE
    if failure=='ambiguous_mode':base+=' '+BASE.replace('chính quy','vừa làm vừa học')
    fragments=['5 năm đối với các ngành đào tạo kỹ sư','3 năm đối với ngành đào tạo cử nhân kỹ thuật']
    if failure=='wrong_fragment_value':fragments[0]=fragments[0].replace('5','7')
    if failure=='changed_mode':fragments[0]='Hình thức vừa làm vừa học: '+fragments[0]
    if joined:fragments=['\u037e '.join(fragments)+'.']
    answer=('Thời gian chuẩn thấp nhất của hình thức vừa làm vừa học cho ngành kỹ sư là '
        '5 x 1,3 = 6,5 năm và ngành cử nhân kỹ thuật là 3 x 1,3 = 3,9 năm.')
    results=[RetrievalResult('base','manual',7,base,'text',1.,'fixture',{}),
        RetrievalResult('rate','manual',8,RULE,'text',1.,'fixture',{})]
    class Draft:
        def generate_json(self,*args,**kwargs):
            return dict(answer=answer,confidence='high',abstained=False,
                citations=[dict(chunk_id='base'),dict(chunk_id='rate')],
                claims=[dict(claim_id=str(i),text=value,citation_ids=['base']) for i,value in enumerate(fragments)]+
                    [dict(claim_id='r',text=RULE,citation_ids=['rate'])])
    result=GroundedAnswerGenerator(Draft(),source_citations=True,repair_invalid_answers=False).answer(QUESTION,results,'vi')
    assert result.abstained==(failure is not None)


@pytest.mark.parametrize('failure',['swapped_categories','wrong_unit','already_wrong_result','conditional_rule','query_extra_category'])
def test_completion_preserves_role_units_existing_results_and_all_requested_categories(failure):
    answer=ANSWER;question=QUESTION;rule=RULE
    if failure=='swapped_categories':answer=answer.replace('kỹ sư là 5','kỹ sư là 3').replace('kỹ thuật là 3','kỹ thuật là 5')
    if failure=='wrong_unit':answer=answer.replace('5 năm nhân','5 tháng nhân')
    if failure=='already_wrong_result':answer=answer.replace('5 năm nhân với 1,3','5 năm nhân với 1,3 bằng 7 năm')
    if failure=='conditional_rule':rule='Nếu có phê duyệt đặc biệt, '+rule
    if failure=='query_extra_category':question=question.replace('nêu hai phép nhân riêng','và các ngành còn lại; nêu các phép nhân riêng')
    assert generate(answer=answer,question=question,rule=rule).abstained


@pytest.mark.parametrize('failure', ['wrong_factor','wrong_role','conflicting_source','other_owner','no_calculation_request','different_target','unknown_role','missing_category'])
def test_completion_never_invents_missing_premises_or_borrows_other_categories(failure):
    answer = ANSWER
    question = QUESTION
    base = BASE
    if failure == 'wrong_factor': answer = answer.replace('1,3', '1,4')
    if failure == 'wrong_role': answer = answer.replace('kỹ sư là 5 năm', 'kỹ sư là 3 năm')
    if failure == 'conflicting_source': base += ' '+BASE.replace('5 năm','6 năm')
    if failure == 'no_calculation_request': question = 'Tài liệu nói gì về hai hình thức đào tạo?'
    if failure == 'different_target': question = QUESTION.replace('vừa làm vừa học','trực tuyến')
    if failure == 'unknown_role': answer = answer.replace('cho ngành kỹ sư là 5','cho ngành kiến trúc là 5')
    if failure == 'missing_category': answer = answer.partition(' và cho ngành cử nhân')[0]+'.'
    result = generate(answer=answer, base=base, question=question, other_owner=failure=='other_owner')
    assert result.abstained
