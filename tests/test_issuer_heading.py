"""Printed issuing-school heading takes precedence over inferred parent metadata."""
import pytest
from campusai.retrieval.institution_scope import _source_options

PARENT='ĐẠI HỌC VÙNG CAO'
CHILD='TRƯỜNG ĐẠI HỌC SÔNG BIẾC'
OTHER='TRƯỜNG ĐẠI HỌC RỪNG SỚM'

def document(header, later='', metadata=PARENT):
    return {'doc_id':'one','items':[
        {'chunk_id':'cover','doc_id':'one','page':1,'content':header,
         'metadata':{'institution':metadata,'source_name':'rules.pdf'}},
        {'chunk_id':'body','doc_id':'one','page':2,'content':later,
         'metadata':{'institution':metadata}}]}

@pytest.mark.parametrize('suffix',['',' Độc lập - Tự do - Hạnh phúc'])
def test_cover_member_school_overrides_inferred_parent_and_later_variants(suffix):
    d=document(f'{PARENT}\n{CHILD}{suffix}\nSố: 17/QĐ\nQUYẾT ĐỊNH',
               f'{CHILD} - ĐH Vùng Cao\n{OTHER}')
    assert _source_options([d])==(CHILD,)

def test_cover_identity_has_literal_same_document_proof():
    from campusai.retrieval.institution_scope import source_institution_proof
    d=document(f'{PARENT}\n{CHILD}\nQUYẾT ĐỊNH')
    proof=source_institution_proof(d)
    assert proof=={'name':CHILD,'doc_id':'one','chunk_id':'cover','page':1,'quote':CHILD}

def test_unrelated_school_after_legal_boundary_cannot_override_metadata():
    d=document(f'{PARENT}\nQUYẾT ĐỊNH\nCăn cứ công văn\n{OTHER}')
    assert _source_options([d])==(PARENT,)

def test_two_different_cover_members_do_not_establish_unique_issuer():
    from campusai.retrieval.institution_scope import source_institution_proof
    d=document(f'{PARENT}\n{CHILD}\n{OTHER}\nQUYẾT ĐỊNH')
    assert source_institution_proof(d) is None

def test_no_child_is_invented_when_only_parent_is_printed():
    d=document(f'{PARENT}\nQUYẾT ĐỊNH')
    assert _source_options([d])==(PARENT,)

def test_distinct_member_sources_remain_distinct_options():
    a=document(f'{PARENT}\n{CHILD}\nQUYẾT ĐỊNH')
    b=document(f'{PARENT}\n{OTHER}\nQUYẾT ĐỊNH');b['doc_id']='two'
    for item in b['items']:item['doc_id']='two'
    assert set(_source_options([a,b]))=={CHILD,OTHER}

def test_english_heading_is_not_replaced_with_unverified_metadata():
    d=document('Silver River University\nAcademic Regulations',metadata='Old Metadata University')
    assert _source_options([d])==('Silver River University',)
