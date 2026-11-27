from types import SimpleNamespace

import pytest

from campusai.rag.presentation import presentation_conflicts


SOURCE = ('CHƯƠNG TRÌNH ĐÀO TẠO\n'
          '(Ban hành kèm theo Quyết định số 87/QĐ-LS ngày 18 tháng 7 năm 2032\n'
          'của Hiệu trưởng Trường Đại học Lam Sơn)\n'
          'Ngôn ngữ đào tạo: Tiếng Việt')
CLAIMS = [SimpleNamespace(text='Ngôn ngữ đào tạo là tiếng Việt.',status='supported')]
QUESTION = 'Theo chương trình ban hành tháng 7/2032, ngôn ngữ đào tạo là gì?'


@pytest.mark.parametrize('answer',[
    'Theo chương trình ban hành tháng 7/2032, ngôn ngữ đào tạo là tiếng Việt.',
    'Chương trình ban hành tháng 7 năm 2032 quy định ngôn ngữ đào tạo là tiếng Việt.',
    'Theo chương trình được ban hành trong tháng 07 năm 2032, ngôn ngữ đào tạo là tiếng Việt.',
])
def test_source_proved_issue_month_repeated_as_document_scope(answer):
    assert not presentation_conflicts(answer,CLAIMS,question=QUESTION,application_evidence=[SOURCE])


@pytest.mark.parametrize('answer',[
    'Chương trình ban hành tháng 8/2032 dùng tiếng Việt.',
    'Chương trình ban hành tháng 7/2033 dùng tiếng Việt.',
    'Chương trình có hiệu lực tháng 7/2032 dùng tiếng Việt.',
    'Chương trình ban hành tháng 7/2032 dùng tiếng Việt và có 7 học phần.',
    'Chương trình ban hành tháng 7/2032 dùng tiếng Việt trong 7 tháng.',
    'Chương trình ban hành tháng 7/2032 dùng tiếng Việt và ban hành tháng 8/2032.',
    'Chương trình ban hành tháng 13/2032 dùng tiếng Việt.',
])
def test_scope_proof_does_not_license_different_dates_roles_or_other_numbers(answer):
    assert presentation_conflicts(answer,CLAIMS,question=QUESTION,application_evidence=[SOURCE])


@pytest.mark.parametrize('source',[
    SOURCE.replace('18 tháng 7','32 tháng 7'),
    SOURCE.replace('18 tháng 7','18 tháng 8'),
    SOURCE.replace('(Ban hành kèm theo','Căn cứ'),
    SOURCE.replace('(Ban hành kèm theo','Có hiệu lực theo'),
    'Ngôn ngữ đào tạo: Tiếng Việt; một hoạt động diễn ra ngày 18 tháng 7 năm 2032.',
])
def test_only_valid_own_issuance_header_can_supply_month_scope(source):
    assert presentation_conflicts('Chương trình ban hành tháng 7/2032 dùng tiếng Việt.',
        CLAIMS,question=QUESTION,application_evidence=[source])


def test_an_unasked_issue_date_still_needs_a_verified_claim():
    assert presentation_conflicts('Chương trình ban hành tháng 7/2032 dùng tiếng Việt.',
        CLAIMS,question='Ngôn ngữ đào tạo là gì?',application_evidence=[SOURCE])


def test_distinct_citation_passages_do_not_mix_date_and_answer_owners():
    assert presentation_conflicts('Chương trình ban hành tháng 7/2032 dùng tiếng Việt.',
        CLAIMS,question=QUESTION,application_evidence=[SOURCE,'Ngôn ngữ đào tạo: Tiếng Việt'])


def test_copied_wrong_question_month_is_not_proof():
    assert presentation_conflicts('Chương trình ban hành tháng 8/2032 dùng tiếng Việt.',
        CLAIMS,question=QUESTION.replace('7/2032','8/2032'),application_evidence=[SOURCE])


def test_non_calendar_visible_claims_are_unchanged():
    assert not presentation_conflicts('Ngôn ngữ đào tạo là tiếng Việt.',
        CLAIMS,question=QUESTION,application_evidence=[SOURCE])
