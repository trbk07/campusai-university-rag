"""A bare wrapped member prefix needs its own literal issuing heading."""
import pytest
from campusai.ingestion.metadata_detector import _institution_name
from campusai.retrieval.institution_scope import source_institution_proof

PARENT='ĐẠI HỌC LIÊN HIỆP BẮC SƠN'
MEMBER='TRƯỜNG ĐẠI HỌC KỸ THUẬT ĐÔNG HẢI'


def document(*,role=MEMBER,body=False,competing=False):
    lines=[PARENT,'TRƯỜNG ĐẠI HỌC','KỸ THUẬT ĐÔNG HẢI','Số: 987/QĐ','QUYẾT ĐỊNH']
    if body:lines+=['Căn cứ quy định của cấp trên;']
    lines+=['HIỆU TRƯỞNG '+role]
    if competing:lines+=['HIỆU TRƯỞNG TRƯỜNG ĐẠI HỌC VĂN HÓA PHƯƠNG NAM']
    lines+=['Căn cứ văn bản liên quan;']
    return dict(doc_id='source',items=[dict(doc_id='source',chunk_id='c'+str(i),page=1,content=line,metadata={})
        for i,line in enumerate(lines)])


def test_issuer_proof_is_a_literal_line_from_the_correct_original_chunk():
    doc=document();proof=source_institution_proof(doc)
    assert proof and proof['name']==MEMBER and proof['chunk_id']=='c5'
    assert proof['quote']==doc['items'][5]['content'] and proof['page']==1


def test_ingestion_metadata_uses_the_same_literal_issuing_name():
    text='\n'.join(item['content'] for item in document()['items'])
    assert _institution_name(text)==MEMBER


def test_generic_prefix_does_not_expand_without_a_full_issuing_heading():
    doc=document();doc['items']=[i for i in doc['items'] if not i['content'].startswith('HIỆU TRƯỞNG')]
    proof=source_institution_proof(doc)
    assert proof and proof['name']==PARENT


def test_body_references_cannot_replace_the_cover_parent():
    proof=source_institution_proof(document(body=True))
    assert proof and proof['name']==PARENT


def test_competing_issuing_names_are_ambiguous():
    assert source_institution_proof(document(competing=True)) is None


def test_named_member_cover_cannot_be_replaced_by_another_role_heading():
    doc=document();doc['items'][1]['content']=MEMBER
    doc['items'][5]['content']='HIỆU TRƯỞNG TRƯỜNG ĐẠI HỌC VĂN HÓA PHƯƠNG NAM'
    proof=source_institution_proof(doc)
    assert proof and proof['name']==MEMBER


@pytest.mark.parametrize('name',['TRƯỜNG ĐẠI HỌC HẢI ĐĂNG 8','TRƯỜNG ĐẠI HỌC SÔNG XANH'])
def test_no_school_name_or_number_is_invented_by_the_resolution(name):
    doc=document(role=name);doc['items'][2]['content']=name[len('TRƯỜNG ĐẠI HỌC '):]
    proof=source_institution_proof(doc)
    assert proof and proof['name']==name and name in proof['quote']


def test_a_following_page_cannot_supply_a_different_issuer_for_metadata():
    text=PARENT+'\nTRƯỜNG ĐẠI HỌC\nKỸ THUẬT ĐÔNG HẢI\n## Page 2\nHIỆU TRƯỞNG '+MEMBER
    assert _institution_name(text)==PARENT


def test_a_complete_member_heading_is_stronger_than_another_wrapped_heading():
    doc=document();doc['items'].insert(1,dict(doc_id='source',chunk_id='named',page=1,content='TRƯỜNG ĐẠI HỌC HẢI ĐĂNG',metadata={}))
    proof=source_institution_proof(doc)
    assert proof and proof['name']=='TRƯỜNG ĐẠI HỌC HẢI ĐĂNG'


@pytest.mark.parametrize('render',['gray-small-print-tail-v5','gray-small-print-tail-relations-v6','gray-small-print-grade-cells-v7'])
def test_exact_v5_metadata_producer_jobs_remain_readable(render):
    import hashlib,json
    from campusai.ingestion.background import state
    from campusai.ingestion.docling_parser import TEXT_COVERAGE_VERSION
    from campusai.ingestion.table_extractor import TABLE_EXTRACTOR_VERSION
    from campusai.ingestion.ocr_symbols import SYMBOL_POLICY
    options=state.normalize_options(dict(enable_ocr=True,ocr_backend='tesseract'))
    payload=dict(source_sha256='a'*64,options={k:v for k,v in options.items() if k!='progressive_ocr'},
        text_coverage_version=TEXT_COVERAGE_VERSION,table_extractor_version=TABLE_EXTRACTOR_VERSION,
        chunker_version='structure-v12-captioned-numeric-rows',metadata_detector_version='source-labelled-v5-numbered-institution',
        ocr_render_policy=render,ocr_symbol_policy=SYMBOL_POLICY)
    legacy=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    assert legacy in state.accepted_job_identities('a'*64,options)
    assert legacy!=state.job_identity('a'*64,options)
