"""Degree and generic institution descriptions must not invent school names."""
import unicodedata
import pytest
from campusai.retrieval.institution_scope import resolve_institution_request, unresolved_institution_reference, folded


def documents():
    return [{'doc_id': doc, 'items': [{'page': 1, 'content': title,
             'metadata': {'institution': title, 'document_type': 'regulation'}}]} for doc, title in [
        ('north', 'TRƯỜNG ĐẠI HỌC SAO BẮC'), ('south', 'TRƯỜNG ĐẠI HỌC MÂY NAM')]]


@pytest.mark.parametrize('question', [
    'Sinh viên Đại học Sao Bắc thực hiện đề tài ở trường nước ngoài được bảo vệ ở đó không?',
    'Đại học Sao Bắc có công nhận tín chỉ từ trường đại học nước ngoài không?',
    'Đại học Sao Bắc có nhận kết quả của trường trong nước không?',
    'Tốt nghiệp đại học ngành phù hợp thì học thạc sĩ ở Đại học Sao Bắc thế nào?',
    'Người có bằng đại học chuyên ngành phù hợp học tại Đại học Sao Bắc được miễn môn nào?',
    'Sinh vien Dai hoc Sao Bac hoc o truong nuoc ngoai duoc cong nhan tin chi khong?',
    'Tot nghiep dai hoc nganh phu hop thi hoc thac si o Dai hoc Sao Bac the nao?',
    'Does Đại học Sao Bắc accept credits from a foreign university?',
    'Does Đại học Sao Bắc recognize credits from a university abroad?',
])
def test_generic_description_preserves_known_source_and_original_question(question):
    for question in [question, unicodedata.normalize('NFD', question)]:
        result = resolve_institution_request(question, documents())
        assert not result.needs_clarification
        assert result.doc_ids == {'north'}
        def without_owner(value):
            return folded(value).replace('truong dai hoc sao bac', 'SOURCE').replace('dai hoc sao bac', 'SOURCE')
        assert without_owner(result.question) == without_owner(question)
        assert not unresolved_institution_reference(question, documents())


@pytest.mark.parametrize('question', [
    'Đại học Sao Bắc và trường nước ngoài Trường Đại học Biển Tím có cùng quy tắc không?',
    'Người tốt nghiệp đại học ngành phù hợp ở Trường Đại học Biển Tím cần điều kiện gì?',
    'Đại học Sao Bắc và Trường Nước Xanh có chính sách gì?',
    'Does Đại học Sao Bắc recognize credits from a foreign university named XYZ?',
    'Trường nước ngoài nào có cùng quy định với trường XYZ?',
    'Đại học Sao Bắc và trường nước ngoài XYZ có cùng quy định không?',
    'Does Đại học Sao Bắc recognize credits from a university abroad XYZ?',
])
def test_unknown_named_institution_after_generic_description_is_still_blocked(question):
    result = resolve_institution_request(question, documents())
    assert result.needs_clarification and result.unknown_name


def test_generic_description_alone_does_not_pick_a_selected_school():
    result = resolve_institution_request('Trường nước ngoài cho chuyển tín chỉ thế nào?', documents())
    assert result.needs_clarification and not result.doc_ids


def test_literal_source_name_is_not_erased_by_degree_heuristic():
    from campusai.retrieval.identity_nouns import mask_generic_institution_prefixes
    question = 'Tại đại học ngành kỹ thuật, thời gian đào tạo là bao lâu?'
    assert mask_generic_institution_prefixes(question, ['Đại học Ngành Kỹ thuật']) == question


@pytest.mark.parametrize('question', [
    'Does Đại học Sao Bắc recognize credits from a university abroad named XYZ?',
    'Does Đại học Sao Bắc recognize credits from a university overseas called XYZ?',
])
def test_explicit_name_after_location_remains_unresolved(question):
    result = resolve_institution_request(question, documents())
    assert result.needs_clarification and result.unknown_name


@pytest.mark.parametrize('question', [
    'Sinh viên AXU thực hiện khóa luận ở trường nước ngoài được bảo vệ ở đó không?',
    'Tốt nghiệp đại học ngành phù hợp thì học thạc sĩ AXU thế nào?',
])
def test_verified_alias_can_route_after_generic_phrase(tmp_path, question):
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.service import CampusAIQueryService
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.retrieval.institution_scope import institution_alias_candidates
    docs = documents()
    chosen = next(c for c in institution_alias_candidates(docs) if c['doc_ids'] == ('north',))
    class ControlledIdentity:
        calls = 0
        def generate_json(self, prompt, **kwargs):
            self.calls += 1
            assert 'reference' in kwargs['schema']['required']
            return {'status': 'confirmed', 'candidate_id': chosen['candidate_id'],
                    'match_type': 'established_alias', 'reference': 'AXU'}
    model = ControlledIdentity()
    service = CampusAIQueryService(HybridRetriever(tmp_path), GroundedAnswerGenerator(model),
                                   confirm_institution_scope=True)
    try:
        result = service._resolve_institution_alias(question, docs, [])
        assert result.doc_ids == {'north'} and not result.needs_clarification
        assert folded(result.question).replace(folded(chosen['name']), 'axu') == folded(question)
        assert model.calls == 1
    finally:
        service.close()


@pytest.mark.parametrize('question', [
    'Quy định tín chỉ ở Đại học Sao Bắc có giống quy tắc của học viên thạc sĩ AXU không?',
    'Compare credits at Đại học Sao Bắc with the rules for graduate students at AXU.',
    'Quy định tín chỉ ở Đại học Sao Bắc có giống quy tắc của học viên thạc sĩ axu không?',
])
def test_comparison_does_not_silently_drop_unresolved_second_school(tmp_path, question):
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.service import CampusAIQueryService
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.retrieval.institution_scope import institution_alias_candidates
    docs = documents()
    chosen = next(c for c in institution_alias_candidates(docs) if c['doc_ids'] == ('south',))
    unresolved = resolve_institution_request(question, docs)
    assert unresolved.needs_clarification
    class ControlledIdentity:
        calls = 0
        def generate_json(self, prompt, **kwargs):
            self.calls += 1
            assert 'axu' in prompt.casefold()
            answer = {'status': 'confirmed', 'candidate_id': chosen['candidate_id'],
                      'match_type': 'established_alias'}
            if 'reference' in kwargs['schema']['required']:
                answer['reference'] = 'AXU' if 'AXU' in question else 'axu'
            return answer
    model = ControlledIdentity()
    service = CampusAIQueryService(HybridRetriever(tmp_path), GroundedAnswerGenerator(model),
                                   confirm_institution_scope=True)
    try:
        result = service._resolve_institution_alias(question, docs, [])
        assert result.doc_ids == {'north', 'south'} and not result.needs_clarification
        assert model.calls == 1
    finally:
        service.close()


@pytest.mark.parametrize('subject', ['GPA', 'CPA', 'IELTS', 'MBA', 'MSc', 'PhD', 'khoa Toán', 'ngành Toán', 'nam'])
def test_academic_role_attributes_do_not_manufacture_another_school(subject):
    question = f'Quy định ở Đại học Sao Bắc có giống với học viên {subject} không?'
    result = resolve_institution_request(question, documents())
    assert not result.needs_clarification
    assert result.doc_ids == {'north'}


def test_declined_comparison_identity_cannot_return_only_first_school(tmp_path):
    from campusai.rag.grounding import GroundedAnswerGenerator
    from campusai.rag.service import CampusAIQueryService
    from campusai.retrieval.hybrid import HybridRetriever
    class UnknownIdentity:
        def generate_json(self, prompt, **kwargs):
            return {'status':'unknown', 'candidate_id':'none', 'match_type':'none'}
    service = CampusAIQueryService(HybridRetriever(tmp_path), GroundedAnswerGenerator(UnknownIdentity()),
                                   confirm_institution_scope=True)
    try:
        result = service._resolve_institution_alias(
            'Quy định tín chỉ ở Đại học Sao Bắc có giống học viên thạc sĩ AXU không?', documents(), [])
        assert result.needs_clarification and not result.doc_ids
    finally:
        service.close()
