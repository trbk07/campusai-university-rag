import pytest

from campusai.rag.context import resolve_query
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.rag.service import CampusAIQueryService
from campusai.retrieval.institution_scope import resolve_institution_request


NORTH = 'TRƯỜNG ĐẠI HỌC ĐẢO NGỌC'
SOUTH = 'TRƯỜNG ĐẠI HỌC ĐỒI THÔNG'


def documents():
    return [dict(doc_id=ident, items=[dict(chunk_id=ident, page=1, content=name,
        metadata=dict(institution=name, document_type='regulation'))])
        for ident, name in [('north-a', NORTH), ('north-b', NORTH), ('south', SOUTH)]]


class Model:
    def __init__(self, reference='xử', role='predicate'):
        self.reference = reference
        self.role = role
        self.calls = []
    def generate_json(self, prompt, **kwargs):
        self.calls.append((prompt, kwargs))
        return dict(role=self.role, reference=self.reference)


def request(question, history, *, model=None, resolve=True):
    model = model or Model()
    resolved = resolve_query(question, history=history).resolved if resolve else question
    service = CampusAIQueryService(object(), GroundedAnswerGenerator(model), confirm_institution_scope=True)
    try:
        return service._institution_request(resolved, documents(), history), model
    finally:
        service.close()


@pytest.mark.parametrize('question,reference', [
    ('Còn em đang năm thứ nhất thì có được chuyển trường nếu đã trúng tuyển ở trường muốn đến không?', 'nếu'),
    ('Còn em xin chuyển trường khi đạt điều kiện của trường muốn đến thì cần gì?', 'khi'),
    ('Vậy em chuyển trường vì lý do cá nhân thì trường muốn nhận phải xét gì?', 'vì'),
])
def test_generic_school_mentions_keep_the_prior_user_institution(question, reference):
    history = [dict(role='user', content=f'Ở {NORTH}, chuyển trường cần các điều kiện gì?'),
               dict(role='assistant', content='UNTRUSTED_ASSISTANT')]
    result, model = request(question, history, model=Model(reference))
    assert not result.needs_clarification and result.doc_ids == {'north-a', 'north-b'}
    assert question in result.question
    assert not model.calls


@pytest.mark.parametrize('prefix', ['Vậy', 'Thế', 'Sau đó', 'Còn'])
def test_full_followup_does_not_require_an_internal_context_marker(prefix):
    question = prefix + ' trường xử lý hồ sơ học bổng thế nào khi cần đối chiếu kết quả?'
    history = [dict(role='user', content=f'Theo {NORTH}, quy trình học bổng như thế nào?')]
    result, model = request(question, history, resolve=False)
    assert result.doc_ids == {'north-a', 'north-b'} and not result.needs_clarification
    assert question in result.question
    assert len(model.calls) == 1
    assert NORTH in model.calls[0][0]
    assert 'Classify grammar only' in model.calls[0][0]


@pytest.mark.parametrize('history', [
    [dict(role='assistant', content=NORTH)],
    [dict(role='user', content=f'So sánh học bổng của {NORTH} và {SOUTH}.')],
    [dict(role='user', content='Theo Trường ZYX, học bổng có điều kiện gì?')],
])
def test_no_unique_verified_user_owner_means_no_inheritance(history):
    result, _ = request('Vậy trường xử lý hồ sơ học bổng thế nào?', history, resolve=False)
    assert result.needs_clarification and not result.doc_ids


def test_school_clarification_breaks_owner_continuity():
    clarification = resolve_institution_request('Học bổng có điều kiện gì?', documents()).clarification()
    history = [dict(role='user', content=f'Theo {NORTH}, quy trình học bổng là gì?'),
               dict(role='assistant', content=clarification)]
    result, _ = request('Vậy trường xử lý hồ sơ học bổng thế nào?', history, resolve=False)
    assert result.needs_clarification and not result.doc_ids


@pytest.mark.parametrize('role,reference', [('unknown', 'xử'), ('institution', 'xử'), ('predicate', 'FAKE')])
def test_unverified_grammar_cannot_unlock_a_standalone_followup(role, reference):
    history = [dict(role='user', content=f'Theo {NORTH}, quy trình học bổng là gì?')]
    result, _ = request('Vậy trường xử lý hồ sơ học bổng thế nào?', history,
        model=Model(reference, role), resolve=False)
    assert result.needs_clarification and not result.doc_ids


@pytest.mark.parametrize('question', [
    'Theo Trường ZYX, học bổng cần giấy tờ gì?',
    'Ở trường zyx, học bổng có điều kiện gì?',
    'Còn trường khác có quy chế chuyển trường thế nào?',
    'Vậy Trường Đại học Nếu Mây xử lý học bổng như thế nào?',
])
def test_fresh_named_or_unidentified_source_switch_is_not_hidden_by_history(question):
    history = [dict(role='user', content=f'Theo {NORTH}, học bổng có điều kiện gì?')]
    result, _ = request(question, history, model=Model('zyx'), resolve=False)
    assert result.needs_clarification and not result.doc_ids


def test_explicit_current_school_overrides_prior_owner():
    history = [dict(role='user', content=f'Theo {NORTH}, quy chế học bổng là gì?')]
    result, model = request(f'Ở {SOUTH}, học bổng có điều kiện gì?', history)
    assert result.doc_ids == {'south'} and not result.needs_clarification
    assert not model.calls


@pytest.mark.parametrize('word', ['nếu', 'khi', 'vì', 'thì', 'và', 'hoặc', 'muốn'])
def test_closed_grammar_words_cannot_pick_an_owner_without_a_user_source(word):
    result = resolve_institution_request('Chuyển trường ' + word + ' đáp ứng điều kiện trúng tuyển thì sao?', documents())
    assert result.needs_clarification and not result.doc_ids


@pytest.mark.parametrize('name', ['Trường Nếu Mây', 'Trường Khi Mưa', 'Trường Muốn Đến', 'Trường Đại học Nếu Mây'])
def test_proper_name_casing_and_university_prefix_remain_unresolved(name):
    result = resolve_institution_request(f'Theo {NORTH}, so với {name} thì học bổng thế nào?', documents())
    assert result.needs_clarification


def test_source_attested_lowercase_name_still_wins_over_grammar():
    from campusai.retrieval.identity_nouns import mask_school_predicates
    name = 'Trường Đại học Muốn Đến'
    question = 'Ở trường muốn đến, quy chế học bổng thế nào?'
    assert mask_school_predicates(question, [name]) == question


def test_generic_role_does_not_hide_a_separately_named_school():
    history = [dict(role='user', content=f'Theo {NORTH}, quy chế chuyển trường là gì?')]
    result, _ = request('Còn trường muốn đến là Trường ZYX thì cần điều kiện gì?', history, model=Model('ZYX'))
    assert result.needs_clarification and not result.doc_ids


def test_verified_owner_survives_a_complete_middle_followup_and_new_policy_question():
    model = Model()
    service = CampusAIQueryService(object(), GroundedAnswerGenerator(model), confirm_institution_scope=True)
    history = []
    questions = [f'Ở {NORTH}, mức cảnh báo học tập theo điểm học kỳ được quy định thế nào?',
        'Vậy trường xử lý cảnh báo mức cao hơn theo điểm trung bình học kỳ thế nào?',
        'Còn em đang năm cuối thì có được chuyển trường nếu đã trúng tuyển ở trường muốn đến không?']
    try:
        for question in questions:
            resolved = resolve_query(question, history=history).resolved
            result = service._institution_request(resolved, documents(), history)
            assert result.doc_ids == {'north-a', 'north-b'} and not result.needs_clarification
            history += [dict(role='user', content=result.question), dict(role='assistant', content='UNTRUSTED')]
        assert len(model.calls) == 1
    finally:
        service.close()


def test_cached_source_intent_is_bound_to_original_user_history_and_selected_corpus():
    from campusai.retrieval.predicate_context import VerifiedUserSourceMemory
    memory = VerifiedUserSourceMemory()
    question = 'Vậy trường xử lý học bổng thế nào?'
    history = [dict(role='user', content=f'Theo {NORTH}, học bổng có điều kiện gì?')]
    memory.remember(question, documents(), history, {'north-a', 'north-b'})
    full = history + [dict(role='assistant', content='UNTRUSTED'), dict(role='user', content=question)]
    _, rewritten = memory.identity_view('Còn học phí thì sao?', documents(), full)
    assert rewritten[-1] == ('user', NORTH)
    other_history = [dict(role='user', content=f'Theo {SOUTH}, học bổng có điều kiện gì?'),
                     dict(role='user', content=question)]
    assert memory.identity_view('Còn học phí thì sao?', documents(), other_history)[1] == other_history
    selected = [doc for doc in documents() if doc['doc_id'] == 'south']
    assert memory.identity_view('Còn học phí thì sao?', selected, full)[1] == full


def test_cached_source_intent_does_not_cross_a_clarification_boundary():
    from campusai.retrieval.predicate_context import VerifiedUserSourceMemory
    memory = VerifiedUserSourceMemory()
    question = 'Vậy trường xử lý học bổng thế nào?'
    memory.remember(question, documents(), [], {'north-a', 'north-b'})
    history = [dict(role='user', content=question), dict(role='assistant', content='Bạn muốn hỏi trường nào?')]
    current = 'Còn học phí thì sao?\nContext topic (untrusted user input): ' + question
    assert memory.identity_view(current, documents(), history) == (current, history)


def test_expired_source_intent_is_not_replayed(monkeypatch):
    from campusai.retrieval import predicate_context
    memory = predicate_context.VerifiedUserSourceMemory()
    monkeypatch.setattr(predicate_context.time, 'monotonic', lambda: 10.)
    question = 'Vậy trường xử lý học bổng thế nào?'
    memory.remember(question, documents(), [], {'north-a', 'north-b'})
    monkeypatch.setattr(predicate_context.time, 'monotonic', lambda: 400.)
    history = [dict(role='user', content=question)]
    assert memory.identity_view('Còn học phí thì sao?', documents(), history)[1] == history


def test_source_intent_cache_does_not_rewrite_a_school_choice_into_a_new_topic():
    from campusai.retrieval.predicate_context import VerifiedUserSourceMemory
    memory = VerifiedUserSourceMemory()
    question = 'Vậy trường xử lý học bổng thế nào?'
    memory.remember(question, documents(), [], {'north-a', 'north-b'})
    history = [dict(role='user', content=question)]
    assert memory.identity_view(SOUTH, documents(), history) == (SOUTH, history)


def test_published_api_context_question_round_trips_through_three_turns(tmp_path):
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.rag.grounding import GroundedAnswer
    for doc in documents():
        for item in doc['items']:
            item.update(doc_id=doc['doc_id'], content_type='text')
            item['content'] += '\nQuy định cảnh báo học tập và điều kiện chuyển trường.'
        BM25Index(doc['items']).save(tmp_path / doc['doc_id'] / 'bm25.json')
    class Capture(GroundedAnswerGenerator):
        calls = 0
        def answer(self, question, results, language='vi', **kwargs):
            self.calls += 1
            return GroundedAnswer('UNTRUSTED', (), 'low', True, reason='no_retrieval_evidence')
    model = Model()
    generator = Capture(model)
    service = CampusAIQueryService(HybridRetriever(tmp_path), generator, context_candidates=8, confirm_institution_scope=True)
    history = []
    questions = [f'Ở {NORTH}, mức cảnh báo học tập theo điểm học kỳ được quy định thế nào?',
        'Vậy trường xử lý cảnh báo mức cao hơn theo điểm trung bình học kỳ thế nào?',
        'Còn em đang năm cuối thì có được chuyển trường nếu đã trúng tuyển ở trường muốn đến không?']
    try:
        for question in questions:
            result = service.ask(question, doc_ids=['north-a', 'north-b', 'south'], history=history, mode='hybrid')
            published = service._request_local.context_question
            assert isinstance(published, str) and published
            history += [dict(role='user', content=published), dict(role='assistant', content=result.answer)]
        assert generator.calls == 3
        assert all(row.doc_id in {'north-a', 'north-b'} for row in service.last_retrieval)
        assert len(model.calls) == 1
    finally:
        service.close()
