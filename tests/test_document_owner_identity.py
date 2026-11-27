import pytest

from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.service import CampusAIQueryService
from campusai.retrieval.hybrid import HybridRetriever
from campusai.retrieval.institution_scope import institution_alias_candidates, resolve_institution_request


def documents():
    return [{'doc_id': key, 'items': [{'page': 1, 'content': name,
             'metadata': {'institution': name, 'source': 'AXU-programme.pdf'}}]}
            for key, name in [('north', 'TRƯỜNG ĐẠI HỌC SAO BẮC'),
                              ('south', 'TRƯỜNG ĐẠI HỌC MÂY NAM')]]


@pytest.fixture
def identity_service(tmp_path):
    docs = documents()
    candidate = next(c for c in institution_alias_candidates(docs) if c['doc_ids'] == ('north',))

    class Identity:
        calls = 0
        payload = {'status': 'confirmed', 'candidate_id': candidate['candidate_id'],
                   'match_type': 'established_alias', 'reference': 'AXU'}

        def generate_json(self, prompt, **kwargs):
            self.calls += 1
            assert 'Never answer an academic question' in prompt
            assert 'reference' in kwargs['schema']['required']
            if isinstance(self.payload, Exception):
                raise self.payload
            return self.payload

    model = Identity()
    service = CampusAIQueryService(HybridRetriever(tmp_path), GroundedAnswerGenerator(model),
                                  confirm_institution_scope=True)
    yield service, model, docs
    service.close()


@pytest.mark.parametrize('label', ['CTĐT AXU', 'chương trình đào tạo AXU', 'curriculum AXU'])
def test_document_owner_acronym_requests_identity_confirmation(identity_service, label):
    service, model, docs = identity_service
    question = f'Theo {label} ban hành tháng 8/2031, mã số ngành được in là gì?'
    result = service._resolve_institution_alias(question, docs, [])
    assert result.doc_ids == {'north'} and not result.needs_clarification
    assert model.calls == 1
    again = service._resolve_institution_alias(question, docs, [])
    assert again.doc_ids == {'north'} and model.calls == 1


@pytest.mark.parametrize('status', ['unknown', 'ambiguous', 'unavailable', 'bad_candidate', 'bad_reference'])
def test_optional_identity_cannot_narrow_without_valid_confirmation(identity_service, status):
    from campusai.llm.client import LLMError
    service, model, docs = identity_service
    question = 'Theo CTĐT AXU, mã số ngành được in là gì?'
    before = resolve_institution_request(question, docs)
    if status == 'unavailable':
        model.payload = LLMError('temporarily unavailable')
    elif status in {'unknown', 'ambiguous'}:
        model.payload = dict(status=status, candidate_id='none', match_type='none', reference='')
    else:
        model.payload = {**model.payload, **({'candidate_id': 'unselected'} if status == 'bad_candidate'
                                          else {'reference': 'ngành'})}
    result = service._resolve_institution_alias(question, docs, [])
    assert result == before
    assert model.calls == 1


@pytest.mark.parametrize('question', [
    'Mã số ngành được in là gì?',
    'Theo CTĐT, mã số ngành được in là gì?',
    'Theo CTĐT HTTT, mã số ngành được in là gì?',
    'Theo curriculum API, mã số ngành được in là gì?',
    'Theo CTĐT AXU và CTĐT BYU, mã số ngành được in là gì?',
    'Theo CTĐT AXU và BYU, mã số ngành được in là gì?',
    'Theo curriculum AXU/BYU, mã số ngành được in là gì?',
    'Trong ví dụ "CTĐT AXU", mã số ngành là gì?',
    'Theo CTĐT Đại học Sao Bắc, mã số ngành được in là gì?',
])
def test_document_labels_do_not_guess_an_institution(identity_service, question):
    service, model, docs = identity_service
    before = resolve_institution_request(question, docs)
    result = service._resolve_institution_alias(question, docs, [])
    assert result == before and model.calls == 0
