import pytest
from campusai.rag.citation_sections import source_section_path
from campusai.retrieval.hybrid import RetrievalResult

FACT = 'Người học phải hoàn thành khóa thực tập trước khi nộp hồ sơ.'

def result(body):
    return RetrievalResult('chunk','document',5,body,'text',1.,'fixture',
        {'heading_path':['Điều 4. Nghỉ học'], 'source_name':'rules.pdf'})

@pytest.mark.parametrize('heading', [
    'Trích Điều 27. Thực tập', 'Trích Điều 27.\nThực tập',
    'TRÍCH ĐIỀU 27. THỰC TẬP', 'Trich Dieu 27. Thuc tap',
    'Excerpt from Article 27. Internship',
])
def test_excerpt_heading_owns_its_quoted_claim(heading):
    body = heading+'\n1. '+FACT
    value = source_section_path(result(body),[{'text':FACT,'citation_ids':['chunk']}],FACT)
    assert '27.' in value and '4.' not in value
    assert not value.casefold().startswith(('trích','trich','excerpt'))

def test_later_excerpt_changes_the_governing_article():
    body = 'Trích Điều 8. Kế hoạch\n1. Lập kế hoạch năm học.\nTrích Điều 27. Thực tập\n1. '+FACT
    assert source_section_path(result(body),[],FACT) == 'Điều 27. Thực tập > 1.'

def test_quote_crossing_excerpt_articles_does_not_claim_one_owner():
    body = 'Trích Điều 8. Kế hoạch\n1. Lập kế hoạch năm học.\nTrích Điều 27. Thực tập\n1. '+FACT
    assert source_section_path(result(body),[],body) == ''

def test_inline_reference_in_prose_does_not_become_a_heading():
    body = 'Xem trích Điều 27. Thực tập trong phụ lục.\n1. '+FACT
    assert source_section_path(result(body),[],FACT).startswith('Điều 4.')

def test_a_contents_entry_does_not_create_an_excerpt_owner():
    body = 'Trích Điều 27. Thực tập ........ 25\n1. '+FACT
    assert source_section_path(result(body),[],FACT).startswith('Điều 4.')

def test_numbered_body_is_not_used_as_a_missing_article_title():
    body = 'Trích Điều 27.\n1. '+FACT
    assert source_section_path(result(body),[],FACT) == 'Điều 27. > 1.'

def test_adjacent_article_heading_is_not_used_as_a_missing_title():
    body = 'Trích Điều 8.\nTrích Điều 27. Thực tập\n1. '+FACT
    assert source_section_path(result(body),[],FACT) == 'Điều 27. Thực tập > 1.'

def test_blank_lines_between_article_and_title_keep_the_literal_title():
    body = 'Trích Điều 27.\n\nThực tập\n1. '+FACT
    assert source_section_path(result(body),[],FACT) == 'Điều 27. Thực tập > 1.'

def test_abbreviated_claim_fragments_identify_one_article_inside_a_broader_quote():
    body = 'Điều 4. Nghỉ học\n1. Đơn xin nghỉ được nộp tại Khoa.\nTrích Điều 27. Thực tập\n1. '+FACT
    claim = 'Người học phải hoàn thành...trước khi nộp hồ sơ.'
    assert source_section_path(result(body),[{'text':claim,'citation_ids':['chunk']}],body) == 'Điều 27. Thực tập > 1.'

def test_fragments_in_different_articles_do_not_establish_one_owner():
    body = 'Điều 4. Nghỉ học\n1. Đơn xin nghỉ được nộp tại Khoa.\nTrích Điều 27. Thực tập\n1. '+FACT
    claim = 'Đơn xin nghỉ được nộp tại Khoa...trước khi nộp hồ sơ.'
    assert source_section_path(result(body),[{'text':claim,'citation_ids':['chunk']}],body) == ''
