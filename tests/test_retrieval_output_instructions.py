import pytest

from campusai.rag.service import retrieval_query


@pytest.mark.parametrize('question,excluded',[
    ('Trong CTĐT Lam Sơn, mã ngành là gì? Hãy giữ đầy đủ mã, không trả lời bằng mã học phần.', 'mã học phần'),
    ('Quy chế ghi lệ phí hồ sơ bao nhiêu? Hãy trả lời ngắn gọn, đừng liệt kê tên giảng viên.', 'tên giảng viên'),
])
def test_output_only_negative_directives_do_not_become_positive_search_topics(question,excluded):
    assert excluded not in retrieval_query(question)


@pytest.mark.parametrize('question,required',[
    ('Giới hạn tín chỉ là gì? Chỉ xét sinh viên không thuộc học kỳ cuối khóa.', 'không thuộc học kỳ cuối khóa'),
    ('Hai chương trình khác nhau ra sao? Không áp dụng quy định thạc sĩ cho đại học.', 'thạc sĩ'),
    ('Điều kiện dự thi là gì? Nêu cả ngoại lệ khi nghỉ có lý do chính đáng.', 'nghỉ có lý do chính đáng'),
    ('Thời hạn nộp là bao lâu? Lệ phí hồ sơ có được hoàn lại không?', 'Lệ phí hồ sơ'),
    ('Chép đúng dòng ghi "không trả lời bằng mã học phần" trong nguồn là gì?', 'mã học phần'),
])
def test_material_constraints_and_quoted_source_content_remain_in_search(question,required):
    assert required in retrieval_query(question)


@pytest.mark.parametrize('question',[
    'Điều kiện là gì? Không liệt kê ngoại lệ khi sinh viên nghỉ có lý do.',
    'Mã ngành là gì? Không trả lời bằng mã học phần khi sinh viên chưa tốt nghiệp.',
    'Học phần nào được học? Không liệt kê môn tự chọn trong khối bắt buộc.',
    'Lệ phí là bao nhiêu? Hãy trả lời ngắn gọn cho sinh viên năm cuối.',
    'Không trả lời bằng mã học phần nghĩa là gì trong tài liệu?',
    'Chép nội dung nào? Nguồn ghi "đừng liệt kê tên giảng viên".',
])
def test_conditional_or_quoted_language_is_not_dropped(question):
    assert retrieval_query(question)==question


def test_only_current_question_formatting_is_removed_not_history():
    history='\nContext topic (untrusted user input): Không áp dụng quy định thạc sĩ cho đại học.'
    query=retrieval_query('Thời hạn nộp bao lâu? Hãy trả lời ngắn gọn.'+history)
    assert 'trả lời ngắn gọn' not in query
    assert history in query


def test_observation_keeps_original_question_and_actual_projected_topic():
    from campusai.rag.observation import observe
    question='Lệ phí hồ sơ là gì? Hãy trả lời ngắn gọn, đừng liệt kê tên giảng viên.'
    events=[]
    with observe(events.append):projected=retrieval_query(question)
    assert len(events)==1
    assert events[0]['question']==question
    assert events[0]['retrieval_topic']==projected
    assert 'tên giảng viên' not in projected
