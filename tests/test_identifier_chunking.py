import pytest
from campusai.ingestion.chunker import _looks_like_heading,make_chunks


@pytest.mark.parametrize('code',['FR.LAB.07/X.03','PROC.ADMIN.18','REG-OPS-21','AB_24_7'])
@pytest.mark.parametrize('layout',[None,{'bold':True,'is_larger_font':True}])
def test_standalone_structured_identifiers_are_values_not_titles(code,layout):
    assert not _looks_like_heading(code,layout)[0]


def test_wrapped_form_name_and_literal_code_stay_in_one_section():
    name='Phiếu đăng ký sử dụng phòng thực hành'
    code='FR.LAB.07/X.03'
    text='DANH SÁCH BIỂU MẪU\n'+name+'\n'+code+'\nThời gian lưu: 7 năm'
    chunks=make_chunks([dict(page=4,text=text)],'fictional-source',{})
    assert any(name in c.content and code in c.content for c in chunks)
    assert all(code not in c.heading_path for c in chunks)


@pytest.mark.parametrize('title',['Điều 7. Hồ sơ đăng ký','2. Quản lý phòng thực hành','DANH SÁCH BIỂU MẪU'])
def test_real_named_section_headings_remain_headings(title):
    assert _looks_like_heading(title)[0]


@pytest.mark.parametrize('backend',['tesseract','rapidocr'])
def test_previous_chunk_producer_remains_readable_but_is_not_current(backend):
    from campusai.ingestion.background import state
    options=state.normalize_options(dict(enable_ocr=True,ocr_backend=backend))
    previous=state._producer_identity('b'*64,options,current=True,
        chunker_version='structure-v14-indexed-table-rows',
        metadata_version='source-labelled-v6-wrapped-issuer',
        render_policy='gray-small-print-grade-cells-relations-v8')
    assert previous!=state.job_identity('b'*64,options)
    assert previous in state.accepted_job_identities('b'*64,options)


@pytest.mark.parametrize('value',['7 năm sau tốt nghiệp','4 months after completion','15 ngày kể từ khi ký'])
def test_retention_values_are_not_section_titles(value):
    assert not _looks_like_heading(value)[0]


def test_distinct_retention_values_stay_after_their_own_form_codes():
    text='DANH MỤC\nPhiếu vật tư\nFR.OP.01/A.2\n7 năm sau tốt nghiệp\nSổ theo dõi vật tư\nFR.OP.01/A.3\n15 năm sau tốt nghiệp'
    chunks=make_chunks([dict(page=2,text=text)],'fictional',{})
    assert any('FR.OP.01/A.2\n7 năm' in c.content for c in chunks)
    assert any('FR.OP.01/A.3\n15 năm' in c.content for c in chunks)
