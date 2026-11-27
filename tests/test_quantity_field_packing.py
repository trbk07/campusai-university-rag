"""Keep complete source fields, including values contradicting a hypothesis."""
from dataclasses import fields
import json
from pathlib import Path
import pytest
from campusai.rag.grounding import build_context
from campusai.rag.citation_handles import evidence_handles
from campusai.rag.source_windows import verbatim_window
from campusai.retrieval.hybrid import RetrievalResult


FROZEN = Path(__file__).resolve().parents[1] / 'evaluation/results/goal95-20261120/quantity-field-packing/frozen-inputs.json'


@pytest.mark.parametrize('case,required', [
    ('H19', ('Thời điểm hoàn thành không quá 05 năm', 'vô\nthời hạn')),
    ('H27', ('5,5 điểm trở lên', 'D: từ 4,0 đến 5,4')),
])
def test_original_retrieved_fields_survive_real_balanced_packing(case,required):
    row=next(r for r in json.loads(FROZEN.read_text(encoding='utf8'))['records'] if r['case_id']==case)
    accepted={f.name for f in fields(RetrievalResult)}
    results=[RetrievalResult(**{k:v for k,v in r.items() if k in accepted}) for r in row['retrieved']]
    before=[r.to_dict() for r in results]
    context=build_context(results,8000,question=row['question'],balanced=True,evidence_ids=evidence_handles(results))
    assert all(s in context for s in required)
    assert len(context)<=8000 and context.count('[EVIDENCE]')==len(results)
    assert [r.to_dict() for r in results]==before


@pytest.mark.parametrize('unit,query_unit', [('years','years'),('months','months'),('weeks','weeks'),('năm','năm'),('tháng','tháng'),('tuần','tuần')])
def test_a_wrong_duration_hypothesis_does_not_hide_the_actual_bound_or_other_conditions(unit,query_unit):
    rule=(f'3. Conditions for recognition / Điều kiện công nhận:\n'
          f'a) Results must meet the learning outcomes.\n'
          f'b) Grade must meet the published minimum.\n'
          f'c) Completion must be within 13 {unit}.\n'
          'Exception: Withdrawn credits are never recognized.\n')
    text=('Recognition of results and administrative procedures are discussed.\n'*14+'\n'+rule+
          '4. Other procedures.\n'+'Recognition of results follows administrative procedures.\n'*15)
    excerpt=verbatim_window(text,f'Recognition of results: is the limit7 {query_unit}?',450)
    assert rule.strip() in excerpt and excerpt in text and len(excerpt)<=450


def test_every_competing_duration_condition_is_kept_without_selecting_the_question_value():
    rule=('1. Previous results are valid for 9 years.\n'
          '2. Results from an interrupted programme are valid for 3 years.\n')
    text='Recognition of previous results and validity.\n'*15+'\n'+rule+'\n'+'Recognition procedures.\n'*15
    excerpt=verbatim_window(text,'Are previous results valid for 9 years?',230)
    assert rule.strip() in excerpt and excerpt in text


@pytest.mark.parametrize('query', [
    'Học phần chỉ cần 4,1 điểm là đạt và được tích lũy đúng không?',
    'Does a course pass with only 4.1 points and earn credits?',
])
def test_passing_policy_keeps_the_whole_literal_mapping_category(query):
    mapping=('a) Loại đạt có phân mức / Passing graded courses:\n'
             'A: từ 8,8 đến 10,0;\nB: từ 7,4 đến 8,7;\nC: từ 5,9 đến 7,3;\nD: từ 4,2 đến 5,8;\n')
    text='Điểm học phần được xét đạt theo thang điểm và điểm chữ.\n'*16+'\n'+mapping+'\n'+'b) Other categories.\n'+'Điểm học phần và điểm chữ.\n'*20
    excerpt=verbatim_window(text,query,300)
    assert mapping.strip() in excerpt and excerpt in text and len(excerpt)<=300


def test_explicit_article_locator_outranks_quantity_fields_in_another_article():
    first='Article 7. Recognition procedures\n'+'Administrative recognition procedures are published.\n'*10
    second='Article 8. Duration\nResults are valid for 13 years.\n'
    excerpt=verbatim_window(first+second,'What recognition procedures does article 7 set, is it13 years?',220)
    assert 'Article 8' not in excerpt and '13 years' not in excerpt and excerpt in first


def test_a_grade_row_without_any_printed_grade_field_is_not_promoted_over_other_text():
    text='Article 5. Equipment\nA: from 3.2 to 4.1;\nB: from 4.2 to 6.1;\n'+'Equipment reporting.\n'*30
    excerpt=verbatim_window(text,'What does article 5 say about pass marks in points?',140)
    assert excerpt in text and len(excerpt)<=140


def test_oversized_quantity_rule_cannot_expand_the_context_budget():
    rule='1. Recognition conditions:\n'+'a) Complete every stated condition.\n'*100+'c) Results must be within 13 years.\n'
    row=RetrievalResult('rule','one',3,rule,'text',1.,'fixture',{'source_name':'one.pdf'})
    context=build_context([row],500,question='Is recognition limited to7 years?',balanced=True)
    assert len(context)<=500 and rule not in context


def test_a_grade_heading_in_another_article_cannot_label_equipment_ranges():
    from campusai.rag.quantity_fields import requested_quantity_anchors
    text='Article 4. Grade scale\nThe grade scale is published.\nArticle 5. Equipment\nA: from 3.2 to 4.1;\nB: from 4.2 to 6.1;\n'
    assert not requested_quantity_anchors(text,'Can a course pass with 4 points?')


def test_a_number_inside_a_course_identifier_is_not_a_duration_field():
    from campusai.rag.quantity_fields import requested_quantity_anchors
    assert not requested_quantity_anchors('1. Inventory\nCourse AB13 years are archived by the registrar.',
                                          'Are previous results valid for 7 years?')


def test_a_number_in_a_pdf_filename_is_not_a_supplied_duration():
    from campusai.rag.quantity_fields import requested_quantity_anchors
    assert not requested_quantity_anchors('1. Prior results are valid for 13 years.',
                                          'Summarize recognition in retention-7years.pdf.')


def test_a_selected_duration_field_does_not_borrow_budget_from_another_document(monkeypatch):
    rule='1. Recognition conditions\na) Results meet outcomes.\nb) Results are valid for 13 years.\n'
    target='Recognition procedures.\n'*35+'\n'+rule+'\n2. Administrative records.\n'
    filler='Administrative arrangements and reporting are documented.\n'*25
    rows=[RetrievalResult(str(i),doc,i,body,'text',1.,'fixture',{'source_name':doc+'.pdf'})
          for i,doc,body in [(1,'one',target),(2,'one',filler),(3,'two',filler),(4,'two',filler)]]
    query='Recognition of previous results: is it limited to7 years?'
    actual=build_context(rows,3000,question=query,balanced=True)
    assert rule.strip() in actual and len(actual)<=3000
    with monkeypatch.context() as patch:
        patch.setattr('campusai.rag.quantity_fields.requested_quantity_anchors',lambda *_:())
        previous=build_context(rows,3000,question=query,balanced=True)
    owned=lambda context:[block for block in context.split('[EVIDENCE]') if 'doc_id=two\n' in block]
    assert owned(actual)==owned(previous)


def test_supplied_duration_is_not_the_requested_warning_field():
    from campusai.rag.quantity_fields import requested_quantity_anchors
    assert not requested_quantity_anchors('1. Completion must occur within 13 years.',
        'I have studied for 7 years. Does the academic warning apply?')


def test_overall_average_is_not_a_course_passing_range_request():
    from campusai.rag.quantity_fields import requested_quantity_anchors
    assert not requested_quantity_anchors('1. Grade scale:\nA: from 8.8 to 10.0;\nD: from 4.2 to 5.8;',
        'Điểm trung bình là 1,3, có nhiều học phần không đạt. Có bị cảnh báo học tập không?')


@pytest.mark.parametrize('source', [
    '1. Thông báo tuyển sinh được công bố ít nhất 45 ngày trước hạn nộp hồ sơ.',
    '2. Công nhận tốt nghiệp thạc sĩ trong 02 tháng kể từ ngày bảo vệ luận văn.',
])
def test_recognition_result_age_does_not_promote_admission_or_graduation_deadlines(source):
    from campusai.rag.quantity_fields import requested_quantity_anchors
    assert not requested_quantity_anchors(source,
        'Về tuổi kết quả khi công nhận học phần cũ ở hệ thạc sĩ: giới hạn7 năm đúng không?')


def test_study_minimum_does_not_promote_post_dropout_graduation_remediation():
    from campusai.rag.quantity_fields import requested_quantity_anchors
    assert not requested_quantity_anchors('4. Sinh viên chưa đủ điều kiện tốt nghiệp được hoàn thiện ngoại ngữ trong thời hạn 03 năm.',
        'Chương trình chính quy là 4 năm. Hệ vừa làm vừa học kéo dài 4,2 năm đã đủ thời gian tối thiểu chưa?')


def test_a_literal_calendar_date_is_not_an_age_limit_for_recognition():
    from campusai.rag.quantity_fields import requested_quantity_anchors
    assert not requested_quantity_anchors('1. Công nhận học phần cũ theo quy định ký ngày 30 tháng 12 năm 2019.',
        'Công nhận học phần cũ có giới hạn7 năm không?')


@pytest.mark.parametrize('question', [
    'Công nhận học phần cũ có giới hạn7 năm không?',
    'cong nhan hoc phan cu co gioi han7 nam khong?',
])
def test_source_duration_can_use_another_unit_without_adopting_the_user_value(question):
    from campusai.rag.quantity_fields import requested_quantity_anchors
    source='3. Công nhận học phần cũ:\na) Phải đáp ứng chuẩn đầu ra.\nb) Hoàn thành trong 13 tháng.\n'
    assert requested_quantity_anchors(source,question)==(source.strip(),)


@pytest.mark.parametrize('source', [
    '6. Thời gian tối đa cho chương trình thứ hai theo quy định chương trình thứ nhất. Đăng ký muộn nhất 02 năm trước khi tốt nghiệp.',
    '2. Quy trình xét tốt nghiệp cho hệ vừa làm vừa học. Thời gian lưu hồ sơ là 03 năm.',
])
def test_generic_study_mode_and_time_words_cannot_identify_a_different_duration_field(source):
    from campusai.rag.quantity_fields import requested_quantity_anchors
    assert not requested_quantity_anchors(source,
        'Chương trình chính quy là 4 năm. Với cùng chương trình, hệ vừa làm vừa học kéo dài 4,2 năm đủ thời gian tối thiểu chưa?')
