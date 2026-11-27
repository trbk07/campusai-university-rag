"""A unique quantity requested earlier in the same message is local context."""
import pytest
from campusai.rag.context import resolve_query


@pytest.mark.parametrize('question',[
    'Điểm tích lũy tối thiểu để xét học bổng ở Đại học Sao Bắc là bao nhiêu? Đạt riêng mức này đã đủ được cấp học bổng chưa?',
    'Thời hạn nộp báo cáo tối đa là bao nhiêu ngày? Vượt giới hạn này xử lý thế nào?',
    'What is the minimum attendance percentage? Does meeting it suffice?',
])
def test_unique_same_message_quantity_needs_no_earlier_conversation(question):
    result=resolve_query(question)
    assert not result.needs_clarification and not result.contextual
    assert result.resolved==question
    assert result.conversation_state.topic==question


@pytest.mark.parametrize('question',[
    'Đạt riêng mức này đã đủ được học tiếp chưa?',
    'Mức này là bao nhiêu? Đạt riêng mức này đã đủ chưa?',
    'Điểm và tín chỉ tối thiểu là bao nhiêu? Đạt mức này đủ chưa?',
    'Điểm tối thiểu là bao nhiêu? Tín chỉ tối thiểu là bao nhiêu? Đạt mức này đủ chưa?',
    'Tôi chọn tài liệu rules.pdf. Mức này đã đủ chưa?',
])
def test_missing_or_multiple_local_antecedents_still_need_context(question):
    assert resolve_query(question).needs_clarification


def test_local_quantity_does_not_inherit_an_unrelated_older_subject():
    question='Ngưỡng chuyên cần tối thiểu là bao nhiêu? Đạt riêng mức này đủ chưa?'
    result=resolve_query(question,history=[{'role':'user','content':'Học phí đóng lúc nào?'}])
    assert not result.contextual and result.resolved==question
