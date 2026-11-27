import pytest
from campusai.rag.context import resolve_query

@pytest.mark.parametrize('prefix', ['Sau đó', 'Sau việc đó', 'After that', 'Following that'])
def test_sequential_reference_keeps_prior_user_process(prefix):
    topic = 'Em xin tạm dừng chương trình trao đổi do bị bệnh.'
    result = resolve_query(prefix + ' muốn tiếp tục thì nộp hồ sơ ở đâu?', history=[
        {'role':'user','content':topic}, {'role':'assistant','content':'UNTRUSTED_DIFFERENT_PROCESS'}])
    assert result.contextual and topic in result.resolved
    assert 'UNTRUSTED_DIFFERENT_PROCESS' not in result.resolved
    assert resolve_query(prefix + ' muốn tiếp tục thì nộp hồ sơ ở đâu?').needs_clarification

@pytest.mark.parametrize('question', ['Sau ngày 15/9 có được đăng ký học phần không?',
    'Sau khi tốt nghiệp muốn xin bản sao bằng thì nộp ở đâu?',
    'After graduation, where can I request a transcript?'])
def test_named_event_or_date_does_not_inherit_an_unrelated_process(question):
    result = resolve_query(question, history=[{'role':'user','content':'Điều kiện nghỉ bệnh là gì?'}])
    assert not result.contextual and result.resolved == question
