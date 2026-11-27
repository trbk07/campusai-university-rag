"""A lookup fact must not suppress a separately proved closed policy leaf."""
import pytest
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult

VI_LOOKUP = 'D+: từ 5,1 đến 5,8;'
VI_CORE = 'Sinh viên có điểm D, D+ được đăng ký học lại để cải thiện điểm.'
VI_OUTCOME = 'Điểm chính thức của học phần là điểm cao nhất trong các lần học.'
EN_LOOKUP = 'A pass mark is between 51 and 58 points.'
EN_CORE = 'Students with a pass mark may register to repeat the course.'
EN_OUTCOME = 'The official course mark is the highest mark across repeat attempts.'


def generate(language='vi', variant='normal'):
    lookup,core,outcome = ((VI_LOOKUP,VI_CORE,VI_OUTCOME) if language=='vi'
        else (EN_LOOKUP,EN_CORE,EN_OUTCOME))
    body = ('1. Definitions\na) '+lookup+'\nb) Other definitions.\n'
        '2. Policy\na) Other permissions.\nb) '+core+' '+outcome+'\nc) Other policies.\n3. Other sections.')
    if variant=='open':body=body[:body.index('\nc) Other policies.')]
    if variant=='sibling':body=body.replace(core+' '+outcome,core+'\nc) '+outcome).replace('\nc) Other policies.','\nd) Other policies.')
    if variant=='other_owner':body=body.replace(' '+outcome,'')
    if variant=='unrelated':body=body.replace(outcome,'Sinh viên tham dự hoạt động ngoại khóa.')
    if variant=='repeated':body+='\n4. Second policy\na) Other cases.\nb) '+core+' Điểm học phần là điểm lần cuối.\nc) Other cases.\n5. End.'
    if variant=='only':question='Chỉ muốn biết quyền đăng ký, không thêm ngữ cảnh.' if language=='vi' else 'Only the permission, do not add context.'
    else:question='Hãy giải thích quyền đăng ký trong trường hợp này.' if language=='vi' else 'Explain the permission to register in this situation.'
    rows=[RetrievalResult('combined','owner',4,body,'text',1.,'fixture',{'source_name':'policy.pdf'})]
    if variant=='other_owner':rows.append(RetrievalResult('other','different',4,
        '1. '+core+' '+outcome+'\n2. Other rules.','text',1.,'fixture',{'source_name':'different.pdf'}))
    class Model:
        def generate_json(self,*args,**kwargs):
            shown_lookup=lookup.replace('5,1','6,1') if variant=='wrong_lookup' else lookup
            return dict(answer=shown_lookup+' '+core,confidence='high',abstained=False,
                citations=[{'chunk_id':'combined'}],claims=[
                    {'claim_id':'lookup','text':shown_lookup,'citation_ids':['combined']},
                    {'claim_id':'permission','text':core,'citation_ids':['combined']}])
    return GroundedAnswerGenerator(Model(),source_citations=True,repair_invalid_answers=True).answer(question,rows,language)


@pytest.mark.parametrize('language',['vi','en'])
def test_closed_policy_outcome_survives_a_lookup_in_the_same_citation(language):
    result=generate(language)
    lookup,core,outcome=((VI_LOOKUP,VI_CORE,VI_OUTCOME) if language=='vi'
        else (EN_LOOKUP,EN_CORE,EN_OUTCOME))
    assert not result.abstained
    assert outcome in result.answer
    assert lookup in result.answer and core in result.answer
    assert all(c.status=='supported' for c in result.claims)
    assert all(text in ' '.join(result.citations[0].quote.split()) for text in (lookup,core,outcome))


@pytest.mark.parametrize('variant',['open','sibling','other_owner','only','unrelated'])
def test_lookup_does_not_license_an_open_sibling_or_other_owner_policy(variant):
    result=generate(variant=variant)
    assert VI_OUTCOME not in result.answer


def test_repeated_anchor_keeps_its_already_quoted_branch():
    result=generate(variant='repeated')
    assert not result.abstained
    assert VI_OUTCOME in result.answer
    assert 'Điểm học phần là điểm lần cuối.' not in result.answer


def test_new_context_cannot_license_an_incorrect_lookup_value():
    assert generate(variant='wrong_lookup').abstained


@pytest.mark.parametrize('variant',['disjoint','ambiguous','oversized'])
def test_expansion_preserves_existing_literal_quote_and_bounded_scope(variant):
    from types import SimpleNamespace
    from campusai.rag.policy_context import _retained_prose_quote
    old='A lookup record. Students may repeat the course.'
    new='Students may repeat the course. The highest mark is retained.'
    body=old+' The highest mark is retained.'
    if variant=='disjoint':body=old+'\nAnother item: '+new
    if variant=='ambiguous':body=body+'\n'+old
    if variant=='oversized':
        old='A lookup record. '+('Unrelated source paragraph. '*41)+'Students may repeat the course.'
        body=old+' The highest mark is retained.'
        assert len(old)<=1200<len(body)
    assert _retained_prose_quote(body,old,new,[SimpleNamespace(text='Students may repeat the course.')]) is None
