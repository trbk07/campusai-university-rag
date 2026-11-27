"""Source labels must not become factual quantities during revalidation."""
import pytest

from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.source_options import source_options
from campusai.retrieval.hybrid import RetrievalResult


@pytest.mark.parametrize('days,allowed', [(12, True), (13, False)])
def test_source_label_year_does_not_replace_claim_validation(days, allowed):
    rule = 'Laboratory results are published within 12 days after assessment.'
    result = RetrievalResult('publication', 'owner', 4, rule, 'text', 1., 'test',
                             {'source_name': 'student-handbook-2032.pdf'})

    class Provider:
        def generate_json(self, prompt, **kwargs):
            text = rule.replace('12', str(days))
            return dict(answer=text, confidence='high', abstained=False,
                        citations=[dict(chunk_id='publication')],
                        claims=[dict(claim_id='deadline', text=text,
                                     citation_ids=['publication'])])

    with source_options():
        answer = GroundedAnswerGenerator(Provider(), source_citations=True).answer(
            'When are laboratory results published?', [result], 'en')
    assert answer.abstained is not allowed
    if allowed:
        assert 'student-handbook-2032.pdf:' in answer.answer
        assert rule in answer.answer
        assert 'Which institution' in answer.answer
        assert {c.doc_id for c in answer.citations} == {'owner'}


def test_filename_year_is_not_an_allowable_deadline():
    rule = 'Laboratory results are published within 12 days after assessment.'
    result = RetrievalResult('publication', 'owner', 4, rule, 'text', 1., 'test',
                             {'source_name': 'student-handbook-2032.pdf'})

    class Provider:
        def generate_json(self, prompt, **kwargs):
            return dict(answer='Laboratory results are published within 2032 days after assessment.',
                        confidence='high', abstained=False,
                        citations=[dict(chunk_id='publication')],
                        claims=[dict(claim_id='deadline', text=rule,
                                     citation_ids=['publication'])])

    with source_options():
        answer = GroundedAnswerGenerator(Provider(), source_citations=True).answer(
            'When are laboratory results published?', [result], 'en')
    assert answer.abstained
