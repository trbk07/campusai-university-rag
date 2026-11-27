"""An indexed literal grid row is body data, never a numbered section title."""
import pytest
from campusai.ingestion.chunker import _looks_like_heading, make_chunks

@pytest.mark.parametrize('line', [
    '1 | Dưới18 Sinh viên năm nhất',
    '2 | Từ18 đến dưới 42 Sinh viên năm hai',
    '3. | Từ42 trở lên Sinh viên năm ba',
    '4) | ≥64 | Nhóm cuối',
    '| 5 | Other | 7 |',
    '7 | ABC241 | Methods |',
])
@pytest.mark.parametrize('layout',[None,{'bold':True,'is_larger_font':True}])
def test_indexed_numeric_grid_is_body_even_when_bold(line,layout):
    assert not _looks_like_heading(line,layout)[0]


def test_grid_rows_remain_with_their_literal_introduction():
    intro='Xếp trình độ dựa trên tín chỉ tích lũy theo bảng dưới đây:'
    rows=['1 | Dưới18 Sinh viên năm nhất','2 | Từ18 đến dưới 42 Sinh viên năm hai',
          '3. | Từ42 trở lên Sinh viên năm ba']
    body='Điều 6. Xếp trình độ\n'+intro+'\nTT | Tín chỉ | Trình độ\n'+'\n'.join(rows)
    chunks=make_chunks([dict(page=3,text=body)],'source',{})
    same=next(c for c in chunks if intro in c.content)
    assert all(row in same.content for row in rows)
    assert same.heading_path==['Điều 6. Xếp trình độ']
    assert same.page_range==(3,3)


def test_short_numeric_row_cannot_consume_a_following_wrapped_label():
    body='Điều 6. Mức tham khảo\nTT | Giá trị | Nhóm\n1 | 17\nÁP DỤNG\n2 | 29'
    chunks=make_chunks([dict(page=3,text=body)],'source',{})
    found=next(c for c in chunks if '1 | 17' in c.content)
    assert '1 | 17 ÁP DỤNG' not in found.content
    assert all('1 | 17' not in str(h) for h in found.heading_path)


def test_page_crossing_rows_retain_physical_page_provenance():
    chunks=make_chunks([dict(page=2,text='Điều 6. Xếp trình độ\nPhân loại theo bảng:\nTT | Tín chỉ | Nhóm'),
                       dict(page=3,text='1 | Dưới18 Nhóm A\n2 | Từ18 trở lên Nhóm B')],'source',{})
    found=next(c for c in chunks if 'Phân loại theo bảng:' in c.content)
    assert 'Từ18 trở lên Nhóm B' in found.content
    assert found.page_range==(2,3)


@pytest.mark.parametrize('line', [
    '1. Điều kiện tuyển sinh', '2. Mức tối thiểu 17 tín chỉ',
    '3. Chọn nhóm | Ghi chú', '4. Kế hoạch học tập',
])
def test_real_numbered_headings_are_not_removed(line):
    assert _looks_like_heading(line)[0]


def test_a_following_article_remains_a_hard_boundary():
    chunks=make_chunks([dict(page=3,text='Điều 6. Xếp nhóm\nBảng:\n1 | 17 Nhóm A\n2 | 29 Nhóm B\nĐiều 7. Ghi danh\nĐơn nộp tại Khoa.')],'source',{})
    tablebody=next(c for c in chunks if '1 | 17' in c.content)
    assert 'Đơn nộp' not in tablebody.content
    assert next(c for c in chunks if 'Đơn nộp' in c.content).heading_path==['Điều 7. Ghi danh']


@pytest.mark.parametrize('render',[None,'gray-small-print-tail-v5','gray-small-print-tail-relations-v6','gray-small-print-grade-cells-v7'])
def test_exact_previous_producer_jobs_remain_readable(render):
    from campusai.ingestion.background import state
    options=state.normalize_options(dict(enable_ocr=True,ocr_backend='tesseract'))
    previous=state._producer_identity('d'*64,options,current=True,
        chunker_version='structure-v13-literal-section-ownership',render_policy=render)
    assert previous!=state.job_identity('d'*64,options)
    assert previous in state.accepted_job_identities('d'*64,options)
