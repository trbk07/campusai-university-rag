"""A prose header is a source span, not an excuse to invent table values."""
import json
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

HEADER='3. Điểm báo cáo là trung bình cộng điểm chấm của các thành viên hội đồng có'
ROWS=[['mặt trong buổi đánh giá báo cáo theo thang điểm 12; được xếp loại đạt khi lớn hơn'],
      ['hoặc bằng 6,7 điểm.'],['4. Hồ sơ sau buổi đánh giá phải được lưu tại thư viện.']]
CLAIM='Điểm báo cáo là trung bình cộng điểm chấm của các thành viên hội đồng có mặt trong buổi đánh giá báo cáo theo thang điểm 12; được xếp loại đạt khi lớn hơn hoặc bằng 6,7 điểm.'
ANSWER='Chỉ xét tiêu chí điểm báo cáo, đúng 6,7 điểm được xếp đạt vì ngưỡng là lớn hơn hoặc bằng 6,7.'

def answer(claim=CLAIM,visible=ANSWER,headers=None,rows=None):
    grid=dict(headers=[HEADER] if headers is None else headers,rows=ROWS if rows is None else rows)
    result=RetrievalResult('source','owner',7,json.dumps(grid,ensure_ascii=False),'table',1.,'fixture',{})
    class Saved:
        def generate_json(self,*args,**kwargs):return dict(answer=visible,confidence='high',abstained=False,
            citations=[dict(chunk_id='source')],claims=[dict(claim_id='c',text=claim,citation_ids=['source'])])
    return GroundedAnswerGenerator(Saved(),source_citations=True).answer(
        'Chỉ xét tiêu chí điểm báo cáo, đúng6,7 được xếp đạt không?',[result],'vi')

def test_whole_literal_header_and_wrapped_rows_are_preserved_as_evidence():
    result=answer();assert not result.abstained
    quote=json.loads(result.citations[0].quote)
    assert quote==dict(headers=[HEADER],rows=ROWS[:2])

@pytest.mark.parametrize('failure',['number','unit','operator','negation','cross_sentence','duplicate','wrong_header','populated_neighbor'])
def test_header_preservation_does_not_license_changes_or_ambiguous_source(failure):
    claim=CLAIM;visible=ANSWER;rows=[r[:] for r in ROWS];headers=[HEADER]
    if failure=='number':claim=claim.replace('6,7','6,8');visible=visible.replace('6,7','6,8')
    if failure=='unit':claim=claim.replace('6,7 điểm','6,7 tín chỉ');visible=visible.replace('6,7 điểm','6,7 tín chỉ')
    if failure=='operator':claim=claim.replace('lớn hơn hoặc bằng','nhỏ hơn');visible=visible.replace('lớn hơn hoặc bằng','nhỏ hơn')
    if failure=='negation':rows[0][0]=rows[0][0].replace('được xếp loại đạt','không được xếp loại đạt')
    if failure=='cross_sentence':rows.insert(1,['Không được áp dụng quy định trên cho báo cáo này.'])
    if failure=='duplicate':rows=rows[:2]+[[HEADER]]+rows[:2]
    if failure=='wrong_header':headers=['Tên trường dữ liệu'];rows=ROWS[:]
    if failure=='populated_neighbor':headers=[HEADER,'Ghi chú'];rows=[[r[0],'nội dung khác'] for r in ROWS]
    assert answer(claim,visible,headers,rows).abstained
