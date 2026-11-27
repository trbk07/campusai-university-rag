"""Long legal headings and table provenance must follow actual source sections."""
import pytest
from campusai.ingestion.chunker import make_chunks,_looks_like_heading
from campusai.schemas import Table

LONG='Điều 7. Kế hoạch tổ chức giảng dạy và học tập cho sinh viên theo các hình thức đào tạo khác nhau'


@pytest.mark.parametrize('layout',[None,{'bold':True,'is_larger_font':False},{'bold':False,'is_larger_font':True}])
def test_a_long_explicit_article_title_is_not_lost_to_a_short_heading_word_limit(layout):
    assert _looks_like_heading(LONG,layout)==(True,1,LONG)


def test_native_plain_prose_does_not_gain_a_legal_heading_from_numbering_alone():
    assert not _looks_like_heading(LONG,{'bold':False,'is_larger_font':False})[0]


def test_cached_source_retains_the_new_legal_parent_for_its_following_body():
    chunks=make_chunks([dict(page=3,text='Điều 6. Đăng ký\nĐơn nộp trực tiếp.\n'+LONG+'\nLịch được công bố trước kỳ học.')],'source',{})
    found=next(c for c in chunks if 'Lịch được công bố' in c.content)
    assert found.heading_path==[LONG]


@pytest.mark.parametrize('line',[
    'Điều 7. Kế hoạch tổ chức giảng dạy và học tập ........................................... 18',
    'Article 9. Academic records ................................ 22',
])
def test_contents_entries_are_not_governing_article_headers(line):
    assert not _looks_like_heading(line)[0]


def table():
    return Table('grid','source',[3],['Field','Value'],[['Alpha','17'],['Beta','28']],{})


def test_a_table_uses_its_literal_grid_section_not_the_first_section_on_the_page():
    body='Điều 6. Đăng ký\nĐơn nộp trực tiếp.\nĐiều 7. Bảng tham khảo\nField\nValue\nAlpha\n17\nBeta\n28'
    chunks=make_chunks([dict(page=3,text=body)],'source',{},tables=[table()])
    grid=next(c for c in chunks if c.content_type=='table')
    assert grid.heading_path==['Điều 7. Bảng tham khảo']
    assert grid.metadata['heading_path']==grid.heading_path


def test_table_section_is_unknown_when_multiple_sections_have_the_same_grid():
    grid='Field\nValue\nAlpha\n17\nBeta\n28'
    body='Điều 6. Nhóm thứ nhất\n'+grid+'\nĐiều 7. Nhóm thứ hai\n'+grid
    chunks=make_chunks([dict(page=3,text=body)],'source',{},tables=[table()])
    assert next(c for c in chunks if c.content_type=='table').heading_path==[]


def test_a_nonmatching_table_cannot_inherit_an_arbitrary_same_page_section():
    body='Điều 6. Nhóm thứ nhất\nMột nội dung.\nĐiều 7. Nhóm thứ hai\nNội dung khác.'
    chunks=make_chunks([dict(page=3,text=body)],'source',{},tables=[table()])
    assert next(c for c in chunks if c.content_type=='table').heading_path==[]


def test_a_single_unambiguous_section_still_owns_a_nontextual_table():
    chunks=make_chunks([dict(page=3,text='Điều 6. Quy định\nBảng dưới đây.')],'source',{},tables=[table()])
    assert next(c for c in chunks if c.content_type=='table').heading_path==['Điều 6. Quy định']


def test_numbered_cached_clause_keeps_its_literal_article_parent():
    body='Điều 7. Bảng tham khảo\nNội dung quy định.\n4. Thang tham khảo\nField\nValue\nAlpha\n17\nBeta\n28'
    chunks=make_chunks([dict(page=3,text=body)],'source',{},tables=[table()])
    assert next(c for c in chunks if c.content_type=='table').heading_path==[
        'Điều 7. Bảng tham khảo','4. Thang tham khảo']


@pytest.mark.parametrize('render',[None,'gray-small-print-tail-v5','gray-small-print-tail-relations-v6','gray-small-print-grade-cells-v7'])
def test_previous_chunker_producer_jobs_remain_readable_but_new_work_has_a_new_identity(render):
    from campusai.ingestion.background import state
    options=state.normalize_options(dict(enable_ocr=True,ocr_backend='tesseract'))
    previous=state._producer_identity('c'*64,options,current=True,
        chunker_version='structure-v12-captioned-numeric-rows',render_policy=render)
    assert previous!=state.job_identity('c'*64,options)
    assert previous in state.accepted_job_identities('c'*64,options)


def test_cached_text_upgrade_cannot_silently_drop_visual_semester_scope(tmp_path):
    from campusai.schemas import Document,Chunk
    from campusai.ingestion.pipeline import _rechunk_cached_source
    parsed=tmp_path/'parsed.md';parsed.write_text('## Page 1\nCourse ABC123\n',encoding='utf8')
    document=Document('source','source.pdf',1,metadata={'source_hash':'source',
        'chunker_version':'structure-v12-captioned-numeric-rows','readable_pages':[1]},
        chunks=[Chunk('old','source',1,'Course ABC123',metadata={'diagram_semester_groups':[
            dict(semester='2',course_codes=['ABC123'],bbox=[1,2,3,4]) ]})])
    assert _rechunk_cached_source(document,parsed) is None
    assert document.chunks[0].metadata['diagram_semester_groups'][0]['semester']=='2'
