"""Eligibility in wrapped one-column prose remains part of the answer."""
import json
import pytest

from campusai.rag.grounding import Citation, _grounding_finalize, validate_citation
from campusai.retrieval.hybrid import RetrievalResult


@pytest.mark.parametrize('language,first,second,answer,question,missing', [
    ('en', 'The supplementary session applies to applicants who missed the main session',
     'or failed its assessment and can be held at least 14 days after the main session.',
     'The supplementary session can be held at least 14 days after the main session.',
     'When can the supplementary session be held?', 'applicants who missed'),
    ('vi', 'Buổi bổ sung dành cho người vắng mặt hoặc chưa đạt buổi chính',
     'và được tổ chức sớm nhất sau buổi chính 14 ngày.',
     'Buổi bổ sung được tổ chức sớm nhất sau buổi chính 14 ngày.',
     'Buổi bổ sung tổ chức sớm nhất khi nào?', 'người vắng mặt'),
])
def test_closed_wrapped_policy_keeps_eligibility_in_final(language, first, second, answer, question, missing):
    # The provider's literal claim starts inside a wrapped sentence, the same
    # extraction shape as a table line selected without its governing subject.
    tail = second[second.index('can be' if language == 'en' else 'được tổ chức'):]
    rows = [['a) Prepare the timetable.'], ['b) ' + first], [second], ['c) Publish the timetable.']]
    table = dict(headers=['Policy text'], rows=rows)
    content = json.dumps(table, ensure_ascii=False)
    result = RetrievalResult('rules', 'source', 9, content, 'table', 1., 'test', {'table_id': 'rules'})
    citation = Citation('rules', 'source', 9, json.dumps(rows[1:3], ensure_ascii=False),
                        page_range=(9,9), table_id='rules')
    assert validate_citation(citation,result,require_quote=True).valid
    payload = {'claims': [dict(claim_id='timing', text=tail, citation_ids=['rules'])]}
    checked = _grounding_finalize(answer, (citation,), payload, [result], language,
                                  question=question, complete_source_context=True)
    assert not checked.abstained
    assert missing in checked.answer
    assert '14' in checked.answer


@pytest.mark.parametrize('shape', ['populated_grid','open_item','sibling'])
def test_policy_eligibility_is_not_borrowed_across_table_relationships(shape):
    from campusai.rag.policy_context import _prose_runs, _policy_quote, policy_item_context
    from campusai.rag.claims import Claim
    rule = 'The supplementary session can be held at least 14 days after the main session.'
    first = 'The supplementary session applies to applicants who missed the main session'
    second = 'or failed its assessment and can be held at least 14 days after the main session.'
    rows = [['a) Prepare the timetable.'], ['b) '+first], [second], ['c) Publish the timetable.']]
    if shape == 'open_item': rows=rows[:-1]
    if shape == 'sibling':
        rows=[['a) Prepare the timetable.'],['b) '+rule],['c) '+first],[second],['d) Publish records.']]
    headers=['Policy text']
    if shape == 'populated_grid':
        headers=['Group','Policy text'];rows=[['separate record '+str(i),r[0]] for i,r in enumerate(rows)]
    table=dict(headers=headers,rows=rows)
    result=RetrievalResult('rules','source',9,json.dumps(table),'table',1.,'test',{'table_id':'rules'})
    citation=Citation('rules','source',9,json.dumps(rows),page_range=(9,9),table_id='rules')
    claim=Claim('timing',rule,citation_ids=('rules',),status='supported')
    assert policy_item_context('When can the supplementary session be held?',rule,[claim],[citation],[result],'en') is None
    if shape=='populated_grid':assert list(_prose_runs(result))==[]


def test_one_column_quote_requires_a_unique_literal_span():
    from campusai.rag.policy_context import _policy_quote
    table=dict(headers=['Policy text'],rows=[['A literal policy.'],['A literal policy.']])
    assert _policy_quote(table,'A literal policy.') is None
    assert _policy_quote(table,'A different policy.') is None
