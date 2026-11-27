"""Course kind, governing predicate and exemptions must bind a failing score."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.rag.source_citations import source_quote
from campusai.retrieval.hybrid import RetrievalResult

HEADER='6. Sinh viên có điểm trung bình học phần không đạt khi:'
FIRST='a) Học phần có tính tín chỉ: có điểm trung bình học phần dưới 3,5 (thang điểm 10).'
RULE='b) Học phần không tính tín chỉ: có điểm trung bình học phần dưới 5,5 (thang điểm 10), trừ các học phần có quy định riêng của Trường.'
SOURCE=HEADER+'\n'+FIRST+'\n'+RULE
QUESTION='Giả sử học phần không tính tín chỉ được 5,2 điểm thang 10, không có quy định riêng khác áp dụng cho học phần ấy. Điểm này đạt chưa?'
APPLICATION='Với mức điểm 5,2, học phần này chưa đạt.'


def row(source=SOURCE):
    return RetrievalResult('rule','owner',3,source,'text',1.,'fixture',{'source_name':'rules.pdf'})


def finalize(question=QUESTION,application=APPLICATION,source=SOURCE,claim=RULE):
    feedback=[]
    answer=_grounding_finalize(claim+' '+application,(Citation('rule','owner',3,source,source_name='rules.pdf'),),
        {'claims':[dict(claim_id='rule',text=claim,citation_ids=['rule'])]},[row(source)],'vi',
        question=question,validation_feedback=feedback)
    return answer,feedback


def test_quote_preserves_the_governing_predicate_for_a_later_list_item():
    quote=source_quote(row(),[dict(text=RULE,citation_ids=['rule'])])
    assert quote==SOURCE


def test_correct_below_bound_application_keeps_the_assumed_mark_and_source():
    answer,feedback=finalize()
    assert not answer.abstained,feedback
    assert APPLICATION in answer.answer and answer.citations[0].chunk_id=='rule'


def test_ordinary_rule_without_an_exception_needs_no_exception_assumption():
    rule=RULE.split(', trừ')[0]+'.';source=HEADER+'\n'+FIRST+'\n'+rule
    answer,feedback=finalize(QUESTION.split(', không có')[0]+' thì đạt chưa?',source=source,claim=rule)
    assert not answer.abstained,feedback


@pytest.mark.parametrize('value',['0','3,4','5,49'])
def test_bound_is_read_from_the_source_instead_of_a_fixed_pass_scale(value):
    q=QUESTION.replace('5,2',value);a=APPLICATION.replace('5,2',value)
    answer,feedback=finalize(q,a)
    assert not answer.abstained,feedback


@pytest.mark.parametrize('variant',[
    'wrong_result','different_input','wrong_kind','unknown_kind','ambiguous_kind','unresolved_exception',
    'unrelated_exception_discharge','different_scale','outside_scale','at_bound','above_bound',
    'different_source_bound','conflicting_source_bound','missing_parent','opposite_parent',
    'different_exception','invented_policy','fee','foreign_unit',
    'bare_pass','negated_failure','negative_mark','unrelated_discharge_with_course',
])
def test_no_score_whitelist_or_unproved_exception_discharge(variant):
    q=QUESTION;a=APPLICATION;s=SOURCE;claim=RULE
    if variant=='wrong_result':a=a.replace('chưa đạt','đã đạt')
    if variant=='different_input':q=q.replace('5,2','5,1')
    if variant=='wrong_kind':q=q.replace('không tính tín chỉ','có tính tín chỉ')
    if variant=='unknown_kind':q=q.replace('không tính tín chỉ','')
    if variant=='ambiguous_kind':q=q.replace('không tính tín chỉ','có tính tín chỉ hay không tính tín chỉ')
    if variant=='unresolved_exception':q=q.split(', không có')[0]+' thì đạt chưa?'
    if variant=='unrelated_exception_discharge':q=q.replace('quy định riêng khác áp dụng cho học phần ấy','quy định riêng về học phí')
    if variant=='different_scale':q=q.replace('thang 10','thang 4')
    if variant=='outside_scale':q=q.replace('5,2','15,2');a=a.replace('5,2','15,2')
    if variant=='at_bound':q=q.replace('5,2','5,5');a=a.replace('5,2','5,5')
    if variant=='above_bound':q=q.replace('5,2','5,6');a=a.replace('5,2','5,6')
    if variant=='different_source_bound':s=s.replace('5,5','5,1');claim=claim.replace('5,5','5,1')
    if variant=='conflicting_source_bound':s+='\nc) Học phần không tính tín chỉ: có điểm trung bình học phần dưới 4,8 (thang điểm 10).'
    if variant=='missing_parent':s=FIRST+'\n'+RULE
    if variant=='opposite_parent':s=s.replace('không đạt khi','đạt khi')
    if variant=='different_exception':s=s.replace('các học phần có quy định riêng của Trường','sinh viên quốc tế');claim=s.splitlines()[-1]
    if variant=='invented_policy':a='Theo quy định, ngưỡng điểm 5,2 được coi là không đạt.'
    if variant=='fee':a+=' Học phí là 5,2 đồng.'
    if variant=='foreign_unit':a=a.replace('điểm 5,2','điểm 5,2 USD')
    if variant=='bare_pass':a=a.replace('chưa đạt','đạt')
    if variant=='negated_failure':a=a.replace('chưa đạt','không phải chưa đạt')
    if variant=='negative_mark':q=q.replace('5,2','-5,2')
    if variant=='unrelated_discharge_with_course':q=q.replace('quy định riêng khác áp dụng','quy định riêng về học phí áp dụng')
    assert finalize(q,a,s,claim)[0].abstained


@pytest.mark.parametrize('boundary',[
    '\n7. Quy định khác:\n',
    '\nĐiều 9. Hồ sơ đăng ký:\n',
    '\nThông tin không thuộc danh sách.\n',
])
def test_quote_does_not_borrow_a_parent_across_another_section(boundary):
    source=HEADER+'\n'+FIRST+boundary+RULE
    quote=source_quote(row(source),[dict(text=RULE,citation_ids=['rule'])])
    assert HEADER not in quote


def test_quote_keeps_a_material_parent_or_refuses_when_the_whole_span_is_too_long():
    source=HEADER+'\n'+FIRST[:-1]+'; '+(' '.join(['Nội dung điều kiện']*100))+'.\n'+RULE
    quote=source_quote(row(source),[dict(text=RULE,citation_ids=['rule'])])
    assert quote is None


def test_vietnamese_list_order_keeps_d_crossed_d_then_e_under_the_same_parent():
    item='e) '+RULE[3:]
    source=HEADER+'\na) Điều kiện đầu.\nd) Điều kiện khác.\nđ) Điều kiện bổ sung.\n'+item
    assert source_quote(row(source),[dict(text=item,citation_ids=['rule'])])==source


def test_english_conditional_parent_is_kept_with_its_later_item():
    item='b) A missing final assessment.'
    source='A course fails if:\na) A missing project.\n'+item
    assert source_quote(row(source),[dict(text=item,citation_ids=['rule'])])==source
    for ambiguous in ['ı','İ']:
        unclear='A course fails if:\na) A missing project.\n'+ambiguous+') Unknown list scope.\n'+item
        assert 'A course fails if:' not in source_quote(row(unclear),[dict(text=item,citation_ids=['rule'])])


def test_a_different_document_cannot_borrow_the_failing_score_rule():
    from campusai.rag.grounding import GroundedAnswerGenerator
    other='Đơn đăng ký phải có chữ ký người nộp.'
    rows=[RetrievalResult('rule','one',3,SOURCE,'text',1.,'fixture',{'source_name':'first.pdf'}),
          RetrievalResult('other','two',4,other,'text',1.,'fixture',{'source_name':'second.pdf'})]
    class Payload:
        def __init__(self,owner):self.owner=owner
        def generate_json(self,*args,**kwargs):
            return dict(answer='first.pdf: '+RULE+'\n'+self.owner+': '+APPLICATION+'\nsecond.pdf: '+other,
                confidence='high',abstained=False,citations=[dict(chunk_id='rule'),dict(chunk_id='other')],
                claims=[dict(claim_id='rule',text=RULE,citation_ids=['rule']),
                        dict(claim_id='other',text=other,citation_ids=['other'])])
    def generate(owner):return GroundedAnswerGenerator(Payload(owner),source_citations=True,
        repair_invalid_answers=True).answer(QUESTION,rows,'vi')
    assert not generate('first.pdf').abstained
    assert generate('second.pdf').abstained
