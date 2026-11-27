import json

import pytest

from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.source_citations import source_quote
from campusai.retrieval.hybrid import RetrievalResult


QUESTION='Tôi đổi điểm học phần 2,2 thành F và 2,7 điểm trên thang 5. Xác nhận cách tính của tôi?'
ROWS=[['1 - 2,4','F','0,6','Không đạt'],['6,4 - 7,3','B+','2,7','Đạt']]
HEADERS=['Thang điểm 12','Thang điểm chữ','Thang điểm 5','Kết quả']
CLAIMS=['1 - 2,4 | F | 0,6 | Không đạt','6,4 - 7,3 | B+ | 2,7 | Đạt']
ANSWER=('Điểm học phần 2,2 trên thang điểm 12 tương ứng với mức điểm chữ F và 0,6 điểm trên thang điểm 5 (kết quả không đạt). '
        'Điểm 2,7 trên thang điểm 5 tương ứng với khoảng điểm 6,4 - 7,3 ở thang điểm 12, đạt mức điểm chữ B+.')


def result():
    return RetrievalResult('rows','owner',3,json.dumps(dict(headers=HEADERS,rows=ROWS),ensure_ascii=False),
        'table',1.,'fixture',{'source_name':'rules.pdf','table_id':'original','page_range':[3,3],'document_type':'regulation'})


def generate(answer=ANSWER,claims=CLAIMS,question=QUESTION):
    class Saved:
        def generate_json(self,*args,**kwargs):
            return dict(answer=answer,confidence='high',abstained=False,citations=[dict(chunk_id='rows')],
                claims=[dict(claim_id=str(i),text=text,citation_ids=['rows']) for i,text in enumerate(claims)])
    return GroundedAnswerGenerator(Saved(),source_citations=True).answer(question,[result()],'vi')


def test_literal_quote_retains_two_original_rows_without_reassigning_columns():
    claims=[dict(text=text,citation_ids=['rows']) for text in CLAIMS]
    quote=source_quote(result(),claims,QUESTION)
    assert quote
    assert json.loads(quote)==dict(headers=HEADERS,rows=ROWS)


@pytest.mark.parametrize('answer',[
    ANSWER,
    ANSWER.replace('(kết quả không đạt)','(không đạt)'),
    'Điểm học phần từ 6,4 đến 7,3 tương ứng với điểm chữ B+ và thang điểm 5 là 2,7. Điểm học phần từ 1 đến 2,4 tương ứng với điểm chữ F và thang điểm 5 là 0,6.',
    'Điểm học phần 2,2 trên thang 12 là F, tương ứng 0,6 điểm trên thang 5; B+ có khoảng điểm từ 6,4 đến 7,3 trên thang 12 và tương ứng 2,7 điểm trên thang 5.',
])
def test_each_visible_statement_keeps_its_own_source_row(answer):
    checked=generate(answer)
    assert not checked.abstained
    assert checked.answer==answer
    assert json.loads(checked.citations[0].quote)['rows']==ROWS


@pytest.mark.parametrize('failure',[
    'swapped_scalar','borrowed_range','wrong_scalar_scale','wrong_range_scale','wrong_input',
    'missing_primary','negative_mapping','false_outcome','unrelated_fee','invented_scalar',
    'edited_claim','reversed_claim_columns','negated_numeric_mapping',
])
def test_other_verified_row_cannot_license_a_wrong_statement(failure):
    answer=ANSWER;claims=CLAIMS;question=QUESTION
    if failure=='swapped_scalar':answer=answer.replace('F và 0,6','F và 2,7')
    if failure=='borrowed_range':answer=answer.replace('khoảng điểm 6,4 - 7,3','khoảng điểm 1 - 2,4')
    if failure=='wrong_scalar_scale':answer=answer.replace('0,6 điểm trên thang điểm 5','0,6 điểm trên thang điểm 12')
    if failure=='wrong_range_scale':answer=answer.replace('7,3 ở thang điểm 12','7,3 ở thang điểm 5')
    if failure=='wrong_input':question=question.replace('2,2','5,2');answer=answer.replace('2,2','5,2')
    if failure=='missing_primary':answer=ANSWER.split('. ')[1]
    if failure=='negative_mapping':answer=answer.replace('tương ứng với mức điểm chữ F','không tương ứng với mức điểm chữ F')
    if failure=='negated_numeric_mapping':answer=answer.replace('F và 0,6','F không đạt 0,6')
    if failure=='false_outcome':answer=answer.replace('(kết quả không đạt)','(kết quả đạt)')
    if failure=='unrelated_fee':answer=answer.replace('(kết quả không đạt)','(kết quả không đạt, lệ phí 5 đồng)')
    if failure=='invented_scalar':answer=answer.replace('F và 0,6','F và 3,1')
    if failure=='edited_claim':claims=[CLAIMS[0],CLAIMS[1].replace('2,7','0,6')]
    if failure=='reversed_claim_columns':claims=[CLAIMS[0],'2,7 | B+ | 6,4 - 7,3 | Đạt']
    assert generate(answer,claims,question).abstained
