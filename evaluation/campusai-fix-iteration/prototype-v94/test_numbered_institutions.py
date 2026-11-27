"""Source-name identity regressions. Fictional source labels; no provider calls."""
import pytest
from campusai.ingestion.metadata_detector import _institution_name
from campusai.retrieval.institution_scope import (
    institution_headers, _institution_groups, _retarget_question,
    resolve_institution_request,
)


def document(ident, label, *, metadata=None, extra=''):
    return {'doc_id': ident, 'items': [{'page': 1,
        'content': label + '\n' + extra,
        'metadata': {'institution': metadata or label, 'document_type': 'regulation'}}]}


@pytest.mark.parametrize('number', ['2', '7', '12'])
def test_extracted_header_preserves_literal_name_number(number):
    label = 'TRƯỜNG ĐẠI HỌC SAO BẮC ' + number
    assert _institution_name(label + '\nQUY CHẾ ĐÀO TẠO') == label


def test_old_truncated_metadata_does_not_override_complete_literal_header():
    doc = document('a', 'TRƯỜNG ĐẠI HỌC SAO BẮC 2', metadata='TRƯỜNG ĐẠI HỌC SAO BẮC')
    names = institution_headers(doc['items'])
    assert 'truong dai hoc sao bac 2' in names
    assert 'truong dai hoc sao bac' not in names
    result = resolve_institution_request('Trường Đại học Sao Bắc 2 có điều kiện tốt nghiệp gì?', [doc])
    assert result.doc_ids == {'a'} and not result.needs_clarification
    assert result.question == 'TRƯỜNG ĐẠI HỌC SAO BẮC 2 có điều kiện tốt nghiệp gì?'


def test_two_numbered_owners_are_never_merged_by_truncated_metadata():
    docs = [document(str(n), f'TRƯỜNG ĐẠI HỌC SAO BẮC {n}', metadata='TRƯỜNG ĐẠI HỌC SAO BẮC')
            for n in [2, 7]]
    _, groups = _institution_groups(docs)
    assert len(set(groups.values())) == 2


@pytest.mark.parametrize('number', ['2', '7'])
def test_explicit_number_selects_only_exact_owner(number):
    docs = [document(str(n), f'TRƯỜNG ĐẠI HỌC SAO BẮC {n}') for n in [2, 7]]
    result = resolve_institution_request(f'Đại học Sao Bắc {number} có điều kiện tốt nghiệp gì?', docs)
    assert result.doc_ids == {number} and not result.needs_clarification


def test_unknown_number_is_not_an_alias_of_selected_number():
    result = resolve_institution_request('Đại học Sao Bắc 9 có điều kiện tốt nghiệp gì?',
                                        [document('a', 'TRƯỜNG ĐẠI HỌC SAO BẮC 2')])
    assert result.needs_clarification and result.unknown_name and not result.doc_ids


def test_missing_number_remains_ambiguous_across_numbered_owners():
    docs = [document(str(n), f'TRƯỜNG ĐẠI HỌC SAO BẮC {n}') for n in [2, 7]]
    assert resolve_institution_request('Sao Bắc có điều kiện tốt nghiệp gì?', docs).needs_clarification


@pytest.mark.parametrize('label', [
    'TRƯỜNG ĐẠI HỌC SƯ PHẠM SAO BẮC 2',
    'TRƯỜNG ĐẠI HỌC SƯ PHẠM SAO BẮC',
    'NORTHERN INSTITUTE OF APPLIED SCIENCES',
])
def test_retarget_replaces_whole_literal_name_preserving_condition(label):
    docs = [document('a', label), document('b', 'TRƯỜNG ĐẠI HỌC MÂY NAM')]
    question = f'Theo {label}, nếu vắng thi có được thi lại không?'
    assert _retarget_question(question, docs, 'TRƯỜNG ĐẠI HỌC MÂY NAM') == (
        'Theo TRƯỜNG ĐẠI HỌC MÂY NAM, nếu vắng thi có được thi lại không?')


def test_longest_literal_name_does_not_swallow_a_different_mention_or_condition():
    docs = [document('a', 'TRƯỜNG ĐẠI HỌC SƯ PHẠM SAO BẮC 2')]
    question = 'TRƯỜNG ĐẠI HỌC SƯ PHẠM SAO BẮC 2: học 2 kỳ rồi nghỉ có bị thôi học không?'
    assert _retarget_question(question, docs, 'TRƯỜNG ĐẠI HỌC MÂY NAM') == (
        'TRƯỜNG ĐẠI HỌC MÂY NAM: học 2 kỳ rồi nghỉ có bị thôi học không?')


def test_numeric_policy_below_header_is_not_part_of_name():
    label = 'TRƯỜNG ĐẠI HỌC SAO BẮC'
    assert _institution_name(label + '\n2. Điều kiện tốt nghiệp') == label


def test_multiple_literal_numeric_extensions_keep_uncertainty():
    doc = document('a', 'TRƯỜNG ĐẠI HỌC SAO BẮC 2',
                   metadata='TRƯỜNG ĐẠI HỌC SAO BẮC', extra='TRƯỜNG ĐẠI HỌC SAO BẮC 7')
    names = institution_headers(doc['items'])
    assert {'truong dai hoc sao bac 2', 'truong dai hoc sao bac 7'} <= names


def test_formal_user_name_and_abbreviated_header_replace_whole_name():
    docs = [document('a', 'TRƯỜNG ĐHKT SAO BẮC 12', metadata='TRƯỜNG ĐHKT SAO BẮC')]
    question = 'Điều kiện tốt nghiệp tại Trường Đại học Kỹ thuật Sao Bắc 12 trong PDF là gì?'
    result = resolve_institution_request(question, docs)
    assert result.doc_ids == {'a'} and not result.needs_clarification
    assert result.question == 'Điều kiện tốt nghiệp tại TRƯỜNG ĐHKT SAO BẮC 12 trong PDF là gì?'


def test_partial_reference_cannot_erase_intervening_condition_or_other_name():
    docs = [document('a', 'TRƯỜNG ĐẠI HỌC SAO BẮC')]
    question = 'Trường yêu cầu học 2 kỳ: Sao Bắc có cho nghỉ không?'
    assert _retarget_question(question, docs, 'TRƯỜNG ĐẠI HỌC MÂY NAM') == (
        'Trường yêu cầu học 2 kỳ: TRƯỜNG ĐẠI HỌC MÂY NAM có cho nghỉ không?')


def test_unit_bound_count_after_unqualified_name_is_not_school_suffix():
    docs = [document('a', 'TRƯỜNG ĐẠI HỌC SAO BẮC 2')]
    result = resolve_institution_request('Sao Bắc 12 tín chỉ có đủ điều kiện không?', docs)
    assert not result.unknown_name
    assert '12 tín chỉ' in result.question


@pytest.mark.parametrize('alias', ['SB12', 'DHSB12', 'TDHSB12'])
def test_source_derived_acronym_keeps_entire_numeric_token(alias):
    docs = [document('a', 'TRƯỜNG ĐẠI HỌC SAO BẮC 12'),
            document('b', 'TRƯỜNG ĐẠI HỌC SAO BẮC 13')]
    result = resolve_institution_request(f'{alias} có điều kiện tốt nghiệp gì?', docs)
    assert result.doc_ids == {'a'} and not result.needs_clarification
