"""Negative controls for UET split isolation and physical-source gold bindings."""
import copy

import pytest

from scripts.evaluation.assemble_bank import assemble_uet


@pytest.fixture
def inputs():
    item = dict(chunk_id='c', doc_id='doc', content='A first rule.\n\nA restriction.',
                fragments=[dict(page=9, content='A first rule.'), dict(page=10, content='A restriction.')],
                metadata=dict(admission_year=2026, source_sha256='a' * 64,
                              canonical_url='https://uet.vnu.edu.vn/source.pdf', page=9))
    case = dict(id='d1', split='development', question='Which rule?', group='methods', year=2026,
                answerable=True, facts=['A first rule with a restriction.'], fact_families=['rule'],
                refs=[dict(chunk_id='c', span='A restriction.')])
    return dict(reviewer='same-agent; not blind', cases=[case]), [item]


def test_exact_fragment_page_and_gold_free_question(inputs):
    questions, gold = assemble_uet(*inputs)
    assert set(questions[0]) == {'id', 'conversation_id', 'turn', 'question', 'selected_sources'}
    ref = gold[0]['evidence'][0]
    assert ref['page'] == 10 and ref['char_start'] == 0
    assert ref['char_end'] == len(ref['span']) and ref['source_sha256'] == 'a' * 64


def test_single_page_record_uses_metadata_page(inputs):
    item = inputs[1][0]
    del item['fragments']
    assert assemble_uet(*inputs)[1][0]['evidence'][0]['page'] == 9


def test_cannot_quote_across_invented_page_join(inputs):
    inputs[0]['cases'][0]['refs'][0]['span'] = 'rule.\n\nA restriction'
    with pytest.raises(ValueError, match='physical_fragment'):
        assemble_uet(*inputs)


@pytest.mark.parametrize('mode', ['family', 'exposure', 'conversation'])
def test_split_leakage_is_rejected(inputs, mode):
    case = copy.deepcopy(inputs[0]['cases'][0])
    case.update(id='h1', question='A new question?', split='holdout')
    if mode != 'family':
        case['fact_families'] = ['another-rule']
    if mode == 'exposure':
        inputs[0]['development_exposed_families'] = ['another-rule']
    if mode == 'conversation':
        case.update(conversation_id='d1', turn=2)
    inputs[0]['cases'].append(case)
    with pytest.raises(ValueError, match='split_leakage|exposed_holdout'):
        assemble_uet(*inputs)


def test_same_question_with_normalized_punctuation_is_rejected(inputs):
    case = copy.deepcopy(inputs[0]['cases'][0])
    case.update(id='d2', question='  WHICH rule! ')
    inputs[0]['cases'].append(case)
    with pytest.raises(ValueError, match='duplicate_uet_question'):
        assemble_uet(*inputs)


@pytest.mark.parametrize('change, error', [
    ({'year': 2025}, 'year_mismatch'),
    ({'turn': 2}, 'turns_invalid'),
    ({'question': ''}, 'text_missing'),
    ({'facts': []}, 'gold_facts_missing'),
    ({'fact_families': ['']}, 'family_missing'),
    ({'refs': []}, 'requires_evidence'),
    ({'answerable': False, 'refs': []}, 'absence_basis_missing'),
])
def test_invalid_gold_cannot_be_frozen(inputs, change, error):
    inputs[0]['cases'][0].update(change)
    with pytest.raises(ValueError, match=error):
        assemble_uet(*inputs)


def test_corpus_absence_is_explicit_and_does_not_fabricate_evidence(inputs):
    inputs[0]['cases'][0].update(answerable=False, refs=[], absence_basis='Not present in the locked corpus.')
    assert assemble_uet(*inputs)[1][0]['evidence'] == []


def test_interleaved_conversations_rejected_before_collection(inputs):
    first = inputs[0]['cases'][0]
    middle = copy.deepcopy(first)
    middle.update(id='middle', question='A separate question?')
    final = copy.deepcopy(first)
    final.update(id='last', question='A follow-up?', conversation_id='d1', turn=2)
    inputs[0]['cases'].extend([middle, final])
    with pytest.raises(ValueError, match='interleaved_conversations'):
        assemble_uet(*inputs)
