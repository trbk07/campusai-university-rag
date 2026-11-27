"""Published policies must remain searchable without personal record data."""
import pytest

from campusai.retrieval.source_scope import unsupported_source_reason


POLICY = (
    'Điều 8. Lịch thi kết thúc học phần. Lịch thi được công bố ít nhất ba tuần '
    'trước ngày thi đầu tiên. Thay đổi lịch thi cần Trưởng phòng Đào tạo phê duyệt.\n'
    'Bảng xếp loại học lực theo điểm trung bình học kỳ: '
    'Giỏi từ 3,1 đến cận 3,7; Xuất sắc từ 3,7 đến 4,0.'
)

def records(text=POLICY, kind='regulation'):
    return {'rule':dict(chunk_id='rule',doc_id='example',page=2,content=text,
        content_type='text',metadata={'document_type':kind})}


@pytest.mark.parametrize('question', [
    'Lịch thi phải được công bố trước bao lâu và ai phê duyệt nếu thay đổi?',
    'Theo quy chế ai được phê duyệt thay đổi lịch thi?',
    'Lịch thi công bố ít nhất bao nhiêu tuần trước buổi thi đầu?',
    'Quy trình thay đổi lịch thi là gì?',
    'Ai có thẩm quyền đổi lịch thi đã công bố?',
])
def test_exam_schedule_publication_and_authority_are_policy_questions(question):
    assert unsupported_source_reason(question,records()) is None


@pytest.mark.parametrize('question', [
    'Điểm trung bình học kỳ thang 4 của mình là 3,4. Chỉ xét bảng xếp loại thì thuộc loại nào?',
    'GPA của tôi bằng 3.4 thì đã thuộc loại xuất sắc chưa?',
    'GPA của mình 3,4, đối chiếu bảng xếp loại học lực giúp mình.',
    'My GPA is 3.4. Which classification does that correspond to?',
])
def test_supplied_grade_application_does_not_require_a_personal_transcript(question):
    assert unsupported_source_reason(question,records()) is None


@pytest.mark.parametrize('question', [
    'Điểm thi cuối kỳ của tôi là bao nhiêu?',
    'Điểm trung bình của mình đang là bao nhiêu trên thang 4?',
    'My GPA is how much? My student number is 340.',
    'GPA của tôi là bao nhiêu, tôi đang được xếp loại gì?',
    'GPA của tôi chưa biết, mã sinh viên là 340; đối chiếu bảng xếp loại giúp tôi.',
])
def test_missing_personal_marks_still_require_a_grade_record(question):
    assert unsupported_source_reason(question,records())=='personal_grade_record_not_in_selected_sources'


@pytest.mark.parametrize('question', [
    'Lịch thi môn này của tôi cụ thể vào ngày giờ nào?',
    'Lịch thi được công bố ngày nào, cho tôi ngày và giờ thi thực tế?',
    'What is the exam date and time for my class?',
])
def test_policy_publication_text_does_not_invent_an_exam_appointment(question):
    assert unsupported_source_reason(question,records())=='exam_schedule_not_in_selected_sources'


def test_policy_intent_without_policy_source_still_fails_the_scope_gate():
    assert unsupported_source_reason('Lịch thi công bố trước bao lâu, ai phê duyệt?',
        records('Chương trình có ba tín chỉ tiếng Anh.'))=='exam_schedule_not_in_selected_sources'


def test_english_published_schedule_rules_are_retrievable():
    assert unsupported_source_reason('Who approves changes to the exam schedule?',
        records('Exam schedule changes require approval by the academic director.')) is None


def test_real_dated_calendar_is_still_eligible_for_appointment_retrieval():
    assert unsupported_source_reason('Lịch thi môn này vào ngày nào?',
        records('Lịch thi: ngày 18/09, bắt đầu 09:15.')) is None


def test_real_transcript_remains_eligible_for_personal_marks():
    assert unsupported_source_reason('GPA của tôi là bao nhiêu?',
        records('GPA: 3,4',kind='academic_transcript')) is None


def test_allowed_policy_goes_through_real_bm25_rather_than_a_direct_answer(tmp_path):
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.retrieval.hybrid import HybridRetriever
    BM25Index(list(records().values())).save(tmp_path/'example'/'bm25.json')
    result=HybridRetriever(tmp_path).search(
        'Lịch thi công bố trước bao lâu và ai phê duyệt thay đổi?', ['example'],mode='bm25')
    assert result and result[0].chunk_id=='rule'
    assert result[0].content==POLICY
