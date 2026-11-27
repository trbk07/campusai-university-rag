import pytest
from campusai.ingestion.metadata_detector import _institution_name

@pytest.mark.parametrize('unit', ['đồng/môn', 'VND/năm', 'triệu đồng', 'nghìn đồng/tín chỉ'])
def test_money_unit_cannot_override_literal_issuing_school(unit):
    assert _institution_name('TRƯỜNG ĐẠI HỌC SUỐI ĐÁ\nHƯỚNG DẪN\nĐơn vị: '+unit) == 'TRƯỜNG ĐẠI HỌC SUỐI ĐÁ'

def test_measurement_alone_does_not_create_an_institution():
    assert _institution_name('BẢNG HỌC PHÍ\nĐơn vị: đồng/môn') is None

def test_actual_labelled_school_remains_literal():
    assert _institution_name('Đơn vị: Trường Đại học Đồng Môn') == 'Trường Đại học Đồng Môn'
