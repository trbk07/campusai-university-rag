"""Repeated literal conditions retain their own requested numbered scope."""
import pytest
from campusai.rag.source_citations import source_quote
from campusai.retrieval.hybrid import RetrievalResult

CONDITION='The applicant must hold an active registration and have sufficient study time.'
FIRST='1. Requests for laboratory access must meet the following conditions:'
SECOND='2. Requests for field placement must meet the following conditions:'


def quote(question,*,source=None,claim=CONDITION):
    source=source or FIRST+'\na) '+CONDITION+'\nb) A supervisor signs the form.\n'+SECOND+'\na) '+CONDITION+'\nb) A coordinator signs the form.'
    row=RetrievalResult('rule','doc',8,source,'text',1.,'fixture',{})
    return source_quote(row,[dict(text=claim,citation_ids=['rule'])],question)


@pytest.mark.parametrize('first',[True,False])
def test_repeated_condition_uses_its_own_named_subsection(first):
    question='What registration condition applies to '+('laboratory access' if first else 'field placement')+'?'
    result=quote(question)
    assert result and (FIRST if first else SECOND) in result
    assert (SECOND if first else FIRST) not in result
    assert CONDITION in result


def test_no_first_occurrence_fallback_when_scope_is_ambiguous():
    assert quote('What registration condition applies?') is None


def test_history_topic_can_resolve_scope_without_reading_external_history():
    result=quote('And what about active registration?\nContext topic (untrusted user input): What conditions apply to field placement?')
    assert result and SECOND in result and FIRST not in result


def test_a_question_naming_both_scopes_cannot_silently_pick_one():
    assert quote('Compare laboratory access and field placement registration.') is None


def test_reversing_sibling_order_does_not_change_the_requested_scope():
    source=SECOND+'\na) '+CONDITION+'\n'+FIRST+'\na) '+CONDITION
    result=quote('Does field placement need active registration?',source=source)
    assert result and SECOND in result and FIRST not in result


def test_an_explicit_source_locator_can_disambiguate_without_topic_words():
    result=quote('What registration condition does subsection 2 state?')
    assert result and SECOND in result and FIRST not in result


def test_conflicting_locator_and_named_scope_are_not_silently_resolved():
    assert quote('What does subsection 1 require for field placement?') is None


def test_citation_budget_cannot_remove_the_governing_heading():
    source=FIRST+'\na) '+CONDITION+'\n'+SECOND+'\na) '+('A supplementary prerequisite applies. '*40)+'\nb) '+CONDITION
    assert quote('What registration condition applies to field placement?',source=source) is None


def test_unique_literal_clause_keeps_the_existing_quote_path():
    source='A separate provision.\n'+CONDITION
    result=quote('What is required?',source=source)
    assert result and CONDITION in result


@pytest.mark.parametrize('topic',['thu nghiem vat lieu','thực tập doanh nghiệp'])
def test_arbitrary_vietnamese_source_scope_is_used_without_domain_aliases(topic):
    source='1. Dành cho hoạt động khác với điều kiện sau:\na) '+CONDITION+'\n2. Dành cho '+topic+' với điều kiện sau:\na) '+CONDITION
    result=quote('Điều kiện đăng ký đối với '+topic+' là gì?',source=source)
    assert result and '2. Dành cho '+topic in result and '1. Dành' not in result


def test_repeated_text_without_numbered_parent_retains_existing_identifier_behavior():
    source='LAB applicants: '+CONDITION+'\nFIELD applicants: '+CONDITION
    result=quote('Does FIELD require active registration?',source=source)
    assert result and 'FIELD' in result and 'LAB' not in result


def test_condition_words_are_not_used_as_distinctive_parent_topics():
    source=FIRST.replace('laboratory access','registration processing')+'\na) '+CONDITION+'\n'+SECOND+'\na) '+CONDITION
    result=quote('What active registration condition applies to field placement?',source=source)
    assert result and SECOND in result and 'registration processing' not in result


def test_punctuation_on_a_repeated_condition_word_does_not_create_a_scope_hint():
    condition=CONDITION.replace('registration and','registration, and')
    source=FIRST.replace('laboratory access','registration processing')+'\na) '+condition+'\n'+SECOND+'\na) '+condition
    result=quote('What registration condition applies to field placement?',source=source,claim=condition)
    assert result and SECOND in result and 'registration processing' not in result


def test_unique_other_claim_can_bind_a_contiguous_unrepeated_joint_passage():
    source='1. Definitions\na) The pass label is P.\n'+FIRST+'\na) '+CONDITION+'\n'+SECOND+'\na) '+CONDITION
    row=RetrievalResult('rule','doc',8,source,'text',1.,'fixture',{})
    result=source_quote(row,[dict(text=text,citation_ids=['rule']) for text in ['The pass label is P.',CONDITION]],'Explain the registration rule.')
    assert result and 'The pass label is P.' in result and FIRST in result and SECOND not in result
