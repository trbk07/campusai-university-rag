"""Literal inequality direction/inclusivity is part of the evidence."""
import pytest
from campusai.rag.grounding import Citation,_grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult

RULE='Progress interval: 4Q ≤ R < 7Q.'


def finalize(answer,*,claim=None,source=RULE):
    row=RetrievalResult('rule','owner',3,source,'text',1.,'fixture',{'source_name':'rules.pdf'})
    feedback=[]
    result=_grounding_finalize(answer,(Citation('rule','owner',3,source,source_name='rules.pdf'),),
        {'claims':[dict(claim_id='rule',text=claim or answer,citation_ids=['rule'])]},
        [row],'en',question='What progress interval does this source state?',validation_feedback=feedback)
    return result,feedback


@pytest.mark.parametrize('formula',[
    '4Q ≤ R < 7Q','4Q <= R < 7Q','7Q > R >= 4Q',
    '(4Q) ≤ R < (7Q)','4.0Q ≤ R < 7.00Q','R < 7Q',
    '**4Q** ≤ **R** < **7Q**','`4Q <= R < 7Q`',
])
def test_literal_or_equivalently_reversed_comparison_is_kept(formula):
    result,feedback=finalize('Progress interval: '+formula+'.')
    assert not result.abstained,feedback


@pytest.mark.parametrize('formula',[
    '4Q < R < 7Q','4Q ≤ R ≤ 7Q','4Q ≥ R < 7Q','7Q ≤ R < 4Q',
    '4Q ≤ S < 7Q','4Q ≤ r < 7Q','-4Q ≤ R < 7Q','4Q ≤ R < 7Q + 2',
    '**4Q** < **R** < **7Q**','4Q <== R < 7Q',
])
@pytest.mark.parametrize('supplied_claim',['wrong','correct'])
def test_claim_and_visible_answer_cannot_change_the_comparison(formula,supplied_claim):
    answer='Progress interval: '+formula+'.'
    claim=answer if supplied_claim=='wrong' else RULE
    assert finalize(answer,claim=claim)[0].abstained


def test_a_chain_cannot_be_assembled_from_bounds_in_different_rows():
    source='First group: 4Q ≤ R.\nSecond group: R < 7Q.'
    assert finalize(RULE,source=source)[0].abstained


def test_unsupported_operand_algebra_is_not_used_as_a_partial_literal_match():
    source='Progress interval: (Q + R) / 2 < S.'
    assert not finalize(source,source=source)[0].abstained
    assert finalize('Progress interval: Q + R / 2 < S.',source=source)[0].abstained


def test_the_comparison_guard_does_not_whitelist_or_evaluate_user_numbers():
    from campusai.rag.symbolic_relations import relations_bound
    assert relations_bound('4.2 < 5.0',['Ordinary numeric checks still apply.'])
    assert not relations_bound('Q / R >= 2',['Progress interval: R >= 2.'])
    assert relations_bound('Q / R >= 2',['Progress interval: Q / R >= 2.'])


def test_an_extra_explicit_citation_cannot_contradict_the_claims_inequality():
    wrong=RULE.replace('≤','<')
    rows=[RetrievalResult('rule','one',3,RULE,'text',1.,'fixture',{'source_name':'first.pdf'}),
          RetrievalResult('wrong','two',4,wrong,'text',1.,'fixture',{'source_name':'second.pdf'})]
    result=_grounding_finalize(RULE,(Citation('rule','one',3,RULE),Citation('wrong','two',4,wrong)),
        {'claims':[dict(claim_id='rule',text=RULE,citation_ids=['rule','wrong'])]},rows,'en',question='What is the interval?')
    assert result.abstained


def test_a_comparison_of_two_different_rules_can_keep_both_literal_formulas():
    from campusai.rag.symbolic_relations import relations_bound,single_chain_conflict
    other=RULE.replace('≤','<')
    claim='First source: '+RULE+' Second source: '+other
    assert relations_bound(claim,[RULE,other])
    assert not single_chain_conflict(claim,RULE)
    assert not single_chain_conflict(claim,other)


@pytest.mark.parametrize('filename',['first.pdf','quy chế.pdf'])
def test_one_documents_formula_cannot_be_attributed_to_another_document(filename):
    from campusai.rag.grounding import GroundedAnswerGenerator
    other='A signed form is required.'
    rows=[RetrievalResult('rule','one',3,RULE,'text',1.,'fixture',{'source_name':filename}),
          RetrievalResult('other','two',4,other,'text',1.,'fixture',{'source_name':'second.pdf'})]
    class Payload:
        def __init__(self,owner):self.owner=owner
        def generate_json(self,*args,**kwargs):
            return dict(answer=filename+': '+RULE+'\n'+self.owner+': '+RULE+'\nsecond.pdf: '+other,
                confidence='high',abstained=False,citations=[dict(chunk_id='rule'),dict(chunk_id='other')],
                claims=[dict(claim_id='rule',text=RULE,citation_ids=['rule']),
                        dict(claim_id='other',text=other,citation_ids=['other'])])
    def generate(owner):return GroundedAnswerGenerator(Payload(owner),source_citations=True,
        repair_invalid_answers=True).answer('What interval and application requirements do the sources state?',rows,'en')
    assert not generate(filename).abstained
    assert generate('second.pdf').abstained
