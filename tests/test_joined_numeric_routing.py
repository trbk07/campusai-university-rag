"""Joined ordinary quantities must not become fabricated course identifiers."""
import pytest
from campusai.retrieval.routing import detected_codes,detected_course_codes,choose_route


@pytest.mark.parametrize('question',[
    'Theo điểm thang10, ngưỡng đạt là gì?',
    'Theo điểm thang100 thì sao?',
    'Không đạt22 trong40 tín chỉ thì tỷ lệ thế nào?',
    'trong24 tín chỉ có bao nhiêu môn?',
    'Từ35 đến70 tín chỉ xếp năm mấy?',
    'from30 credits to60 credits is how much?',
    'under20 credits and over40 credits',
    'There are minimum12 and maximum30 credits.',
    'A score10 and grade5 need explanation.',
    'Năm2027 có áp dụng không?',
    'Nam2028 có áp dụng không?',
    'Tu35 đến70 tín chỉ xếp năm mấy?',
    'Có bao nhiêu học phần trong40 tín chỉ?',
])
def test_ordinary_joined_numeric_words_keep_semantic_retrieval(question):
    assert detected_codes(question)==()
    assert detected_course_codes(question)==()
    assert choose_route(question)=='hybrid_rrf'


@pytest.mark.parametrize('question,expected',[
    ('MATH101 có bao nhiêu tín chỉ?',('MATH101',)),
    ('math101 có bao nhiêu tín chỉ?',('MATH101',)),
    ('ZX987654 có bao nhiêu tín chỉ?',('ZX987654',)),
    ('THANG10 có bao nhiêu tín chỉ?',('THANG10',)),
    ('Mã học phần thang10 có bao nhiêu tín chỉ?',('THANG10',)),
    ('Học phần trong40 có bao nhiêu tín chỉ?',('TRONG40',)),
    ('Mã học phần trong40 tín chỉ là4,đúng không?',('TRONG40',)),
    ('Mã môn from30 có mấy tín chỉ?',('FROM30',)),
    ('Course code grade10 has how many credits?',('GRADE10',)),
    ('Module code minimum12 has how many credits?',('MINIMUM12',)),
    ('Trong-40 có bao nhiêu tín chỉ?',('TRONG-40',)),
    ('from_30 có bao nhiêu tín chỉ?',('FROM_30',)),
    ('BTH012 và ZX998877 có mấy tín?',('BTH012','ZX998877')),
    ('it101 có mấy tín chỉ?',('IT101',)),
    ('co101 có mấy tín chỉ?',('CO101',)),
    ('tu35 có mấy tín chỉ?',('TU35',)),
    ('da101 có mấy tín chỉ?',('DA101',)),
    ('la101 có mấy tín chỉ?',('LA101',)),
    ('to60 has how many credits?',('TO60',)),
])
def test_actual_identifiers_and_explicit_code_designations_remain_exact(question,expected):
    assert detected_codes(question)==expected
    assert detected_course_codes(question)==expected
    assert choose_route(question)=='exact_code'


def test_mixed_quantity_and_real_course_only_routes_on_the_real_identifier():
    question='Điểm thang10 của môn MATH101 được tính từ20% quá trình ra sao?'
    assert detected_codes(question)==('MATH101',)
    assert choose_route(question)=='exact_code'


def test_explicit_code_cue_must_belong_to_the_adjacent_token():
    assert detected_codes('Mã học phần MATH101, điểm tính thang10 thế nào?')==('MATH101',)


def test_filters_and_empty_queries_keep_their_routes():
    assert choose_route('điểm thang10',filters={'page':2})=='filtered_hybrid_rrf'
    assert choose_route('')=='abstain'


def test_program_and_semester_labels_keep_existing_non_course_contract():
    assert detected_codes('HK12 CTDT24 QH2025')==('HK12','CTDT24','QH2025')
    assert detected_course_codes('HK12 CTDT24 QH2025')==()
