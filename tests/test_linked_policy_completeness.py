"""Literal linked context must preserve source/item/argument ownership."""
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


def generate(question,answer,records,claims,language='en'):
    rows=[RetrievalResult(cid,doc,4,text,'text',1.,'fixture',
        {'source_name':doc+'.pdf','page_range':[4,4]}) for cid,doc,text in records]
    class Payload:
        def generate_json(self,*args,**kwargs):
            return {'answer':answer,'confidence':'high','abstained':False,
                'citations':[{'chunk_id':cid} for cid in dict.fromkeys(c['citation_ids'][0] for c in claims)],
                'claims':claims}
    return GroundedAnswerGenerator(Payload(),source_citations=True,repair_invalid_answers=True).answer(question,rows,language)


PERMISSION='Students may repeat a passed module for grade improvement.'
RESULT='The highest grade for this module is recorded as its official grade.'
DENIAL='Repeating a passed module for grade improvement is not permitted after graduation.'


def permission_case(*,variant='normal'):
    first='11. '+PERMISSION+' '+RESULT+'\n12. Other rules.\n'
    second='3. '+DENIAL+'\n4. Other rules.\n'
    question='Compare permission to repeat a passed module in the two sources.'
    answer='first.pdf: '+PERMISSION+'\nsecond.pdf: '+DENIAL
    first_claim=PERMISSION;second_claim=DENIAL
    if variant=='open':first='11. '+PERMISSION+' '+RESULT
    if variant=='sibling':first='11. '+PERMISSION+'\n12. '+RESULT+'\n13. Other rules.\n'
    if variant=='another_owner':first='11. '+PERMISSION+'\n12. Other rules.\n';second+='\n5. '+RESULT+'\n6. Other rules.'
    if variant=='new_permission':first='11. '+PERMISSION+' Students may repeat an advanced module for grade improvement.\n12. Other rules.'
    if variant=='only':question='Only compare the permission to repeat; do not add context.'
    if variant=='already_complete':answer+='\n'+RESULT
    if variant=='negative_anchor':
        first_claim='Students may not repeat a passed module for grade improvement.'
        first=first.replace(PERMISSION,first_claim);answer=answer.replace(PERMISSION,first_claim)
    if variant=='two_results':
        second_claim=PERMISSION;second='3. '+PERMISSION+' The latest grade for this module is recorded as its official grade.\n4. Other rules.'
        answer=answer.replace(DENIAL,PERMISSION)
    claims=[{'claim_id':'permit','text':first_claim,'citation_ids':['first']},
            {'claim_id':'deny','text':second_claim,'citation_ids':['second']}]
    return generate(question,answer,[('first','first',first),('second','second',second)],claims)


def test_source_local_permission_keeps_its_linked_result_in_a_comparison():
    answer=permission_case()
    assert not answer.abstained and RESULT in answer.answer
    result_claims=[c for c in answer.claims if RESULT in c.text]
    assert result_claims and all(c.status=='supported' and c.citation_ids==('first',) for c in result_claims)


@pytest.mark.parametrize('variant',['open','sibling','another_owner','new_permission','only','negative_anchor','two_results'])
def test_permission_context_cannot_cross_scope_or_create_an_unasked_permission(variant):
    answer=permission_case(variant=variant)
    assert RESULT not in answer.answer


def test_already_answered_result_is_not_duplicated():
    answer=permission_case(variant='already_complete')
    assert not answer.abstained and answer.answer.count(RESULT)==1


V_FIRST='Học phần X là học phần bắt buộc trước của học phần Y thì sinh viên phải hoàn thành học phần X (với mức điểm đạt) mới được dự lớp học phần Y.'
V_OTHER='Học phần X là học phần học trước của học phần Y thì sinh viên phải học xong học phần X (có thể chưa đạt) mới được dự lớp học phần Y.'
E_FIRST='Module X is the required-before module of module Y and must be finished (must have passed) before attending module Y.'
E_OTHER='Module X is the studied-before module of module Y and must be finished (may not have passed) before attending module Y.'


def definition_case(language='vi',variant='normal'):
    first,other=(V_FIRST,V_OTHER) if language=='vi' else (E_FIRST,E_OTHER)
    labels=('Học phần bắt buộc trước','Học phần học trước') if language=='vi' else ('Required-before module','Studied-before module')
    question=('Em rớt học phần bắt buộc trước, học môn tiếp theo được không?' if language=='vi' else
              'I failed the required-before module, can I take the next module?')
    if variant=='different_arguments':other=other.replace('X','M').replace('Y','N')
    if variant=='no_parenthetical_contrast':other=other.replace('có thể chưa đạt','với mức điểm đạt').replace('may not have passed','must have passed')
    if variant=='only':question='Chỉ nêu định nghĩa học phần bắt buộc trước, không nêu phần khác.'
    if variant=='no_additions':question='Học phần bắt buộc trước là gì? Không thêm thuật ngữ khác.'
    if variant=='unrelated_question':question='Khi nào đăng ký học phần?' if language=='vi' else 'When do I register?'
    text='3. Relations\na) '+labels[0]+': '+first+'\nb) '+labels[1]+': '+other+'\nc) Parallel relation: Module X and module Y.\n4. Other rules.\n'
    if variant=='open_parent':text=text.split('\n4.')[0]
    if variant=='separate_parent':text='3. Relations\na) '+labels[0]+': '+first+'\nb) Other rule.\n4. Another group\na) '+labels[1]+': '+other+'\nb) Other rule.\n5. Other rules.'
    if variant=='ambiguous_contrasts':text=text.replace('c) Parallel relation: Module X and module Y.','c) Alternative relation: '+other+'\nd) Parallel relation: Module X and module Y.')
    answer=generate(question,first,[('definition','one',text)],
        [{'claim_id':'first','text':first,'citation_ids':['definition']}],language)
    return answer,other


@pytest.mark.parametrize('language',['vi','en'])
def test_same_argument_definition_with_opposite_parenthetical_is_distinguished(language):
    answer,other=definition_case(language)
    assert not answer.abstained and other in answer.answer
    assert any(other in c.text and c.status=='supported' for c in answer.claims)


@pytest.mark.parametrize('variant',['different_arguments','no_parenthetical_contrast','only',
    'unrelated_question','open_parent','separate_parent','ambiguous_contrasts','no_additions'])
def test_definition_contrast_requires_one_closed_parent_and_unambiguous_source_arguments(variant):
    answer,other=definition_case(variant=variant)
    assert other not in answer.answer
