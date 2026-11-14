"""RapidOCR must reject oversized raster allocations before rendering."""
import sys
from types import SimpleNamespace
import fitz
import pytest
from campusai.ingestion import ocr


@pytest.fixture
def fake_ocr(monkeypatch):
    monkeypatch.setitem(sys.modules, 'rapidocr_onnxruntime',
                        SimpleNamespace(RapidOCR=lambda **kwargs: object()))
    monkeypatch.setattr(ocr, '_recognize', lambda *args: ('readable page', 0.9, []))
    monkeypatch.setattr(ocr, '_numeric_tables', lambda *args: None)


@pytest.mark.parametrize('rotation', [0, 90, 180, 270])
def test_large_full_page_rejected_before_raster_allocation(tmp_path, monkeypatch, fake_ocr, rotation):
    path = tmp_path / 'oversized.pdf'
    with fitz.open() as pdf:
        page = pdf.new_page(width=4000, height=4000)
        page.set_rotation(rotation)
        pdf.save(path)
    def forbidden(*args, **kwargs):
        pytest.fail('oversized page reached get_pixmap')
    monkeypatch.setattr(fitz.Page, 'get_pixmap', forbidden)
    with pytest.raises(ocr.OCRLimitExceeded, match='pixel limit') as error:
        ocr.ocr_pdf(path)
    assert error.value.partial is None


def test_completed_pages_retained_when_next_page_exceeds_limit(tmp_path, fake_ocr):
    path = tmp_path / 'mixed.pdf'
    with fitz.open() as pdf:
        pdf.new_page(width=50, height=50)
        pdf.new_page(width=4000, height=4000)
        pdf.save(path)
    with pytest.raises(ocr.OCRLimitExceeded, match='pixel limit') as error:
        ocr.ocr_pdf(path)
    assert error.value.partial.pages == [{'page': 1, 'text': 'readable page', 'confidence': 0.9}]


def test_small_selected_region_on_large_page_is_still_supported(tmp_path, fake_ocr):
    path = tmp_path / 'region.pdf'
    with fitz.open() as pdf:
        pdf.new_page(width=4000, height=4000)
        pdf.save(path)
    # Full page is over budget; selected region fits and contains a detected line.
    from unittest.mock import patch
    with patch.object(ocr, '_recognize', return_value=('line', .9, [{'text':'line','bbox':[0,0,15,15]}])):
        result = ocr.ocr_pdf(path, hybrid_regions={1:[[10,10,50,50]]})
    assert result.pages[0]['text'] == 'line'

def test_fractional_clip_uses_rounded_pixel_bounds(tmp_path, monkeypatch, fake_ocr):
    path = tmp_path / 'fractional-region.pdf'
    with fitz.open() as pdf:
        pdf.new_page(width=6000, height=6000)
        pdf.save(path)
    clip = [0.1, 0.1, 4000, 5000.2]
    assert fitz.Rect(clip).get_area() < 20_000_000
    def forbidden(*args, **kwargs):
        pytest.fail('rounded over-budget region reached get_pixmap')
    monkeypatch.setattr(fitz.Page, 'get_pixmap', forbidden)
    with pytest.raises(ocr.OCRLimitExceeded, match='pixel limit'):
        ocr.ocr_pdf(path, scale=1, hybrid_regions={1: [clip]})
