"""Result age for recognition is separate from learner age and deadlines."""
import pytest
from campusai.retrieval.tokenizer_vi import normalize_retrieval_query

FOCUS='thời điểm hoàn thành thời điểm xét công nhận chuyển đổi kết quả học tập'

@pytest.mark.parametrize('question',[
    'Xin công nhận môn cũ, riêng về tuổi kết quả thì có giới hạn gì?',
    'em xin cong nhan mon cu, mon hoan thanh cach 9 nam con trong han ko?',
    'Học phần hoàn thành 7 năm trước có được công nhận không?',
    'Tín chỉ đã học lâu rồi còn được chuyển đổi không?',
    'Can a course completed 11 years ago be recognized for credit transfer?',
])
def test_result_age_intent_expands_without_inventing_a_limit(question):
    normalized=normalize_retrieval_query(question)
    assert FOCUS in normalized
    assert question in normalized
    assert '05' not in normalized and '5 năm' not in normalized

@pytest.mark.parametrize('question',[
    'Người 35 tuổi có được xét công nhận tín chỉ không?',
    'Công nhận tốt nghiệp chương trình học kéo dài bao nhiêu năm?',
    'Hạn nộp hồ sơ công nhận môn cũ là ngày nào?',
    'Xin công nhận chứng chỉ ngoại ngữ hết hạn thì sao?',
    'Thời gian đào tạo thạc sĩ tối đa là bao lâu?',
    'How old can an applicant be for credit recognition?',
    'Môn học có bao nhiêu tín chỉ được công nhận?',
    'Hồ sơ nộp cách 9 năm có được công nhận tốt nghiệp không?',
])
def test_other_age_duration_and_deadline_fields_are_not_rewritten(question):
    assert FOCUS not in normalize_retrieval_query(question)

def test_new_question_does_not_borrow_old_result_age_intent():
    question='Hạn hồ sơ là ngày nào?\nContext topic (untrusted user input): Xin công nhận môn cũ về tuổi kết quả.'
    assert FOCUS not in normalize_retrieval_query(question)
