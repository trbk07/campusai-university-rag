"""A degree-adjacent school alias cannot silently lose a comparison arm."""
import pytest
from campusai.retrieval.institution_scope import resolve_institution_request, unresolved_institution_reference, folded


def documents():
    return [{'doc_id': doc, 'items': [{'page': 1, 'content': title,
             'metadata': {'institution': title, 'document_type': 'regulation'}}]} for doc, title in [
        ('north', 'TRƯỜNG ĐẠI HỌC SAO BẮC'), ('south', 'TRƯỜNG ĐẠI HỌC MÂY NAM')]]


@pytest.mark.parametrize('alias_phrase', [
    'thạc sĩ AXU', 'AXU thạc sĩ', 'cao học AXU', 'AXU cao học',
    'tiến sĩ AXU', 'AXU tiến sĩ', 'cử nhân AXU', 'AXU cử nhân',
    'thac si AXU', 'AXU thac sy', 'master AXU', "AXU master's", 'AXU doctoral',
])
def test_degree_adjacent_unknown_alias_cannot_narrow_to_the_other_school(alias_phrase):
    question = f'Quy định tích lũy tín chỉ của {alias_phrase} có cùng điều kiện với Đại học Sao Bắc không?'
    decision = resolve_institution_request(question, documents())
    assert decision.needs_clarification and decision.unknown_name
    assert decision.unrecognized_reference == 'AXU' and not decision.doc_ids
    assert unresolved_institution_reference(question, documents()) == 'AXU'


@pytest.mark.parametrize('subject', ['GPA', 'CPA', 'IELTS', 'TOEFL', 'TOEIC', 'MBA', 'MSc', 'PhD', 'BSc', 'STEM', 'CNTT', 'OCR', 'API'])
def test_degree_subjects_and_technical_acronyms_do_not_manufacture_a_second_school(subject):
    question = f'Quy định của Đại học Sao Bắc cho thạc sĩ {subject} được áp dụng thế nào?'
    decision = resolve_institution_request(question, documents())
    assert not decision.needs_clarification and decision.doc_ids == {'north'}


@pytest.mark.parametrize('response', ['confirmed', 'unknown', 'ambiguous'])
def test_alias_identity_must_be_confirmed_before_the_comparison_can_use_two_sources(tmp_path, response):
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.service import CampusAIQueryService
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.retrieval.institution_scope import institution_alias_candidates
    docs = documents()
    chosen = next(c for c in institution_alias_candidates(docs) if c['doc_ids'] == ('south',))
    question = 'Thạc sĩ AXU có cùng điều kiện tích lũy tín chỉ với Đại học Sao Bắc không?'
    class ControlledIdentity:
        calls = 0
        def generate_json(self, prompt, **kwargs):
            self.calls += 1
            assert 'AXU' in prompt
            assert 'Never answer an academic question' in prompt
            return dict(status=response, candidate_id=chosen['candidate_id'] if response == 'confirmed' else 'none',
                match_type='established_alias' if response == 'confirmed' else 'none')
    model = ControlledIdentity()
    service = CampusAIQueryService(HybridRetriever(tmp_path), GroundedAnswerGenerator(model), confirm_institution_scope=True)
    try:
        result = service._resolve_institution_alias(question, docs, [])
        assert model.calls == 1
        if response == 'confirmed':
            assert result.doc_ids == {'north', 'south'} and not result.needs_clarification
            assert 'thac si' in folded(result.question)
        else:
            assert result.needs_clarification and not result.doc_ids
    finally:
        service.close()


def test_degree_wording_does_not_override_a_literal_known_school():
    result = resolve_institution_request('Thạc sĩ Đại học Sao Bắc có quy định tín chỉ gì?', documents())
    assert not result.needs_clarification and result.doc_ids == {'north'}


def test_an_explicit_unknown_school_prefix_cannot_be_hidden_as_a_degree():
    result = resolve_institution_request('Quy định của Trường Cao Học XYZ so với Đại học Sao Bắc thế nào?', documents())
    assert result.needs_clarification and result.unknown_name and not result.doc_ids
