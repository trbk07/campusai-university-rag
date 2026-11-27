"""Completed workload facts do not ask for grade-dependent enrolment rules."""
import pytest
from campusai.retrieval.source_scope import unsupported_source_reason


RULE = ('Cảnh báo học tập / academic warning: xét số tín chỉ không đạt và điểm trung bình học kỳ. '
        'Xếp loại / classification theo GPA. Học bổng / scholarship xét GPA. '
        'Điều kiện tốt nghiệp / graduation theo điểm trung bình tích lũy.')


def records(text=RULE):
    return {'rule': dict(chunk_id='rule', doc_id='fictional', page=3, content=text,
                         content_type='text', metadata={'document_type': 'regulation'})}


@pytest.mark.parametrize('question', [
    'Không đạt 9 trong 28 tín chỉ đã đăng ký, điểm trung bình học kỳ là 1,4. Đủ để cảnh báo học tập chưa?',
    'Không đạt9 trong28 tín chỉ đã đăng ký nhưng điểm trung bình học kỳ là1,4. Chỉ các dữ kiện này đủ để cảnh báo học tập chưa?',
    'GPA 1,4; đã đăng ký 28 tín chỉ, trượt 9. Có bị cảnh báo học tập không?',
    'GPA 1,4, 28TC đã đăng kí. Có bị cảnh báo học vụ không?',
    'GPA 1,4, 28 credits đã đăng ký. Có bị academic warning không?',
    'GPA 3,2, đã đăng ký 28 tín chỉ. Được xếp loại gì?',
    'GPA 3,2, 28 tín chỉ đã đăng ký. Có được học bổng không?',
    'GPA 3,2, 28 tín chỉ đã đăng ký. Đủ điều kiện tốt nghiệp chưa?',
    'GPA 1.4; completed registration for 28 credits. Is an academic warning applicable?',
    'GPA 3.2; registration for 28 credits was completed. What classification applies?',
    'GPA 3.2; registration of 28 credits has been completed. Is a scholarship possible?',
])
def test_completed_numeric_workload_is_input_to_a_separate_requested_policy(question):
    assert unsupported_source_reason(question, records()) is None


@pytest.mark.parametrize('question', [
    'GPA 1,4 đăng ký 28 tín chỉ được không?',
    'GPA 1,4 dự định đăng ký 28 tín chỉ. Có bị cảnh báo học tập không?',
    'GPA 1,4 đã đăng ký. Có bị cảnh báo học tập không nếu chỉ học 28 tín chỉ?',
    'GPA 1,4, 28 tín chỉ đã đăng ký. Có được đăng ký thêm 4 tín chỉ không?',
    'GPA 1,4, đã đăng ký 28 tín chỉ. Đăng ký như vậy có hợp lệ không?',
    'GPA 1,4, 28 tín chỉ đã đăng ký có được chấp nhận không?',
    'GPA 1,4, 28 tín chỉ đã đăng ký. Việc đó hợp lệ không nếu có cảnh báo học tập?',
    'GPA 1,4, 28 tín chỉ đã đăng ký. Có bị cảnh báo học tập và có được đăng ký thêm không?',
    'GPA 1,4, đã đăng ký 28 tín chỉ. Giới hạn đăng ký tối đa bao nhiêu tín chỉ?',
    'GPA 1.4; completed registration for 28 credits. Is this allowed?',
    'GPA 1.4; completed registration for 28 credits. Is it a valid registration?',
    'GPA 1.4, registration for 28 credits is planned. Is an academic warning applicable?',
])
def test_registration_permissions_or_unassigned_facts_still_need_local_relation(question):
    assert unsupported_source_reason(question, records()) == 'grade_registration_rule_not_in_selected_sources'


@pytest.mark.parametrize('question', [
    'GPA 1,4, 28 tín chỉ đã đăng ký. Có bị cảnh báo học tập không?',
    'GPA 1,4, đã đăng ký 28 tín chỉ. Có bị cảnh báo học vụ không?',
    'GPA 1.4; completed registration for 28 credits. Is an academic warning applicable?',
])
def test_background_registration_cannot_supply_the_missing_requested_warning_rule(question):
    assert unsupported_source_reason(question, records('GPA dùng để xếp loại học lực.')) == 'academic_subject_not_in_selected_sources'


def test_real_grade_registration_rule_remains_searchable():
    assert unsupported_source_reason('GPA 1,4 đăng ký 28 tín chỉ được không?',
        records('Người học có GPA thấp được đăng ký số tín chỉ theo quyết định của cố vấn.')) is None


def test_separate_chunks_do_not_invent_a_grade_registration_relationship():
    data = records('GPA dùng để xếp loại học lực.')
    data['other'] = {**data['rule'], 'content': 'Đăng ký tín chỉ theo kế hoạch đào tạo.'}
    assert unsupported_source_reason('GPA 1,4 đăng ký 28 tín chỉ được không?', data) == 'grade_registration_rule_not_in_selected_sources'


def test_grade_graduation_relationship_is_still_checked_after_background_registration():
    assert unsupported_source_reason('GPA 1,4, 28 tín chỉ đã đăng ký. Đủ điều kiện tốt nghiệp chưa?',
        records('GPA dùng để xếp loại. Người học phải hoàn thành thực tập để tốt nghiệp.')) == 'graduation_grade_rule_not_in_selected_sources'
