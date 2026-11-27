import pytest

from campusai.rag.context import resolve_query


@pytest.mark.parametrize('question',[
    'Chương trình Lam Sơn ghi trình độ đào tạo và loại bằng tốt nghiệp như thế nào? Phân biệt hai mục này với tên chương trình.',
    'Quy chế của trường nêu thời hạn nộp và lệ phí hồ sơ là gì? Giải thích hai mục này riêng biệt.',
    'Thông báo tuyển sinh ghi địa chỉ nhận và email liên hệ như thế nào? Chép hai mục này để tôi đối chiếu.',
])
def test_named_coordinated_fields_anchor_the_local_pair(question):
    assert not resolve_query(question).needs_clarification


@pytest.mark.parametrize('question',[
    'Quy chế ghi nội dung gì? Phân biệt hai mục này.',
    'Thông báo ghi nội dung này và thông tin kia như thế nào? Giải thích hai mục này.',
    'Thông báo ghi thời hạn nộp và lệ phí hồ sơ và địa chỉ nhận như thế nào? Giải thích hai mục này.',
    'Thông báo ghi lệ phí hồ sơ và lệ phí hồ sơ như thế nào? Giải thích hai mục này.',
    'Thông báo ghi thời hạn nộp và lệ phí hồ sơ như thế nào? Giải thích ba mục này.',
    'Hai mục này khác nhau thế nào?',
])
def test_missing_ambiguous_or_miscounted_pairs_still_need_context(question):
    assert resolve_query(question).needs_clarification
