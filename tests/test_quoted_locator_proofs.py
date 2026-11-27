"""Visible citations prove their own locators, never unquoted neighbouring facts."""
import pytest
from campusai.rag.grounding import Citation
from campusai.rag.evidence import EvidenceRegistry
from campusai.rag.claims import Claim
from campusai.rag.presentation import location_proofs, presentation_conflicts
from campusai.retrieval.hybrid import RetrievalResult


def proofs(body, quote):
    row = RetrievalResult('rule', 'manual', 12, body, 'text', 1., 'test', {})
    return location_proofs([Citation('rule', 'manual', 12, quote)], EvidenceRegistry([row]))


def test_quoted_cross_reference_does_not_need_a_second_article_heading():
    quote = 'Thời hạn được xác định theo khoản 7 Điều 19 của quy chế.'
    locations = proofs('Điều 31. Thời hạn\n2. '+quote, quote)
    assert ('clause_article', '7:19') in locations
    claim = Claim('c', quote, 'fact', 1, ('rule',), 'supported', 1., ('rule',), False)
    assert not presentation_conflicts(quote, [claim], locations=locations)


@pytest.mark.parametrize('term', ['học kì 4', 'học kỳ thứ 4', 'semester 4', 'HK4'])
def test_quoted_prose_semester_is_a_locator_not_an_unclaimed_amount(term):
    quote = 'Có ít nhất 6 đợt mỗi năm, tổ chức vào cuối '+term+'.'
    locations = proofs('Điều 17. Lịch thực hiện\n'+quote, quote)
    assert ('semester', '4') in locations
    claim = Claim('c', 'Có ít nhất 6 đợt mỗi năm.', 'fact', 1, ('rule',), 'supported', 1., ('rule',), False)
    assert not presentation_conflicts(quote, [claim], locations=locations)
    assert presentation_conflicts(quote+' Lệ phí là 4 đồng.', [claim], locations=locations)


def test_unquoted_cross_reference_or_semester_cannot_authorize_answer():
    quote = 'Có ít nhất 6 đợt mỗi năm.'
    locations = proofs(quote+'\nKhoản 7 Điều 19 hướng dẫn học kỳ 4.', quote)
    assert ('clause_article', '7:19') not in locations and ('semester', '4') not in locations
    claim = Claim('c', quote, 'fact', 1, ('rule',), 'supported', 1., ('rule',), False)
    assert presentation_conflicts(quote+' Theo khoản 7 Điều 19.', [claim], locations=locations)
    assert presentation_conflicts(quote+' Tổ chức vào học kỳ 4.', [claim], locations=locations)


def test_a_different_semester_or_parent_article_still_fails():
    quote = 'Lịch học kỳ 4 được quy định tại khoản 7 Điều 19.'
    locations = proofs(quote, quote)
    claim = Claim('c', quote, 'fact', 1, ('rule',), 'supported', 1., ('rule',), False)
    assert presentation_conflicts(quote.replace('Điều 19', 'Điều 18'), [claim], locations=locations)
    assert presentation_conflicts(quote.replace('học kỳ 4', 'học kỳ 5'), [claim], locations=locations)


@pytest.mark.parametrize('quote', ['Lịch học kì 4; 7; học kì phụ.', 'Schedule: semesters 4 and 7.'])
def test_explicit_coordinated_semester_labels_keep_their_shared_heading(quote):
    assert ('semester', '7') in proofs(quote, quote)


def test_a_new_quantity_after_semester_is_not_another_term_label():
    quote = 'Học kỳ 4; 7 tín chỉ được công nhận.'
    assert ('semester', '7') not in proofs(quote, quote)
