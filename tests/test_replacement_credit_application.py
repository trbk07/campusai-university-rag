"""Hypothetical replacement inputs are projected through a cited field rule."""
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

OLD='Số tín chỉ: là của học phần mà nó thay thế.'
NEW='Số tín chỉ: là của học phần thay thế.'


def run(*,new=7,old=4,rule=OLD,answer=None,question=None,source=None):
    question=question or f'Giả sử học phần thay thế có {new} tín chỉ được dùng thay một học phần {old} tín chỉ trong chương trình. Khi ghi hồ sơ, ghi mấy tín chỉ?'
    row=RetrievalResult('field','doc',6,source or rule,'text',1.,'fixture',{'source_name':'rules.pdf'})
    class Saved:
        def generate_json(self,*args,**kwargs):
            return dict(answer=answer or rule,confidence='high',abstained=False,citations=[dict(chunk_id='field')],
                claims=[dict(claim_id='field',text=rule,citation_ids=['field'])])
    return GroundedAnswerGenerator(Saved(),source_citations=True,repair_invalid_answers=False).answer(question,[row])


@pytest.mark.parametrize('new,old',[(7,4),(6,9),(11,5)])
def test_missing_application_is_completed_from_the_original_course_field(new,old):
    result=run(new=new,old=old)
    assert not result.abstained
    assert f'{old} tín chỉ' in result.answer
    assert f'{new} tín chỉ' not in result.answer


def test_a_different_source_field_selector_uses_the_replacement_value():
    result=run(rule=NEW)
    assert not result.abstained and '7 tín chỉ' in result.answer and '4 tín chỉ' not in result.answer


def test_correct_explicit_application_is_retained():
    text=OLD+' Với giả thiết bạn nêu, số tín chỉ ghi là 4 tín chỉ của học phần được thay thế.'
    result=run(answer=text)
    assert not result.abstained and result.answer==text


def test_wrong_role_value_is_rejected_even_if_it_occurs_in_the_question():
    result=run(answer=OLD+' Số tín chỉ ghi là 7 tín chỉ của học phần thay thế.')
    assert result.abstained


def test_credits_cannot_be_borrowed_as_a_different_unit():
    assert run(answer=OLD+' Lệ phí ghi là 4 đồng.').abstained


def test_conflicting_source_selectors_do_not_produce_a_value():
    result=run(source=OLD+'\n'+NEW)
    assert result.abstained or ('4 tín chỉ' not in result.answer and '7 tín chỉ' not in result.answer)


@pytest.mark.parametrize('prefix',['','Không phải giả sử: '])
def test_no_personal_record_is_inferred_without_an_explicit_hypothetical(prefix):
    question=prefix+'Học phần thay thế có 7 tín chỉ được dùng thay một học phần 4 tín chỉ. Khi ghi hồ sơ, ghi mấy tín chỉ?'
    result=run(question=question)
    assert result.abstained


def test_negated_replacement_approval_is_not_an_application_premise():
    question='Giả sử học phần thay thế có 7 tín chỉ không được dùng thay một học phần 4 tín chỉ. Khi ghi hồ sơ, ghi mấy tín chỉ?'
    assert run(question=question).abstained


def test_unrelated_number_in_a_new_sentence_is_not_whitelisted():
    assert run(answer=OLD+' Số tín chỉ ghi là 4 tín chỉ của học phần được thay thế. Cần thêm 4 ngày.').abstained


def test_false_source_claim_does_not_license_completion():
    assert run(source='Số tín chỉ được quyết định riêng sau xét duyệt.').abstained


@pytest.mark.parametrize('rule',[
    'Số tín chỉ: là của học phần mà nó thay thế - nếu đã được phê duyệt riêng.',
    'Số tín chỉ: không là của học phần mà nó thay thế.',
])
def test_unresolved_rule_conditions_or_negation_do_not_license_a_projection(rule):
    assert run(rule=rule).abstained


def test_right_amount_with_wrong_course_ownership_is_rejected():
    assert run(answer=OLD+' Số tín chỉ ghi là 4 tín chỉ của học phần thay thế.').abstained


def test_a_literal_multiline_source_keeps_its_bullet_field_boundaries():
    source='Thông tin bổ sung về hồ sơ.\n= '+OLD+'\nCác thông tin khác được ghi riêng.'
    result=run(source=source)
    assert not result.abstained and '4 tín chỉ' in result.answer


def test_no_unprinted_universal_credit_ceiling_is_imposed_on_the_hypothetical():
    result=run(new=140,old=120)
    assert not result.abstained and '120 tín chỉ' in result.answer


def test_another_documents_label_cannot_borrow_a_proved_application():
    rows=[RetrievalResult('field','one',6,OLD,'text',1.,'fixture',{'source_name':'first.pdf'}),
        RetrievalResult('other','two',2,'Hồ sơ cần chữ ký.','text',1.,'fixture',{'source_name':'second.pdf'})]
    class Saved:
        def generate_json(self,*args,**kwargs):
            return dict(answer='first.pdf: '+OLD+' Số tín chỉ ghi là 4 tín chỉ.\nsecond.pdf: Số tín chỉ ghi là 4 tín chỉ. Hồ sơ cần chữ ký.',
                confidence='high',abstained=False,citations=[dict(chunk_id='field'),dict(chunk_id='other')],claims=[
                    dict(claim_id='field',text=OLD,citation_ids=['field']),
                    dict(claim_id='other',text='Hồ sơ cần chữ ký.',citation_ids=['other'])])
    question='Giả sử học phần thay thế có 7 tín chỉ được dùng thay một học phần 4 tín chỉ. Khi ghi hồ sơ, ghi mấy tín chỉ?'
    assert GroundedAnswerGenerator(Saved(),source_citations=True,repair_invalid_answers=False).answer(question,rows).abstained


@pytest.mark.parametrize('separator',['\n','\t'])
def test_source_ownership_check_keeps_a_literal_wrapped_scale(separator):
    source='Điểm được làm tròn một chữ số theo thang'+separator+'điểm 12.'
    claim='Điểm được làm tròn một chữ số theo thang điểm 12.'
    row=RetrievalResult('rule','one',3,source,'text',1.,'fixture',{'source_name':'first.pdf'})
    class Saved:
        def generate_json(self,*a,**kw):return dict(answer='first.pdf: '+claim,confidence='high',abstained=False,
            citations=[dict(chunk_id='rule')],claims=[dict(claim_id='rounding',text=claim,citation_ids=['rule'])])
    result=GroundedAnswerGenerator(Saved(),source_citations=True,repair_invalid_answers=False).answer('Làm tròn thế nào?', [row])
    assert not result.abstained


@pytest.mark.parametrize('question',['Ghi mấy tín chỉ?','Ghi bao nhiêu tín chỉ?','Số tín chỉ ghi mấy?'])
def test_credit_question_variants_require_a_quantity(question):
    from campusai.rag.request_completeness import requested_credit_value_present
    assert not requested_credit_value_present(question,OLD)
    assert requested_credit_value_present(question,'Ghi 4 tín chỉ.')
