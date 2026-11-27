from types import SimpleNamespace

import pytest

from campusai.web_documents import WebDocuments
from campusai.rag.page_queries import page_intervals,select_physical_pages


@pytest.mark.parametrize('institution,filename,question',[
    ('TRƯỜNG ĐẠI HỌC LAM TRANG','rules.pdf','Theo Quy chế Lam Trang 2029, điều kiện chuyển cơ sở là gì?'),
    ('TRƯỜNG ĐẠI HỌC HẢI TRANG','rules.pdf','Quy chế Hải Trang 2031 có cho học cải thiện không?'),
    ('TRƯỜNG ĐẠI HỌC LAM TRANG','rules.pdf','Quy che lam trang 2029 yeu cau hoc phan the nao?'),
    ('UNIVERSITY OF BLUE PAGE','handbook.pdf','Under Blue Page 2032, what are the registration conditions?'),
    ('TRƯỜNG ĐẠI HỌC SAO BẮC','Guide Page 2033.pdf','What does Guide Page 2033.pdf require for graduation?'),
])
def test_verified_source_names_do_not_trigger_physical_page_requests(institution,filename,question):
    service=SimpleNamespace(reset_request_state=lambda:None)
    web=WebDocuments(SimpleNamespace(query_service=service,ingestion_defaults={}))
    selected=[dict(doc_id='source',name=filename,ready=True,page_count=17,metadata={})]
    web._registry=SimpleNamespace(metadata_list=lambda **kwargs:[dict(doc_id='source',metadata=dict(institution=institution))])
    calls=[]
    web.answer_physical_pages=lambda *args:calls.append(args) or dict(wrong_physical_route=True)
    assert web.answer_document_info(question,dict(doc_ids=['source']),{},source_documents=selected) is None
    assert calls==[]


@pytest.mark.parametrize('question',[
    'Đọc trang 7 của Quy chế Lam Trang 2029.',
    'Read page 6 of the Blue Page 2032 handbook.',
    'Đọc trang 2038 của Quy chế Lam Trang 2029.',
])
def test_explicit_page_requests_still_use_physical_page_route(question):
    web=WebDocuments(SimpleNamespace(query_service=SimpleNamespace(reset_request_state=lambda:None),ingestion_defaults={}))
    selected=[dict(doc_id='source',name='rules.pdf',ready=True,page_count=17,
        metadata=dict(institution='TRƯỜNG ĐẠI HỌC LAM TRANG'))]
    expected=dict(explicit_physical_request=True)
    web.answer_physical_pages=lambda *args:expected
    assert web.answer_document_info(question,dict(doc_ids=['source']),{},source_documents=selected)==expected


@pytest.mark.parametrize('question,expected',[
    ('Quy chế Lam Trang 2029, đọc trang 4-6.',[(4,6)]),
    ('Read pages 3 through 5 of University of Blue Page 2032.',[(3,5)]),
    ('Đọc trang đầu của Quy chế Lam Trang 2029.',[(1,1)]),
    ('Đọc trang 2038 của Quy chế Lam Trang 2029.',[(2038,2038)]),
])
def test_only_source_name_spans_are_masked_for_locators(question,expected):
    documents=[dict(metadata=dict(institution='TRƯỜNG ĐẠI HỌC LAM TRANG')),
        dict(metadata=dict(institution='UNIVERSITY OF BLUE PAGE'))]
    assert page_intervals(question,documents=documents)==expected


def test_invalid_explicit_page_is_not_dropped_with_source_year():
    documents=[dict(metadata=dict(institution='TRƯỜNG ĐẠI HỌC LAM TRANG'))]
    assert select_physical_pages('Đọc trang 2038 của Quy chế Lam Trang 2029.',17,documents=documents)==([], 'page_scope_unavailable')
