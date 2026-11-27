"""A count hypothesis needs the source's whole counted rule and exceptions."""
import pytest

from campusai.rag.source_windows import verbatim_window
from campusai.rag.grounding import build_context
from campusai.retrieval.hybrid import RetrievalResult


def test_retained_eight_chunk_context_keeps_count_and_exception():
    import json
    from pathlib import Path
    from dataclasses import fields
    fixture = json.loads((Path(__file__).parent/'campusai_dynamic/fixtures/cardinality-packing.json').read_text(encoding='utf-8'))
    keys = {f.name for f in fields(RetrievalResult)}
    rows = [RetrievalResult(**{k: v for k, v in row.items() if k in keys}) for row in fixture['results']]
    context = build_context(rows, 8000, question=fixture['question'], balanced=True)
    assert fixture['required_literal_span'] in context
    assert len(context) <= 8000


def fixture_rule(language='vi'):
    if language == 'en':
        rule = ('Every application requires at least four project statements. '
                'Applications in the pilot track may instead submit two project statements.')
        noise = 'Please confirm every application and correct the source if its explanation differs.\n'
        query = 'Confirm every application needs exactly one project statement, and correct me if the source differs.'
    else:
        rule = ('Mỗi hồ sơ có tối thiểu ba bản thuyết minh. '
                'Riêng hồ sơ thử nghiệm có thể chỉ có hai bản thuyết minh.')
        noise = 'Hồ sơ được xác nhận đúng quy định; nếu nguồn khác thì sửa lại giúp người nộp.\n'
        query = 'Cứ xác nhận mỗi hồ sơ đều đúng một bản thuyết minh, nếu nguồn khác thì sửa lại giúp tôi.'
    text = '1. Thông tin chung\n' + noise*10 + '\n2.\n\n' + rule + '\n\n3. Ghi chú\n' + noise*12
    return text, rule, query


@pytest.mark.parametrize('language', ['vi', 'en'])
@pytest.mark.parametrize('newline', ['\n', '\r\n', '\r'])
def test_count_confirmation_keeps_other_source_count_and_entire_exception(language, newline):
    text, rule, query = fixture_rule(language)
    text, rule = text.replace('\n', newline), rule.replace('\n', newline)
    excerpt = verbatim_window(text, query, 240)
    assert rule in excerpt
    assert excerpt in text and len(excerpt) <= 240


def result(doc, ident, body, kind='text', **metadata):
    return RetrievalResult(ident, doc, 4, body, kind, 1., 'fixture',
                           {'source_name': doc+'.pdf', **metadata})


def test_lower_ranked_count_rule_borrows_only_its_owner_prose_budget():
    text, rule, query = fixture_rule()
    rows = [result('one', 'noise', 'Hồ sơ được xác nhận đúng theo quy định.\n'*100),
            result('one', 'count', text),
            result('two', 'other', 'Other document rule.\n'*70)]
    context = build_context(rows, 2200, balanced=True, question=query)
    assert rule in context and len(context) <= 2200
    before = build_context(rows, 2200, balanced=True, question='Summarize the rules.')
    other = lambda value: next(block for block in value.split('[EVIDENCE]') if 'doc_id=two\n' in block)
    assert other(context) == other(before)


def test_table_and_explicit_field_anchors_cannot_fund_count_rule():
    text, rule, query = fixture_rule()
    table = result('one', 'table', '{"headers":["Item","Cap"],"rows":[["Beta","143"]]}', 'table')
    anchor = 'A protected literal field with its full qualification.'
    reserved = result('one', 'reserved', anchor+'\n'+'Other source words.\n'*20,
                      source_field_anchors=[anchor])
    rows = [result('one', 'noise', 'Thông tin chung hồ sơ.\n'*80), table, reserved,
            result('one', 'count', text)]
    context = build_context(rows, 2200, balanced=True, question=query)
    assert table.content in context and anchor in context
    assert len(context) <= 2200


def test_explicit_article_overrides_count_rule_elsewhere():
    text, rule, query = fixture_rule()
    scoped = 'Điều 7. Ghi chú\n'+'Hồ sơ được xác nhận theo nguồn.\n'*8
    combined = scoped+'\nĐiều 9. Tiếp nhận\n'+text
    excerpt = verbatim_window(combined, query+' Theo Điều 7.', 240)
    assert rule not in excerpt and 'Điều 9' not in excerpt


def test_explicit_source_field_overrides_counting_focus():
    text, rule, query = fixture_rule()
    anchor = 'Mã đề mục là XYZ-143.'
    text += '\n'+anchor
    excerpt = verbatim_window(text, query, 180, anchors=(anchor,))
    assert anchor in excerpt


def test_numbered_parent_condition_cannot_be_detached():
    query = 'Are all teams required to have exactly one external reviewer?'
    rule = ('2. Pilot teams only:\na) Each team requires at least three external reviewers. '
            'Teams with a waiver may have two external reviewers.')
    text = ('General review procedures and external reviewer contact information.\n'*15
            + rule+'\n3. Other teams:\nOther rules apply.')
    excerpt = verbatim_window(text, query, 230)
    assert rule in excerpt
    assert len(excerpt) <= 230


def test_disagreeing_counted_rules_are_not_filtered_to_the_hypothesis_number():
    query = 'Does every record need exactly one signed attachment?'
    first = '1. Each record requires three signed attachments.'
    second = '2. Each record requires five signed attachments.'
    text = 'General administrative record information.\n'*12+'\n'+first+'\n'+second
    excerpt = verbatim_window(text, query, 220)
    assert first in excerpt and second in excerpt


def test_too_small_budget_keeps_literal_bounded_output():
    text, rule, query = fixture_rule()
    excerpt = verbatim_window(text, query, 60)
    assert len(excerpt) <= 60 and excerpt in text and rule not in excerpt


def test_count_query_does_not_authorize_a_longer_different_object_name():
    from campusai.rag.cardinality_windows import counted_rule_anchors
    text = 'Each record requires three signed attachment forms.'
    assert not counted_rule_anchors(text, 'Does every record need exactly one signed attachment receipt?')


def test_query_values_and_source_words_are_never_rewritten():
    text, rule, query = fixture_rule()
    excerpt = verbatim_window(text, query.replace('một', '17'), 240)
    assert rule in excerpt and '17' not in excerpt


def test_matching_quantity_in_another_topic_does_not_become_an_anchor():
    from campusai.rag.cardinality_windows import counted_rule_anchors
    assert not counted_rule_anchors('Each record requires three unsigned attachment forms.',
        'Does every record require exactly one signed attachment form?')


def test_separate_exception_paragraph_stays_with_its_counted_rule():
    from campusai.rag.cardinality_windows import counted_rule_anchors
    text = ('Each record requires at least three signed attachments.\n\n'
            'Except for approved electronic records, which require one.\n\n'
            'General administrative processing follows.')
    anchors = counted_rule_anchors(text, 'Does every record require exactly one signed attachment?')
    assert anchors == (text.split('\n\nGeneral')[0],)


def test_no_count_focus_for_an_ordinary_weight_question():
    from campusai.rag.cardinality_windows import counted_rule_anchors
    assert not counted_rule_anchors('Each record requires three signed attachments.',
        'How are signed attachments weighted during assessment?')


@pytest.mark.parametrize('count', ['03 (ba)', '04 (four)', 'three', '17'])
def test_literal_digit_and_parenthetical_word_counts_are_not_lost(count):
    from campusai.rag.cardinality_windows import counted_rule_anchors
    text = f'Each record requires {count} signed attachments. Electronic records require one.'
    assert counted_rule_anchors(text, 'Does each record need exactly one signed attachment?') == (text,)


def test_two_explicit_count_fields_keep_both_source_rules():
    from campusai.rag.cardinality_windows import counted_rule_anchors
    first = '1. Each record requires three signed attachments.'
    second = '2. Each record requires four external reviews.'
    anchors = counted_rule_anchors(first+'\n'+second,
        'Does each record need exactly one signed attachment and exactly two external reviews?')
    assert anchors == (first, second)


def test_conjunction_inside_a_source_field_name_is_not_cut():
    from campusai.rag.cardinality_windows import counted_rule_anchors
    rule = 'Each record requires three research and development plans.'
    assert counted_rule_anchors(rule, 'Does each record need exactly one research and development plan?') == (rule,)
