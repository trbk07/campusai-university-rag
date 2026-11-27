"""Packing must retain requested literal mappings and governing conditions."""
import pytest
from decimal import Decimal

from campusai.rag.grounding import build_context
from campusai.rag.source_windows import verbatim_window,requested_negative_condition
from campusai.retrieval.hybrid import RetrievalResult


def row(doc,index,body):
    return RetrievalResult(f'{doc}-{index}',doc,index,body,'text',1.,'fixture',
        {'source_name':doc+'.pdf','page_range':[index,index]})


def test_letter_conversion_keeps_the_literal_matching_range_despite_repeated_noise():
    mapping='A: từ 8,7 đến 10,0;\nB: từ 7,3 đến 8,6;\nC: từ 5,8 đến 7,2;\nD: từ 4,2 đến 5,7;'
    noise='Điểm học phần được tính và đối chiếu điểm chữ của học phần trong bảng quy đổi.\n'
    text=noise*9+'a) Loại đạt có phân mức:\n'+mapping+'\nb) Loại khác:\n'+noise*12
    excerpt=verbatim_window(text,'Điểm học phần 7,8 được xếp điểm chữ gì?',260)
    assert 'B: từ 7,3 đến 8,6;' in excerpt and excerpt in text and len(excerpt)<=260


def test_every_matching_literal_alternative_is_kept_when_its_span_fits():
    text=('Unrelated grade discussion.\n'*25+'B: from 7.3 to 8.6;\nC: from 7.3 to 8.6;\n'
          +'Letter grade score conversion is discussed.\n'*20)
    excerpt=verbatim_window(text,'Convert score 7.8 to letter grade.',200)
    assert 'B: from 7.3 to 8.6;' in excerpt and 'C: from 7.3 to 8.6;' in excerpt
    assert excerpt in text


def test_explicit_article_locator_retains_priority_over_unrelated_grade_mapping():
    text='Article 41. Assessment\n'+('Assessment process and reporting.\n'*20)+'Article 42. Grades\nB: from 7.3 to 8.6;'
    excerpt=verbatim_window(text,'What does article 41 say about converting score 7.8 to letter grade?',220)
    assert 'B: from 7.3 to 8.6;' not in excerpt and excerpt in text


def test_typed_course_score_is_not_confused_with_a_digit_in_a_source_name():
    from campusai.rag.grade_ranges import score_input
    question='Điểm học phần 7,8 được xếp điểm chữ gì tại Trường Sư phạm Sao Bắc 4 theo PDF năm 2035?'
    assert score_input(question)==Decimal('7.8')
    text='Grade discussion.\n'*25+'B: từ 7,3 đến 8,6;\n'+'Điểm chữ học phần được đối chiếu và quy đổi.\n'*15
    excerpt=verbatim_window(text,question,230)
    assert 'B: từ 7,3 đến 8,6;' in excerpt and excerpt in text


def test_two_explicit_course_scores_remain_ambiguous():
    from campusai.rag.grade_ranges import score_input
    assert score_input('Điểm học phần 7,8 và điểm môn học 6,4 quy đổi thành điểm chữ gì?') is None


@pytest.mark.parametrize('question,first,last',[
    ('So sánh lịch học hai nguồn: số kỳ chính có giống nhau không và trường hợp nào không tổ chức kỳ phụ?',
     'Một năm có hai hoặc ba kỳ chính.\n',
     'Trường hợp có ba kỳ chính: Không tổ chức kỳ phụ.\n'),
    ('Compare the annual calendars: how many main terms, and under what conditions does it not offer a supplementary term?',
     'An academic year has two or three main terms.\n',
     'When there are three main terms, it does not offer a supplementary term.\n'),
])
def test_requested_negative_condition_retains_full_governing_chunk_inside_owner_budget(question,first,last,monkeypatch):
    target=first+('Administrative arrangements and academic planning.\n'*34)+last
    filler='General conditions and unrelated academic procedures.\n'*35
    rows=[row('north',i,target if i==1 else filler) for i in range(1,5)]
    rows += [row('west',i,filler) for i in range(1,5)]
    before=[(r.doc_id,r.chunk_id,r.content) for r in rows]
    context=build_context(rows,7000,question=question,balanced=True,synthesis=True)
    assert target.strip() in context and len(context)<=7000
    assert context.count('[EVIDENCE]')==8 and 'doc_id=west' in context
    assert [(r.doc_id,r.chunk_id,r.content) for r in rows]==before
    with monkeypatch.context() as patch:
        patch.setattr('campusai.rag.source_windows.requested_negative_condition',lambda *_:False)
        previous=build_context(rows,7000,question=question,balanced=True,synthesis=True)
    west=lambda value:[block for block in value.split('[EVIDENCE]') if 'doc_id=west\n' in block]
    assert west(context)==west(previous)  # No capacity is borrowed from this owner.


def test_condition_focus_does_not_expand_budget_when_the_full_rule_cannot_fit():
    target='A year has two or three terms.\n'+'General planning details.\n'*200+'No supplementary term is offered.\n'
    rows=[row('one',1,target),row('two',1,'Other source.\n'*80)]
    context=build_context(rows,1200,question='Under what conditions does it say no supplementary term is offered?',balanced=True)
    assert len(context)<=1200 and target not in context


def test_condition_packing_requires_the_complete_literal_outcome_not_a_cross_sentence_join():
    q='Under what conditions does it not offer a supplementary term?'
    assert requested_negative_condition('When there are three terms, it does not offer a supplementary term.',q)
    assert not requested_negative_condition('This office does not offer. A supplementary term may be discussed.',q)
    assert not requested_negative_condition('This office does not offer a main term.',q)


def test_condition_focus_preserves_a_reserved_table_from_another_owner():
    target='Một năm có hai hoặc ba kỳ chính.\n'+'Quy trình quản lý và kế hoạch.\n'*30+'Có ba kỳ chính: Không tổ chức kỳ phụ.\n'
    table=RetrievalResult('table','other',3,'{"headers":["Item","Value"],"rows":[["Capacity","143"]]}',
        'table',1.,'fixture',{'source_name':'other.pdf','page_range':[3,3]})
    context=build_context([row('one',1,target),row('one',2,'Thông tin chung.\n'*70),table],2400,
        question='Trường hợp nào không tổ chức kỳ phụ?',balanced=True)
    assert table.content in context and len(context)<=2400
