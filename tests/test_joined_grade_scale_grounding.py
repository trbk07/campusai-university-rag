"""Grade scale names keep their source headers; the same digits are not new facts."""
import json
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

def fixture(scale='12',letter_header='Thang điểm chữ tương ứng',scale_header=None):
    table={'headers':['Xếp loại',scale_header or 'Thang điểm '+scale,letter_header],
        'rows':[['Đạt','8,1 → 9,2','A'],['','6,4 → 7,3','B+']]}
    return RetrievalResult('row','owner',3,json.dumps(table,ensure_ascii=False),'table',1.,'fixture',
        {'source_name':'rules.pdf','table_id':'actual-table','page_range':[3,3]})

def generate(question='Điểm chữ B+ có khoảng nào ở thang12?',answer='B+ tương ứng từ 6,4 đến 7,3 trên thang điểm 12.',
             result=None):
    class Saved:
        calls=0
        def generate_json(self,*args,**kwargs):
            self.calls+=1
            return dict(answer=answer,confidence='high',abstained=False,citations=[dict(chunk_id='row')],
                claims=[dict(claim_id='range',text='6,4 → 7,3 | B+',citation_ids=['row'])])
    model=Saved();row=result or fixture()
    result=GroundedAnswerGenerator(model,source_citations=True).answer(question,[row],'vi')
    assert model.calls==1
    return result


@pytest.mark.parametrize('label',['thang12','thang điểm12','thang diem12','hệ12','he12','scale12','thang 12'])
def test_joined_requested_scale_survives_with_exact_source_and_row(label):
    answer=generate('Điểm chữ B+ có khoảng nào ở '+label+'?')
    assert not answer.abstained
    quote=json.loads(answer.citations[0].quote)
    assert quote['headers']==json.loads(fixture().content)['headers']
    assert quote['rows']==[['','6,4 → 7,3','B+']]


@pytest.mark.parametrize('header',['Điểm chữ','Điểm chữ tương ứng','Thang điểm chữ tương ứng',
    'Equivalent letter grade','Letter grade equivalent'])
def test_literal_grade_header_variants_keep_their_original_column_proof(header):
    assert not generate(result=fixture(letter_header=header)).abstained


@pytest.mark.parametrize('scale',['20','75','100'])
def test_source_declares_scale_without_a_fixed_scale_catalog(scale):
    assert not generate(question='Điểm chữ B+ ở thang'+scale+' có khoảng nào?',
        answer='B+ có khoảng 6,4 đến 7,3 trên thang điểm '+scale+'.',result=fixture(scale)).abstained


@pytest.mark.parametrize('failure',[
    'unprinted_scale','unrequested_scale','same_digit_fee','same_digit_mark','wrong_row_value',
    'month_is_not_scale','explicit_course_code','uppercase_identifier','no_letter_header','unrelated_header',
])
def test_scale_labels_cannot_whitelist_other_numbers_or_identifiers(failure):
    q='Điểm chữ B+ có khoảng nào ở thang12?';a='B+ tương ứng từ 6,4 đến 7,3 trên thang điểm 12.';row=fixture()
    if failure=='unprinted_scale':q=q.replace('12','15');a=a.replace('12','15')
    if failure=='unrequested_scale':a=a.replace('12','15')
    if failure=='same_digit_fee':a+=' Lệ phí là 12 đồng.'
    if failure=='same_digit_mark':a+=' Điểm người học là 12.'
    if failure=='wrong_row_value':a=a.replace('7,3','7,4')
    if failure=='month_is_not_scale':q='Tháng12 có sự kiện gì?'
    if failure=='explicit_course_code':q='Mã học phần thang12 có B+ tương ứng thế nào?'
    if failure=='uppercase_identifier':q='Mã THANG12 có B+ tương ứng thế nào?'
    if failure=='no_letter_header':row=fixture(letter_header='Ghi chú')
    if failure=='unrelated_header':row=fixture(letter_header='Điểm chữ không dùng cho quy đổi')
    assert generate(q,a,row).abstained


@pytest.mark.parametrize('header',['Thang điểm12','THANG ĐIỂM12','Thang điểm\n12'])
def test_literal_source_headers_preserve_case_spacing_and_wrapping(header):
    answer=generate(result=fixture(scale_header=header))
    assert not answer.abstained
    assert json.loads(answer.citations[0].quote)['headers'][1]==header


def test_retaining_headers_cannot_license_a_range_from_the_other_scale_column():
    table={'headers':['Thang điểm 12','Thang điểm 20','Thang điểm chữ tương ứng'],
        'rows':[['6,4 → 7,3','13 → 15','B+']]}
    row=RetrievalResult('row','owner',3,json.dumps(table,ensure_ascii=False),'table',1.,'fixture',{})
    class Saved:
        def generate_json(self,*args,**kwargs):
            return dict(answer='B+ tương ứng từ 13 đến 15 trên thang điểm 12.',confidence='high',abstained=False,
                citations=[dict(chunk_id='row')],claims=[dict(claim_id='c',text='13 → 15 | B+',citation_ids=['row'])])
    assert GroundedAnswerGenerator(Saved(),source_citations=True).answer('B+ ở thang12 có khoảng nào?',[row],'vi').abstained


@pytest.mark.parametrize('failure',['wrong_visible_column','wrong_visible_grade','open_upper_bound','duplicate_scale_column'])
def test_correct_hidden_claim_does_not_license_a_wrong_visible_grade_or_column(failure):
    table={'headers':['Thang điểm 12','Thang điểm 20','Thang điểm chữ tương ứng'],
        'rows':[['6,4 → 7,3','13 → 15','B+']]}
    answer='B+ tương ứng từ 6,4 đến 7,3 trên thang điểm 12.'
    if failure=='wrong_visible_column':answer=answer.replace('6,4 đến 7,3','13 đến 15')
    if failure=='wrong_visible_grade':answer=answer.replace('B+','A')
    if failure=='open_upper_bound':answer=answer.replace('đến 7,3','đến cận 7,3')
    if failure=='duplicate_scale_column':table['headers'][1]='Thang điểm 12'
    row=RetrievalResult('row','owner',3,json.dumps(table,ensure_ascii=False),'table',1.,'fixture',{})
    assert generate(answer=answer,result=row).abstained


def test_oversized_original_headers_cannot_be_silently_dropped_to_fit_quote():
    assert generate(result=fixture(letter_header='Thang điểm chữ tương ứng',scale_header='Thang điểm 12'+' '*1300)).abstained
