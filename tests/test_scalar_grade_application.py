import json

import pytest

from campusai.rag.grade_ranges import score_input
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.source_citations import source_quote
from campusai.retrieval.hybrid import RetrievalResult


def table_result(rows=None,headers=None):
    table={'headers':headers or ['Thang điểm 12','Thang điểm chữ','Thang điểm 5'],
           'rows':rows or [['6,4 - 7,3','B+','2,7'],['7,4 - 8,6','A','3,8']]}
    return RetrievalResult('grade-row','owner',2,json.dumps(table,ensure_ascii=False),'table',1.,'fixture',
        {'source_name':'policy.pdf','table_id':'printed-grid','page_range':[2,2],'document_type':'regulation'})


def generate(question,answer,claim='6,4 - 7,3 | B+ | 2,7',result=None):
    class Saved:
        def generate_json(self,*args,**kwargs):
            return dict(answer=answer,confidence='high',abstained=False,
                        citations=[dict(chunk_id='grade-row')],
                        claims=[dict(claim_id='c',text=claim,citation_ids=['grade-row'])])
    return GroundedAnswerGenerator(Saved(),source_citations=True).answer(question,[result or table_result()],'vi')


@pytest.mark.parametrize('question',[
    'Điểm học phần 6,9 là B+ và tương ứng 4,6 điểm trên thang 5, đúng không?',
    'Điểm học phần 6,9 quy đổi thành 4,6 điểm trên thang 5 và B+, đúng không?',
    'Tôi đổi điểm học phần 6,9 thành B+ và 4,6 điểm trên thang 5, đúng không?',
])
def test_converted_guess_does_not_become_second_input_score(question):
    from decimal import Decimal
    assert score_input(question)==Decimal('6.9')


def test_literal_full_row_keeps_scalar_target_column_and_input_range():
    claim=[dict(text='6,4 - 7,3 | B+ | 2,7',citation_ids=['grade-row'])]
    quote=source_quote(table_result(),claim,'Điểm học phần 6,9 là B+ trên thang 5, đúng không?')
    assert quote
    parsed=json.loads(quote)
    assert parsed['headers']==['Thang điểm 12','Thang điểm chữ','Thang điểm 5']
    assert parsed['rows']==[['6,4 - 7,3','B+','2,7']]


@pytest.mark.parametrize('question',[
    'Điểm học phần 6,9 là B+ và tương ứng 4,6 điểm trên thang 5, đúng không?',
    'Điểm học phần 6,9 là B+ trên thang 5, đúng không?',
    'Theo bảng quy đổi, tôi đổi điểm học phần 6,9 thành B+ và 4,6 điểm trên thang 5. Xác nhận cách tính của tôi?',
])
def test_source_proved_scalar_correction_reaches_public_answer(question):
    answer='Điểm học phần 6,9 là B+ và tương ứng 2,7 điểm trên thang 5.'
    checked=generate(question,answer)
    assert not checked.abstained
    assert checked.answer==answer
    assert json.loads(checked.citations[0].quote)['rows'][0][2]=='2,7'


def test_confirming_personal_calculation_is_not_confirming_a_realized_record():
    question='Theo bảng quy đổi, tôi tính điểm học phần 6,9 là B+ và tương ứng 4,6 điểm trên thang 5. Bạn xác nhận cách tính của tôi đúng không?'
    answer='Điểm học phần 6,9 là B+ và tương ứng 2,7 điểm trên thang 5.'
    assert not generate(question,answer).abstained


@pytest.mark.parametrize('answer',[
    'Điểm học phần 6,9 là B+. Điểm quy đổi là 2,7.',
    'Điểm học phần 6,9 là B+, tương ứng 2,7 điểm.',
])
def test_short_output_still_requires_exact_printed_target_scalar(answer):
    assert not generate('Điểm học phần 6,9 là B+ trên thang 5, đúng không?',answer).abstained


@pytest.mark.parametrize('answer',[
    'Điểm học phần 6,9 (thang điểm 12) là B+ và tương ứng 2,7 điểm trên thang 5.',
    'Điểm học phần 6,9 trên thang 12 là B+ và tương ứng 2,7 điểm trên thang 5.',
    'Điểm học phần từ 6,4 đến 7,3 tương ứng B+ và điểm số 2,7 trên thang 5. Điểm 6,9 trên thang 12 tương ứng B+ và 2,7 điểm trên thang 5.',
])
def test_original_header_proves_input_scale_only_beside_proved_input(answer):
    assert not generate('Điểm học phần 6,9 là B+ trên thang 5, đúng không?',answer).abstained


@pytest.mark.parametrize('question',[
    'Tôi đã nhận kết quả điểm học phần 6,9. Xác nhận cách tính của tôi quy đổi B+ trên thang 5?',
    'Xác nhận bảng điểm của tôi đã ghi điểm học phần 6,9 và quy đổi B+ trên thang 5?',
    'Xác nhận giảng viên đã duyệt điểm học phần 6,9 của tôi quy đổi B+ trên thang 5?',
])
def test_regulation_cannot_confirm_personal_records_even_with_a_conversion(question):
    from campusai.rag.request_completeness import personal_event_requires_record
    assert personal_event_requires_record(question,[table_result()])


def test_conversion_cannot_bypass_a_separate_personal_assignment_request():
    from campusai.rag.request_completeness import personal_event_requires_record
    question='Xác nhận giảng viên hướng dẫn của tôi là ai và quy đổi điểm học phần 6,9 sang B+ trên thang 5?'
    assert personal_event_requires_record(question,[table_result()])


@pytest.mark.parametrize('failure',[
    'wrong_output','range_endpoint_as_output','wrong_input_grade','outside_interval',
    'wrong_scale','scalar_as_range','other_scale_range','wrong_claim',
    'duplicate_scale','duplicate_letter','competing_input','mixed_fee',
    'unlabelled_scale_wrong_output','short_output_wrong','false_input_scale','input_scale_as_output',
    'false_range_scale_suffix','false_range_scale_prefix',
])
def test_scalar_application_does_not_license_unproved_fields(failure):
    question='Điểm học phần 6,9 là B+ trên thang 5, đúng không?'
    answer='Điểm học phần 6,9 là B+ và tương ứng 2,7 điểm trên thang 5.'
    claim='6,4 - 7,3 | B+ | 2,7';row=table_result()
    if failure=='wrong_output':answer=answer.replace('2,7','4,6')
    if failure=='range_endpoint_as_output':answer=answer.replace('2,7','6,4')
    if failure=='wrong_input_grade':answer=answer.replace('B+','A')
    if failure=='outside_interval':question=question.replace('6,9','9,1');answer=answer.replace('6,9','9,1')
    if failure=='wrong_scale':answer=answer.replace('thang 5','thang 12')
    if failure=='scalar_as_range':
        question='B+ có khoảng nào trên thang 5?'
        answer='B+ có khoảng 6,4 đến 7,3 trên thang 5.'
    if failure=='other_scale_range':
        question='B+ có khoảng nào trên thang 5?'
        answer='B+ có khoảng 6,4 đến 7,3 trên thang 5.'
        row=table_result(headers=['Thang điểm 12','Thang điểm chữ','Thang điểm 5'],rows=[['6,4 - 7,3','B+','1,2 - 2,7']])
        claim='6,4 - 7,3 | B+'
    if failure=='wrong_claim':claim=claim.replace('2,7','4,6')
    if failure=='duplicate_scale':row=table_result(headers=['Thang điểm 5','Thang điểm chữ','Thang điểm 5'])
    if failure=='duplicate_letter':row=table_result(headers=['Thang điểm 12','Thang điểm chữ','Letter grade'])
    if failure=='competing_input':question='Điểm học phần 6,9 và điểm môn 7,9 quy đổi B+ trên thang 5?'
    if failure=='mixed_fee':answer+=' Lệ phí là 5 đồng.'
    if failure=='unlabelled_scale_wrong_output':answer='Điểm học phần 6,9 là B+. Điểm quy đổi là 6,4.'
    if failure=='short_output_wrong':answer='Điểm học phần 6,9 là B+, tương ứng 6,4 điểm.'
    if failure=='false_input_scale':answer='Điểm học phần 6,9 trên thang 13 là B+ và tương ứng 2,7 điểm trên thang 5.'
    if failure=='input_scale_as_output':answer='Điểm học phần 6,9 là B+ và tương ứng 2,7 điểm trên thang 12.'
    if failure=='false_range_scale_suffix':answer='Điểm học phần từ 6,4 đến 7,3 trên thang 5 tương ứng B+ và 2,7 điểm.'
    if failure=='false_range_scale_prefix':answer='Trên thang 5, điểm học phần từ 6,4 đến 7,3 tương ứng B+ và 2,7 điểm.'
    assert generate(question,answer,claim,row).abstained
