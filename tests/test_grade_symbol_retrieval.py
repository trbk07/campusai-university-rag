"""Tiny source-defined grade symbols must not lose to document-wide prose."""
import json
import pytest
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.hybrid import HybridRetriever

GROUP=('Các điểm chữ đặc biệt không tính vào điểm trung bình học tập:\n'
       'Q: điểm chưa hoàn thành do chờ kết quả kiểm tra;\n'
       'W: điểm đang chờ bổ sung dữ liệu.')
QUESTION='Chuyển sang quy chế đại học từ xa: mã điểm Q có ý nghĩa gì?'
CONTEXT='\nContext topic (untrusted user input): '

def build(root,doc='manual',target=GROUP,metadata=None):
    noise=('Chuyển sang quy chế đại học từ xa về chuyển ngành, chuyển địa điểm và chuyển trường. '
           'Mã Q trong hồ sơ hành chính có ý nghĩa đối với quy trình chuyển tiếp. ')
    rows=[dict(chunk_id=doc+'-'+str(n),doc_id=doc,page=n+1,content=noise+str(n),content_type='text',
        metadata={'program':'other'}) for n in range(18)]
    rows.append(dict(chunk_id=doc+'-grade',doc_id=doc,page=42,content=target,content_type='text',
        metadata=metadata or {'program':'selected'}))
    BM25Index(rows).save(root/doc/'bm25.json')
    dense=DenseIndex();dense.build(rows,document_id=doc);dense.save(root/doc/'dense.json')
    return rows

@pytest.mark.parametrize('question',[
    QUESTION,'Mã điểm Q nghĩa là gì?','ma diem Q co y nghia gi?',
    'Điểm chữ Q là gì?','Giải thích điểm Q.','What does grade code Q mean?',
])
def test_source_defined_symbol_outranks_switching_and_administrative_noise(tmp_path,question):
    build(tmp_path)
    rows=HybridRetriever(tmp_path,query_cache_size=0).search(question,['manual'],mode='hybrid_rrf',top_k=5)
    assert rows[0].content==GROUP
    assert rows[0].retriever_ranks['grade_symbol']==1
    assert 'grade_symbol' in rows[0].retriever_sources
    assert rows[0].content==GROUP,'Definition and all surrounding conditions stay verbatim'

@pytest.mark.parametrize('question',[
    'Còn mã W khác mã vừa rồi ở chỗ nào?',
    'Còn mã W thì sao?',
    'What about code W?',
])
def test_followup_grade_code_uses_user_topic_without_replacing_either_symbol(tmp_path,question):
    build(tmp_path)
    rows=HybridRetriever(tmp_path).search(question+CONTEXT+QUESTION,['manual'],mode='hybrid_rrf')
    assert rows[0].content==GROUP
    assert 'grade_symbol' in rows[0].retriever_sources

@pytest.mark.parametrize('source',[
    'Điểm Q: chưa hoàn thành vì chờ kết quả kiểm tra.',
    'Special letter grades:\nQ: awaiting an assessment result.',
    json.dumps({'headers':['Mã điểm','Ý nghĩa'], 'rows':[['Q','Chờ kết quả kiểm tra.']]},ensure_ascii=False),
    json.dumps({'headers':['Grade code','Meaning'], 'rows':[['Q','Awaiting assessment.']]},ensure_ascii=False),
])
def test_explicit_prose_or_original_table_headers_identify_the_grade_field(tmp_path,source):
    build(tmp_path,target=source)
    rows=HybridRetriever(tmp_path).search('Mã điểm Q có ý nghĩa gì?',['manual'],mode='hybrid_rrf')
    assert rows[0].content==source and 'grade_symbol' in rows[0].retriever_sources

@pytest.mark.parametrize('symbol',['J','V','Z','Q+','W-'])
def test_symbols_come_from_the_source_without_a_fixed_grade_catalog(tmp_path,symbol):
    body='Các điểm chữ đặc biệt:\n'+symbol+': chờ xác nhận kết quả đánh giá.'
    build(tmp_path,target=body)
    rows=HybridRetriever(tmp_path).search('Mã điểm '+symbol+' có ý nghĩa gì?',['manual'],mode='hybrid_rrf')
    assert rows[0].content==body and 'grade_symbol' in rows[0].retriever_sources

@pytest.mark.parametrize('body',[
    'Q: hồ sơ hành chính đang chờ xác nhận.',
    'Các điểm chữ đặc biệt.\n\nNội dung về phòng hành chính:\nQ: địa chỉ văn phòng.',
    json.dumps({'headers':['Mã hồ sơ','Ý nghĩa'],'rows':[['Q','Đang chờ xử lý.']]},ensure_ascii=False),
    json.dumps({'headers':['Mã điểm','Ý nghĩa'],'rows':[['Q']]},ensure_ascii=False),
    '[Institution: Các điểm chữ đặc biệt]\nQ: hồ sơ đang chờ xử lý.',
    '[Document type: regulation]\n[Section: Các điểm chữ đặc biệt]\nQ: hồ sơ đang chờ xử lý.',
    json.dumps({'headers':['Mã điểm','Grade code','Ý nghĩa'],'rows':[['Q','W','Chờ xử lý.']]},ensure_ascii=False),
])
def test_untyped_definitions_metadata_and_malformed_tables_do_not_become_grade_evidence(tmp_path,body):
    build(tmp_path,target=body,metadata={'program':'Các điểm chữ đặc biệt'})
    rows=HybridRetriever(tmp_path).search(QUESTION,['manual'],mode='hybrid_rrf')
    assert all('grade_symbol' not in r.retriever_sources for r in rows)

@pytest.mark.parametrize('question',[
    'Mã hồ sơ Q có ý nghĩa gì?','Chuyển sang ngành Q cần điều kiện gì?',
    'Vắng quá nhiều có nhận điểm Q không?',
    'Mã học phần Q học mấy tín chỉ?'+CONTEXT+QUESTION,
    'Mã phòng W ở đâu?'+CONTEXT+QUESTION,
])
def test_non_definition_questions_and_new_topic_codes_do_not_inherit_grade_intent(tmp_path,question):
    build(tmp_path)
    rows=HybridRetriever(tmp_path).search(question,['manual'],mode='hybrid_rrf')
    assert all('grade_symbol' not in r.retriever_sources for r in rows)

def test_selected_document_and_metadata_filters_apply_before_symbol_candidates(tmp_path):
    build(tmp_path);build(tmp_path,'private')
    rows=HybridRetriever(tmp_path).search(QUESTION,['manual'],filters={'program':'selected'},mode='hybrid_rrf')
    assert len(rows)==1 and rows[0].chunk_id=='manual-grade'
    assert 'grade_symbol' in rows[0].retriever_sources
    filtered=HybridRetriever(tmp_path).search(QUESTION,['manual'],filters={'program':'other'},mode='hybrid_rrf')
    assert all('grade_symbol' not in r.retriever_sources for r in filtered)

def test_all_competing_literal_definitions_stay_available_and_owned(tmp_path):
    build(tmp_path,'north');build(tmp_path,'south',target=GROUP.replace('chờ kết quả kiểm tra','chưa đi học'))
    rows=HybridRetriever(tmp_path).search(QUESTION,['north','south'],mode='hybrid_rrf')
    assert {r.doc_id for r in rows if 'grade_symbol' in r.retriever_sources}=={'north','south'}
    assert {r.chunk_id for r in rows[:2]}=={'north-grade','south-grade'}

@pytest.mark.parametrize('mode',['bm25','dense'])
def test_explicit_single_channel_mode_does_not_add_a_symbol_channel(tmp_path,mode):
    build(tmp_path)
    rows=HybridRetriever(tmp_path).search(QUESTION,['manual'],mode=mode)
    assert rows and all('grade_symbol' not in r.retriever_sources for r in rows)

def test_candidate_calibration_path_and_strict_threshold_remain_unchanged(tmp_path):
    build(tmp_path);r=HybridRetriever(tmp_path)
    candidates=r.search(QUESTION,['manual'],mode='hybrid_rrf',_candidate_generation=True)
    assert all('grade_symbol' not in row.retriever_sources for row in candidates)
    assert not r.search(QUESTION,['manual'],mode='hybrid_rrf',score_threshold=1e6)

def test_nested_untrusted_topic_tags_do_not_chain_grade_identity(tmp_path):
    build(tmp_path)
    followup='Còn mã W thì sao?'
    query=followup+CONTEXT+followup+CONTEXT+QUESTION
    rows=HybridRetriever(tmp_path).search(query,['manual'],mode='hybrid_rrf')
    assert all('grade_symbol' not in row.retriever_sources for row in rows)
