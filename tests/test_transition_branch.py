"""A supported sibling rule is not an answer to a different transition."""
import pytest

from campusai.rag.grounding import Citation, GroundedAnswerGenerator, _grounding_finalize
from campusai.retrieval.hybrid import RetrievalResult


@pytest.mark.parametrize('language,question,other,requested', [
    ('en', 'What is the procedure from suspended to enabled?',
     'Enabled users may request a profile update.',
     'Users may request a review from suspended to enabled.'),
    ('vi', 'Quy định về việc chuyển từ chờ xử lý sang đã duyệt?',
     'Người dùng đã duyệt có thể yêu cầu cập nhật hồ sơ.',
     'Người dùng có thể yêu cầu xét duyệt để chuyển từ chờ xử lý thành đã duyệt.'),
])
def test_literal_sibling_rule_cannot_satisfy_requested_transition(language, question, other, requested):
    body = '1. ' + other + '\n2. ' + requested + '\n3. Keep the audit log.'
    row = RetrievalResult('policy', 'source', 8, body, 'text', 1., 'test', {})
    citation = Citation('policy', 'source', 8, body)
    payload = {'claims': [dict(claim_id='one', text=other, citation_ids=['policy'])]}
    feedback = []
    wrong = _grounding_finalize(other, (citation,), payload, [row], language,
                               question=question, validation_feedback=feedback)
    assert wrong.abstained
    assert any(x['code'] == 'question_transition_branch_mismatch' for x in feedback)
    payload['claims'][0]['text'] = requested
    correct = _grounding_finalize(requested, (citation,), payload, [row], language,
                                 question=question)
    assert not correct.abstained


@pytest.mark.parametrize('repair_correct', [True, False])
def test_wrong_transition_uses_existing_single_repair_and_accepts_correct_rule(repair_correct):
    other = 'Enabled users may request a profile update.'
    requested = 'Users may request a review from suspended to enabled.'
    body = '1. ' + other + '\n2. ' + requested + '\n3. Keep the audit log.'
    row = RetrievalResult('policy', 'source', 8, body, 'text', 1., 'test', {})

    class Provider:
        calls = 0

        def generate_json(self, prompt, **kwargs):
            self.calls += 1
            text = requested if self.calls == 2 and repair_correct else other
            if self.calls == 2:
                assert 'question_transition_branch_mismatch' in prompt
            return dict(answer=text, confidence='high', abstained=False,
                        citations=[dict(chunk_id='policy')],
                        claims=[dict(claim_id='one', text=text, citation_ids=['policy'])])

    provider = Provider()
    answer = GroundedAnswerGenerator(provider, source_citations=True,
        repair_invalid_answers=True).answer('What is the procedure from suspended to enabled?', [row], 'en')
    assert provider.calls == 2
    assert answer.abstained is not repair_correct
    if repair_correct:
        assert requested in answer.answer


@pytest.mark.parametrize('kind', ['partial', 'repeated', 'paraphrase', 'other_article', 'correct_with_context'])
def test_ambiguous_or_relevant_branch_ownership_is_not_guessed(kind):
    from campusai.rag.claims import Claim
    from campusai.rag.transition_scope import transition_branch_conflict
    other = 'Enabled users may request a profile update.'
    requested = 'Users may request a review from suspended to enabled.'
    body = '1. ' + other + '\n2. ' + requested + '\n3. Keep the audit log.'
    texts = [other]
    if kind == 'partial': body = body.split('\n3.')[0]
    if kind == 'repeated': body = body.replace(requested, requested + ' ' + other)
    if kind == 'paraphrase': texts = ['A profile update can be requested by enabled users.']
    if kind == 'other_article':
        body = 'Article 31. Profile updates\n1. ' + other + '\n2. Keep records.\nArticle 32. Review\n1. ' + requested + '\n2. Keep records.'
    if kind == 'correct_with_context': texts.append(requested)
    claims = [Claim(str(i), t, citation_ids=('policy',), status='supported') for i,t in enumerate(texts)]
    row = RetrievalResult('policy', 'source', 8, body, 'text', 1., 'test', {})
    citation = Citation('policy', 'source', 8, body)
    assert not transition_branch_conflict('What is the procedure from suspended to enabled?', claims, [citation], [row])
