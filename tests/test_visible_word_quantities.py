"""Visible typed quantities must be supported even when provider claims omit them."""
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


class Draft:
    def __init__(self,answer,claim='Đơn gửi sau hạn không được xem xét.'):
        self.answer=answer;self.claim=claim
    def generate_json(self,*args,**kwargs):
        return dict(answer=self.answer,abstained=False,confidence='high',citations=[dict(chunk_id='rule')],
            claims=[dict(claim_id='c',text=self.claim,citation_ids=['rule'])])


def answer(value='năm',unit='ngày làm việc',extra_source=''):
    source=('Hoãn buổi đánh giá:\nSinh viên nộp đơn trước buổi đánh giá hoặc trong vòng năm ngày làm việc '
        'kể từ ngày đánh giá.\nĐơn gửi sau hạn không được xem xét.\n'+extra_source)
    row=RetrievalResult('rule','owner',3,source,'text',1.,'fixture',{'source_name':'rules.pdf'})
    text=(f'Sinh viên nộp đơn trước buổi đánh giá hoặc trong vòng {value} {unit} kể từ ngày đánh giá. '
        'Đơn gửi sau hạn không được xem xét.')
    return GroundedAnswerGenerator(Draft(text),source_citations=True,repair_invalid_answers=False).answer(
        'Có được nộp đơn hoãn đánh giá bất kỳ lúc nào không?',[row])


def test_supported_visible_word_deadline_keeps_answer_and_cites_both_facts():
    result=answer()
    assert not result.abstained
    quote=result.citations[0].quote
    assert 'năm ngày làm việc' in quote and 'Đơn gửi sau hạn không được xem xét.' in quote


@pytest.mark.parametrize('value',['sáu','chín','mười một','hai mươi ba'])
def test_undeclared_wrong_word_deadline_is_rejected(value):
    assert answer(value).abstained


def test_working_days_cannot_be_changed_to_calendar_days():
    assert answer(unit='ngày lịch').abstained


def test_same_chunk_unrelated_quantity_cannot_supply_the_deadline():
    assert answer(value='sáu',extra_source='Cấp lại thẻ thư viện thực hiện trong vòng sáu ngày làm việc.').abstained


def test_a_word_deadline_cannot_change_its_reference_event():
    source='Sinh viên nộp đơn trong vòng năm ngày làm việc kể từ ngày đánh giá. Đơn gửi sau hạn không được xem xét.'
    row=RetrievalResult('rule','owner',3,source,'text',1.,'fixture',{'source_name':'rules.pdf'})
    text='Sinh viên nộp đơn trong vòng năm ngày làm việc kể từ ngày nộp đơn. Đơn gửi sau hạn không được xem xét.'
    result=GroundedAnswerGenerator(Draft(text),source_citations=True,repair_invalid_answers=False).answer(
        'Thời hạn nộp đơn hoãn đánh giá?',[row])
    assert result.abstained


def test_academic_semester_condition_is_not_a_calendar_reference_event():
    from campusai.rag.word_quantities import word_quantities_bound
    claim='Thực tập trong thời gian là một học kỳ sau khi tích lũy ít nhất 84 tín chỉ (không kể học phần thể chất).'
    source='Thực tập trong thời gian là một học kỳ sau khi tích lũy ít nhất 84 tín chỉ, riêng chương trình liên kết cần 96 tín chỉ (không kể học phần thể chất).'
    assert word_quantities_bound(claim,source)


def test_another_retrieved_pdf_cannot_supply_an_undeclared_deadline():
    row=RetrievalResult('rule','owner',3,'Đơn gửi sau hạn không được xem xét.','text',1.,'fixture',{'source_name':'a.pdf'})
    other=RetrievalResult('other','foreign',5,'Thời hạn nộp đơn là năm ngày làm việc.','text',1.,'fixture',{'source_name':'b.pdf'})
    result=GroundedAnswerGenerator(Draft('Thời hạn nộp đơn là năm ngày làm việc. Đơn gửi sau hạn không được xem xét.'),
        source_citations=True,repair_invalid_answers=False).answer('Thời hạn nộp đơn?',[row,other])
    assert result.abstained


@pytest.mark.parametrize('text,value,unit',[
    ('trong vòng năm ngày làm việc',5,'working_day'),
    ('within five working days',5,'working_day'),
    ('hai mươi ba tín chỉ',23,'credit'),
    ('twenty-three credits',23,'credit'),
    ('mười một tuần',11,'week'),
    ('11 weeks',11,'week'),
    ('sáu tháng',6,'month'),
    ('mười giờ',10,'hour'),
    ('and two days',2,'day'),
    ('một trăm linh năm tín chỉ',105,'credit'),
    ('one hundred and five credits',105,'credit'),
    ('một nghìn hai mươi tư giờ',1024,'hour'),
    ('one thousand twenty-four hours',1024,'hour'),
])
def test_quantities_are_typed_across_word_and_digit_spelling(text,value,unit):
    from campusai.rag.word_quantities import quantity_markers
    assert (str(value),unit) in quantity_markers(text)


def test_ordinary_prepositions_and_calendar_labels_are_not_numbers():
    from campusai.rag.word_quantities import quantity_markers
    assert not quantity_markers('sau ngày thi; năm học; trước giờ học; các tín chỉ')


def test_english_undeclared_word_quantity_has_same_guard():
    source='Submit within five working days. Late applications are rejected.'
    row=RetrievalResult('rule','owner',1,source,'text',1.,'fixture',{'source_name':'manual.pdf'})
    for word,expected in [('five',False),('nine',True)]:
        model=Draft(f'Submit within {word} working days. Late applications are rejected.',
            claim='Late applications are rejected.')
        result=GroundedAnswerGenerator(model,source_citations=True,repair_invalid_answers=False).answer(
            'When must an application be submitted?',[row],'en')
        assert result.abstained is expected
        if not expected:assert 'five working days' in result.citations[0].quote
