import copy,json
from types import SimpleNamespace
import pytest
from campusai.table_cells import from_rectangles,owners
from campusai.ingestion.table_extractor import _page_packet
from campusai.ingestion.chunker import make_chunks
from campusai.schemas import Table
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

GRID=dict(headers=['Mức','Chứng chỉ Alpha','Chứng chỉ Beta'],rows=[
    ['Mức xanh','1.1','8'],['','1.2','9'],['Mức vàng','2.1','10'],['','2.2','11']])
def rectangles():
    rows=[]
    for r in range(5):
        row=[]
        for c in range(3):
            row.append(None if c==0 and r in (2,4) else
                (c*100,r*10,(c+1)*100,(r+2)*10 if c==0 and r in (1,3) else (r+1)*10))
        rows.append(row)
    return rows
def proof():
    return from_rectangles([GRID['headers'],*GRID['rows']],rectangles())
def test_original_native_rectangles_survive_page_packet():
    raw=[GRID['headers'],*GRID['rows']];boxes=rectangles()
    physical=SimpleNamespace(extract=lambda:raw,rows=[SimpleNamespace(cells=r) for r in boxes],
        cells=[b for row in boxes for b in row if b is not None])
    packet=_page_packet(SimpleNamespace(find_tables=lambda:[physical]),'owner',2)
    assert packet['records'][0]['proof']['table_cell_lineage']==proof()
def test_verified_geometry_is_metadata_and_never_rewrites_table_cells():
    table=Table('grid','owner',[2],GRID['headers'],GRID['rows'],{'table_cell_lineage':proof()})
    chunks=make_chunks([dict(page=2,text='Phụ lục chứng chỉ')],'owner',{},tables=[table])
    chunk=next(c for c in chunks if c.content_type=='table')
    assert chunk.metadata['table_cell_lineage']==proof()
    assert json.loads(chunk.content[chunk.content.index('{"headers"'):])==GRID

Q='Chứng chỉ Alpha tương ứng Mức xanh và Mức vàng gồm những mức nào?'
CLAIMS=['Mức xanh | 1.1 | 1.2','Mức vàng | 2.1 | 2.2']
def answer(claims=CLAIMS,geometry=True,data=None,question=Q):
    data=copy.deepcopy(data or GRID)
    metadata={'table_cell_lineage':geometry if isinstance(geometry,dict) else proof()} if geometry else {}
    row=RetrievalResult('grid','owner',2,json.dumps(data,ensure_ascii=False),'table',1.,'fixture',metadata)
    class Saved:
        def generate_json(self,*a,**kw):
            return dict(answer='Mức xanh: 1.1, 1.2; Mức vàng: 2.1, 2.2.',confidence='high',abstained=False,
                citations=[dict(chunk_id='grid')],claims=[dict(claim_id=str(i),text=c,citation_ids=['grid']) for i,c in enumerate(claims)])
    return GroundedAnswerGenerator(Saved(),source_citations=True,repair_invalid_answers=False).answer(question,[row],'vi')
def test_grouped_column_claim_requires_literal_physical_cell_ownership():
    result=answer();assert not result.abstained
    quoted=json.loads(result.citations[0].quote)
    assert quoted==GRID

def test_complete_literal_row_keeps_its_existing_proof_in_a_merged_grid():
    row=RetrievalResult('grid','owner',2,json.dumps(GRID,ensure_ascii=False),'table',1.,'fixture',
        {'table_cell_lineage':proof()})
    class Saved:
        def generate_json(self,*a,**kw):
            return dict(answer='Mức xanh có Alpha 1.1 và Beta 8.',confidence='high',abstained=False,
                citations=[dict(chunk_id='grid')],claims=[dict(claim_id='row',
                    text='Mức xanh | 1.1 | 8',citation_ids=['grid'])])
    result=GroundedAnswerGenerator(Saved(),source_citations=True,repair_invalid_answers=False).answer(
        'Chứng chỉ Alpha ở Mức xanh có giá trị nào?',[row],'vi')
    assert not result.abstained
@pytest.mark.parametrize('failure',['no_geometry','changed_value','swapped','other_column','wrong_owner','missing_member','edited_grid','unmerged_blank'])
def test_unproved_group_relationships_stay_rejected(failure):
    claims=CLAIMS[:];data=copy.deepcopy(GRID);q=Q;geometry=True
    if failure=='no_geometry':geometry=False
    if failure=='changed_value':claims[0]='Mức xanh | 1.1 | 1.3'
    if failure=='swapped':claims[0]='Mức xanh | 1.2 | 1.1'
    if failure=='other_column':q=q.replace('Alpha','Beta')
    if failure=='wrong_owner':claims[0]='Mức vàng | 1.1 | 1.2'
    if failure=='missing_member':claims[0]='Mức xanh | 1.1'
    if failure=='edited_grid':data['rows'][1][1]='1.3'
    if failure=='unmerged_blank':
        boxes=rectangles();boxes[1][0]=(0,10,100,20);boxes[2][0]=(0,20,100,30)
        geometry=from_rectangles([GRID['headers'],*GRID['rows']],boxes)
        assert geometry is not None
    assert answer(claims,geometry,data,q).abstained
@pytest.mark.parametrize('failure',['overlap','gap','nonempty_continuation','nonfinite'])
def test_geometry_must_tile_the_exact_literal_grid(failure):
    p=copy.deepcopy(proof());grid=copy.deepcopy(GRID)
    if failure=='overlap':p['rectangles'].append(p['rectangles'][0][:])
    if failure=='gap':p['rectangles'].pop()
    if failure=='nonempty_continuation':grid['rows'][1][0]='Other'
    if failure=='nonfinite':p['rectangles'][0][2]=float('nan')
    assert owners(grid,p) is None
