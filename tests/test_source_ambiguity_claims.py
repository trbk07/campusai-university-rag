"""Keep literal source information without resolving a user's institution."""
from contextlib import nullcontext
import pytest

from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.source_options import source_options
from campusai.retrieval.hybrid import RetrievalResult


def run_abstention(*, reason='ambiguous_question', active=True, variant='one',question='How long can I borrow the equipment?'):
    rules={'north':'Equipment loans last 7 days.', 'west':'Equipment loans last 9 days.'}
    rows=[RetrievalResult(owner,owner,3,text,'text',1.,'test',
                          {'source_name':owner+'-2037.pdf'}) for owner,text in rules.items()]
    claims=[dict(claim_id='loan',text=rules['north'],citation_ids=['north'])]
    citations=[dict(chunk_id='north')]
    if variant=='two':
        claims.append(dict(claim_id='west-loan',text=rules['west'],citation_ids=['west']))
        citations.append(dict(chunk_id='west'))
    if variant=='unsupported':claims[0]['text']='Equipment loans last 13 days.'
    if variant=='partial':claims.append(dict(claim_id='extra',text='Equipment loans require a 13 dollar deposit.',citation_ids=['north']))
    if variant=='personal':claims[0]['text']='You attend the north institution and have a 7 day loan.'
    if variant=='joint':
        claims[0]['citation_ids'].append('west');citations.append(dict(chunk_id='west'))
    if variant=='unknown':claims[0]['citation_ids']=['missing']
    if variant=='private_label':rows[0].metadata['source_name']='C:/private/notes.pdf'

    class Provider:
        calls=0

        def generate_json(self,prompt,**kwargs):
            self.calls+=1
            # Neither this unsupported personal verdict nor the provider's
            # certainty label is eligible to become published source content.
            return dict(answer='Your institution is north, so the answer applies to you.',
                        confidence='high',abstained=True,abstention_reason=reason,
                        citations=citations,claims=claims)

    provider=Provider()
    with source_options() if active else nullcontext():
        answer=GroundedAnswerGenerator(provider,source_citations=True,
            repair_invalid_answers=True).answer(question,rows,'en')
    return answer,provider.calls


@pytest.mark.parametrize('variant',['one','two'])
def test_ambiguous_affiliation_keeps_verified_source_facts_and_clarifies(variant):
    answer,calls=run_abstention(variant=variant)
    assert not answer.abstained and calls==1
    assert 'north-2037.pdf:' in answer.answer
    assert 'Equipment loans last 7 days.' in answer.answer
    assert 'Which institution' in answer.answer
    assert 'Your institution is north' not in answer.answer
    if variant=='two':
        assert 'west-2037.pdf:' in answer.answer
        assert 'Equipment loans last 9 days.' in answer.answer
        assert {c.doc_id for c in answer.citations}=={'north','west'}


@pytest.mark.parametrize('reason',['no_evidence_found','unsupported_claim','conflicting_evidence'])
def test_other_provider_abstentions_are_not_reclassified(reason):
    answer,calls=run_abstention(reason=reason)
    assert answer.abstained and calls<=1


@pytest.mark.parametrize('variant',['unsupported','partial','personal','joint','unknown','private_label'])
def test_recovery_never_publishes_unproved_or_unowned_information(variant):
    answer,calls=run_abstention(variant=variant)
    assert answer.abstained and calls==1
    assert '7 days' not in answer.answer and '13' not in answer.answer
    assert 'C:/private' not in answer.answer


def test_recovery_requires_the_internal_unassigned_source_scope():
    answer,calls=run_abstention(active=False)
    assert answer.abstained and calls<=1


def test_literal_but_unrelated_source_facts_do_not_answer_a_personal_question():
    answer,calls=run_abstention(question='What is my student account password?')
    assert answer.abstained and calls==1
    assert 'Equipment loans' not in answer.answer
