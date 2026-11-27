"""A quantitative source window must retain its matching numeric sentence."""
import pytest

from campusai.rag.source_windows import verbatim_window


@pytest.mark.parametrize('question,subject,rule,commentary', [
    ('How many years and credits does the integrated science course require?',
     'The integrated science pathway',
     'requires 3.7 years and 154 units.',
     'The integrated science course design explains how course science credits '
     'and years connect with integrated science course learning and design.'),
    ('Chương trình tích hợp khoa học thiết kế mấy năm, bao nhiêu tín chỉ?',
     'CTĐT tích hợp khoa học',
     'có thời gian thiết kế 3,7 năm và khối lượng 154 TC.',
     'Thiết kế chương trình tích hợp khoa học thể hiện các tín chỉ học phần '
     'khoa học trong chương trình tích hợp và kế hoạch học tập theo năm.'),
])
def test_numeric_rule_wins_over_more_repeated_query_vocabulary(question, subject, rule, commentary):
    text = ('Article 26. Programmes\n' + 'General programme information.\n' * 30
            + subject + '\n' + rule + '\n'
            + ('Academic progression and teaching methods are documented.\n' * 4)
            + commentary + '\n' + commentary)
    window = verbatim_window(text, question, 270)
    assert subject in window and rule in window
    assert window in text and len(window) <= 270
