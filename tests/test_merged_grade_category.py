import copy,json
import pytest
from campusai.table_cells import from_rectangles
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult
GRID=dict(headers=['Xếp loại','Thang điểm 10','Điểm chữ'],rows=[
    ['Vững (Được tích lũy)','7,4 → 10','A'],['','6,2 → 7,3','B+'],
    ['Không đạt (Không tích lũy)','0 → 6,1','F']])
def proof():
    boxes=[[(c*100,r*10,(c+1)*100,(r+2)*10 if c==0 and r==1 else (r+1)*10)
            if not(c==0 and r==2) else None for c in range(3)] for r in range(4)]
    return from_rectangles([GRID['headers'],*GRID['rows']],boxes)
def run(geometry=None,data=None):
    data=copy.deepcopy(data or GRID)
    row=RetrievalResult('grid','owner',2,json.dumps(data,ensure_ascii=False),'table',1.,'fixture',
        {'table_cell_lineage':proof() if geometry is None else geometry})
    class Saved:
        def generate_json(self,*a,**kw):
            return dict(answer='Điểm chữ B+ tương ứng thang 10 là 6,2 → 7,3.',
                confidence='high',abstained=False,citations=[dict(chunk_id='grid')],
                claims=[dict(claim_id='grade',text='6,2 → 7,3 | B+',citation_ids=['grid'])])
    return GroundedAnswerGenerator(Saved(),source_citations=True,repair_invalid_answers=False).answer(
        'Điểm chữ B+ tương ứng khoảng điểm thang 10 nào?',[row],'vi')

def test_grade_answer_keeps_the_physically_merged_category_without_filling_blanks():
    result=run()
    assert not result.abstained
    assert GRID['rows'][0][0] in result.answer
    quoted=json.loads(result.citations[0].quote)
    assert quoted==dict(headers=GRID['headers'],rows=GRID['rows'][:2])
    assert quoted['rows'][1][0]==''

@pytest.mark.parametrize('failure',['missing','hash','rectangles','other_category'])
def test_no_category_is_inferred_without_exact_original_geometry(failure):
    p=proof()
    if failure=='missing':p={}
    if failure=='hash':p['grid_sha256']='0'*64
    if failure=='rectangles':p['rectangles'].pop()
    if failure=='other_category':p['rectangles'][3][5]=20
    result=run(p)
    assert GRID['rows'][0][0] not in result.answer
