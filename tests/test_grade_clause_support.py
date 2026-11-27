"""Letter outcomes stay bound to the complete source condition."""
import json
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult

SOURCE=('Học viên hủy đăng ký trước hạn sẽ nhận điểm W.\n'
        'Học viên đã đăng ký nhưng không tham gia hoặc không dự kiểm tra sẽ nhận điềm F.')
CLAIM='Học viên đã đăng ký nhưng không tham gia hoặc không dự kiểm tra sẽ nhận điểm F.'


def check(claim=CLAIM,source=SOURCE):
    row=RetrievalResult('rules','manual',4,source,'text',1.,'test',{})
    return _grounding_finalize(claim,(Citation('rules','manual',4,source),),
        {'claims':[dict(claim_id='c',text=claim,citation_ids=['rules'])]},[row],'vi',
        question='Đã đăng ký mà không tham gia thì được ghi nhận kết quả thế nào?')


def test_literal_clause_survives_diacritic_only_ocr_keyword_error():
    answer=check()
    assert not answer.abstained and answer.claims[0].status=='supported'
    assert answer.citations[0].quote==SOURCE


@pytest.mark.parametrize('claim',[
    CLAIM.replace('F','W'),
    CLAIM.replace('F','A+'),
    CLAIM.replace('hoặc','và'),
    CLAIM.replace('không tham gia','có tham gia'),
    CLAIM.replace('đã đăng ký nhưng ','')])
def test_grade_cannot_be_borrowed_from_another_condition(claim):
    assert check(claim).abstained


@pytest.mark.parametrize('grade',['W','I','R','A+','B-'])
def test_source_defined_letter_and_modifier_are_retained(grade):
    rule=f'Học viên được duyệt đề nghị bổ sung sẽ nhận điểm {grade}.'
    assert not check(rule,rule).abstained
    assert check(rule.replace(grade,'F'),rule).abstained


def test_repeated_letter_elsewhere_does_not_prove_an_edited_condition():
    source=SOURCE+'\nHọc viên gian lận sẽ nhận điểm F.'
    assert check(CLAIM.replace('không tham gia','tham gia đầy đủ'),source).abstained


def test_accented_program_names_are_not_folded_together():
    rule='Học viên ngành Mã được nhận điểm A.'
    assert check(rule.replace('Mã','Mả'),rule).abstained


@pytest.mark.parametrize('source',[
    'Không có '+CLAIM,
    'Nếu hồ sơ chưa duyệt: '+CLAIM,
    CLAIM+' '+CLAIM.replace('F','W')])
def test_parent_negation_exception_or_conflicting_outcome_cannot_disappear(source):
    assert check(CLAIM,source).abstained


def test_exception_must_be_retained_or_answer_refused():
    exception='trừ trường hợp được duyệt bổ sung'
    answer=check(CLAIM,CLAIM.rstrip('.')+', '+exception+'.')
    assert answer.abstained or (exception in answer.answer and
        any(exception in c.text for c in answer.claims))


def test_visible_quote_cannot_drop_its_original_negative_prefix():
    original='Không có '+CLAIM
    row=RetrievalResult('rules','manual',4,original,'text',1.,'test',{})
    answer=_grounding_finalize(CLAIM,(Citation('rules','manual',4,CLAIM),),
        {'claims':[dict(claim_id='c',text=CLAIM,citation_ids=['rules'])]},[row],'vi')
    assert answer.abstained


def test_ocr_sentence_break_inside_transcript_field_does_not_drop_a_valid_rule():
    claim='Học viên hủy đăng ký trước hạn sẽ nhận điểm W trong bảng điểm của học kỳ.'
    source=claim.replace('bảng điểm','bảng.\nđiểm')
    answer=check(claim,source)
    assert not answer.abstained and answer.citations[0].quote==source


def test_existing_wrapped_table_prose_keeps_its_own_validation_path():
    table=json.dumps({'headers':['Description'],'rows':[
        ['Học viên đã đăng ký nhưng không tham gia'],
        ['hoặc không dự kiểm tra sẽ nhận điểm F.']]},ensure_ascii=False)
    row=RetrievalResult('rules','manual',4,table,'table',1.,'test',{})
    answer=_grounding_finalize(CLAIM,(Citation('rules','manual',4,table),),
        {'claims':[dict(claim_id='c',text=CLAIM,citation_ids=['rules'])]},[row],'vi')
    assert not answer.abstained


def test_ocr_sentence_break_inside_transcript_field_does_not_drop_a_valid_rule():
    claim='Học viên hủy đăng ký trước hạn sẽ nhận điểm W trong bảng điểm của học kỳ.'
    source=claim.replace('bảng điểm','bảng.\nđiểm')
    answer=check(claim,source)
    assert not answer.abstained and answer.citations[0].quote==source
