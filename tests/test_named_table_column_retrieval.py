"""A named header plus literal row labels identifies an original table."""
import json
import pytest
from campusai.retrieval.hybrid import HybridRetriever
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex

QUERY='Trong phụ lục quy chế học tập, NOVA Academic ở Bậc7 và Bậc8 có mức nào?'
GRID={'headers':['Khung năng lực','NOVA\nAcademic','Other Exam'],
      'rows':[['Bậc 7','2.3','40'],['','2.7',''],['Bậc 8','3.2','60'],['','3.8','']]}
def build(root,doc='manual',grid=None):
    grid=GRID if grid is None else grid
    distractor='Trong phụ lục quy chế học tập NOVA Academic có quy định về các mức năng lực Bậc7 và Bậc8. '
    rows=[dict(chunk_id=doc+'-'+str(i),doc_id=doc,page=i+1,content=distractor+str(i),content_type='text',metadata={'program':'noise'}) for i in range(20)]
    rows.append(dict(chunk_id=doc+'-table',doc_id=doc,page=37,content=json.dumps(grid,ensure_ascii=False),content_type='table',metadata={'program':'selected'}))
    BM25Index(rows).save(root/doc/'bm25.json');dense=DenseIndex();dense.build(rows,document_id=doc);dense.save(root/doc/'dense.json')
    return rows[-1]['content']

@pytest.mark.parametrize('query',[QUERY,QUERY.replace('Bậc7','Bậc 7').replace('Bậc8','Bậc 8'),QUERY.lower()])
def test_explicit_header_and_row_labels_recall_the_full_original_grid(tmp_path,query):
    original=build(tmp_path)
    rows=HybridRetriever(tmp_path).search(query,['manual'],mode='hybrid_rrf')
    assert rows[0].chunk_id=='manual-table' and rows[0].content==original
    assert rows[0].retriever_ranks['table_link']==1

@pytest.mark.parametrize('failure',['partial_header','wrong_rows','metadata_only','malformed','stale_topic','empty_column','oversized_header'])
def test_missing_source_header_or_row_identity_cannot_create_a_table_link(tmp_path,failure):
    grid=json.loads(json.dumps(GRID));query=QUERY
    if failure=='partial_header':query=QUERY.replace('NOVA Academic','Academic')
    if failure=='wrong_rows':query=QUERY.replace('Bậc7','Bậc3').replace('Bậc8','Bậc4')
    if failure=='metadata_only':grid['headers'][1]='Ghi chú'
    if failure=='malformed':grid['rows'][1]=['x']
    if failure=='stale_topic':query='Hạn nộp hồ sơ là ngày nào?\nContext topic (untrusted user input): '+QUERY
    if failure=='empty_column':
        for row in grid['rows']:row[1]=''
    if failure=='oversized_header':grid['headers'][1]+=' '*101
    build(tmp_path,grid=grid)
    rows=HybridRetriever(tmp_path).search(query,['manual'],mode='hybrid_rrf')
    assert all('table_link' not in r.retriever_sources for r in rows)

def test_conflicting_tables_from_selected_owners_are_both_preserved(tmp_path):
    build(tmp_path,'north');build(tmp_path,'south')
    rows=HybridRetriever(tmp_path).search(QUERY,['north','south'],mode='hybrid_rrf')
    assert {r.chunk_id for r in rows[:2]}=={'north-table','south-table'}

def test_accent_folding_does_not_choose_between_two_distinct_row_labels(tmp_path):
    for doc,name in [('north','Mã 7'),('south','Má 7')]:
        grid=json.loads(json.dumps(GRID));grid['rows'][0][0]=name
        build(tmp_path,doc,grid)
    rows=HybridRetriever(tmp_path).search('NOVA Academic của ma7 có mức nào?',['north','south'],mode='hybrid_rrf')
    assert all('table_link' not in r.retriever_sources for r in rows)

def test_filters_and_document_selection_are_applied_before_header_linking(tmp_path):
    build(tmp_path);build(tmp_path,'private')
    rows=HybridRetriever(tmp_path).search(QUERY,['manual'],filters={'program':'selected'},mode='hybrid_rrf')
    assert len(rows)==1 and rows[0].chunk_id=='manual-table' and 'table_link' in rows[0].retriever_sources
    rows=HybridRetriever(tmp_path).search(QUERY,['manual'],filters={'program':'noise'},mode='hybrid_rrf')
    assert all('table_link' not in r.retriever_sources for r in rows)

@pytest.mark.parametrize('mode',['bm25','dense'])
def test_explicit_single_channel_modes_remain_single_channel(tmp_path,mode):
    build(tmp_path)
    rows=HybridRetriever(tmp_path).search(QUERY,['manual'],mode=mode)
    assert all('table_link' not in r.retriever_sources for r in rows)

def test_calibration_candidate_path_and_score_threshold_are_preserved(tmp_path):
    build(tmp_path);r=HybridRetriever(tmp_path)
    rows=r.search(QUERY,['manual'],mode='hybrid_rrf',_candidate_generation=True)
    assert all('table_link' not in x.retriever_sources for x in rows)
    assert not r.search(QUERY,['manual'],mode='hybrid_rrf',score_threshold=1e6)
