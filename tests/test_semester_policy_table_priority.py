import json
import pytest
from campusai.retrieval.table_links import semester_table_sources

def table(headers,rows):
    return dict(content=json.dumps(dict(headers=headers,rows=rows),ensure_ascii=False),metadata={})

TABLES={
    'course':table(['Mã môn','Tên học phần','Học kỳ'],[['XY123','Thiết kế hệ thống','HK1']]),
    'fees':table(['Học kỳ','Học phí'],[['HK1','300000']]),
    'procedure':table(['Học kỳ','Đăng ký môn học'],[['HK1','Nhà trường đăng ký cho sinh viên']]),
    'limits':table(['Học kỳ','Số tín chỉ tối đa'],[['HK1','16']]),
}

@pytest.mark.parametrize('question',[
    'Học kỳ đầu tiên có phải tự đăng ký môn học không?',
    'Hoc ky 1 co can tu dang ky mon hoc khong?',
    'Ai đăng ký môn học trong HK1?',
    'Must I register for courses in semester 1?',
])
def test_registration_policy_does_not_prioritize_unrelated_semester_tables(question):
    assert semester_table_sources(question,TABLES)==['procedure']

def test_source_policy_table_is_still_available_for_registration_rules():
    assert semester_table_sources('Học kỳ1 phải đăng ký học phần thế nào?',{'procedure':TABLES['procedure']})==['procedure']

def test_registration_credit_limit_can_use_a_source_limit_column():
    found=semester_table_sources('HK1 được đăng ký tối đa bao nhiêu tín chỉ?',TABLES)
    assert 'limits' in found and 'course' not in found and 'fees' not in found

@pytest.mark.parametrize('question',[
    'HK1 học những môn nào?', 'Phải đăng ký những môn nào trong học kỳ1?',
    'Which courses must I register for in semester 1?',
])
def test_actual_course_listing_keeps_semester_table_recall(question):
    assert 'course' in semester_table_sources(question,TABLES)

def test_table_metadata_cannot_supply_the_missing_registration_subject():
    value=table(['Học kỳ','Học phí'],[['HK1','300000']])
    value['metadata']['heading_path']=['Đăng ký học phần']
    assert not semester_table_sources('HK1 có phải tự đăng ký học phần không?',{'fees':value})
