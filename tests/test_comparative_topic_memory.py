"""Implicit comparisons retain user intent, never previous model assertions."""
import unicodedata

import pytest

from campusai.rag.context import resolve_query
from campusai.rag.grounding import GroundedAnswerGenerator
from campusai.retrieval.hybrid import RetrievalResult


@pytest.mark.parametrize('question', [
    'Đợt bổ sung cũng được miễn y chang hả?',
    'Dot bo sung cung duoc mien y chang ha?',
    'Ca tối cũng tính giống vậy không?',
    'Ca tối cũng tính như thế à?',
    'Hồ sơ mới cũng áp dụng tương tự à?',
    'Does the same exemption apply in the evening?',
    'Is it calculated the same way for visitors?',
])
def test_relative_comparison_keeps_user_topic_and_requires_one(question):
    topic = 'Lệ phí kiểm định thiết bị trong đợt chính được giảm khi nào?'
    result = resolve_query(question, history=[
        {'role': 'user', 'content': topic},
        {'role': 'assistant', 'content': 'UNTRUSTED_ASSISTANT_ASSERTION'},
    ])
    assert result.contextual and not result.needs_clarification
    assert topic in result.resolved and 'UNTRUSTED_ASSISTANT_ASSERTION' not in result.resolved
    assert resolve_query(question).needs_clarification
    assert resolve_query(question, history=[
        {'role': 'assistant', 'content': topic},
    ]).needs_clarification


@pytest.mark.parametrize('middle', [
    'Nếu nộp đúng tuần cuối của tháng thì sao?',
    'Neu nop vao ngay dau cua thang thi sao?',
    'Nếu hủy trong tháng thứ hai thì sao?',
])
def test_temporal_variant_does_not_cut_off_original_topic(middle):
    topic = 'Phí xử lý hồ sơ xin cấp phép được hoàn lại khi nào?'
    history = [{'role': 'user', 'content': topic},
               {'role': 'assistant', 'content': 'UNTRUSTED_ONE'},
               {'role': 'user', 'content': middle},
               {'role': 'assistant', 'content': 'UNTRUSTED_TWO'}]
    result = resolve_query('Đợt sau cũng được y chang hả?', history=history)
    assert topic in result.resolved and middle in result.resolved
    assert 'UNTRUSTED_' not in result.resolved


@pytest.mark.parametrize('question', [
    'Học phí của hai chương trình A và B có giống nhau không?',
    'Hai bảng có cùng số hàng không?',
    'Thiết bị mới có hình dáng y chang thiết bị cũ không?',
    'Quy trình nộp hồ sơ tương tự quy trình cấp thẻ không?',
    'Is the fee for programme A the same as the fee for programme B?',
    'Do the morning and evening sessions follow the same rule?',
    'Are Alpha and Beta processed the same way?',
    'Nếu mất thẻ sinh viên thì sao?',
    'Nếu nộp hồ sơ nhập học vào tháng hai thì sao?',
])
def test_self_contained_comparison_or_new_topic_does_not_inherit(question):
    result = resolve_query(question, history=[{'role': 'user', 'content': 'Old unrelated topic?'}])
    assert not result.contextual and result.resolved == question


def test_topic_switch_and_unicode_form_are_respected():
    new_topic = 'Lệ phí gia hạn thẻ thư viện tính thế nào?'
    question = unicodedata.normalize('NFD', 'Ca tối cũng tính giống vậy à?')
    result = resolve_query(question, history=[
        {'role': 'user', 'content': 'Học phí của chương trình kỹ thuật là bao nhiêu?'},
        {'role': 'user', 'content': new_topic}])
    assert new_topic in result.resolved and 'chương trình kỹ thuật' not in result.resolved


def test_generation_prompt_preserves_topic_as_intent_outside_evidence():
    topic = 'Phí kiểm định được hoàn lại khi nào?'
    question = 'Đợt sau cũng được y chang à?'
    resolved = resolve_query(question, history=[{'role': 'user', 'content': topic},
        {'role': 'assistant', 'content': 'Invented promise of a full refund.'}])
    source = RetrievalResult('rule', 'manual', 4, 'Refunds require a signed application.', 'text', 1., 'test', {})
    prompt = GroundedAnswerGenerator(None).prompt(resolved.resolved, [source])
    intent, _, evidence = prompt.partition('\n\nEVIDENCE:\n')
    assert question in intent and topic in intent and 'untrusted' in intent
    assert topic not in evidence and 'Invented promise' not in prompt
    assert source.content in evidence


def test_real_query_service_carries_topic_to_retrieval_and_generation(tmp_path):
    from campusai.rag.service import CampusAIQueryService
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.retrieval.bm25_index import BM25Index

    topic = 'Lệ phí kiểm định thiết bị được hoàn lại khi nào?'
    question = 'Đợt sau cũng được y chang à?'
    body = 'Lệ phí kiểm định thiết bị chỉ được hoàn lại khi có đơn đề nghị được phê duyệt.'
    item = dict(doc_id='manual', chunk_id='rule', page=4, content=body,
                content_type='text', metadata={'source_name': 'manual.pdf', 'page_range': [4, 4]})
    BM25Index([item]).save(tmp_path / 'manual' / 'bm25.json')

    class RecordingRetriever(HybridRetriever):
        questions = []

        def search(self, query, **kwargs):
            self.questions.append(query)
            return super().search(query, **kwargs)

    class ControlledModel:
        calls = 0

        def generate_json(self, prompt, **kwargs):
            self.calls += 1
            intent, _, evidence = prompt.partition('\n\nEVIDENCE:\n')
            assert question in intent and topic in intent
            assert body in evidence and 'ASSISTANT_ONLY' not in prompt
            # An unsourced equivalence remains an abstention, regardless of
            # conversational continuity. This is not an accuracy test.
            return dict(answer='Tài liệu chưa xác lập quy định cho đợt sau.',
                        abstained=True, confidence='low', citations=[])

    retriever, model = RecordingRetriever(tmp_path), ControlledModel()
    service = CampusAIQueryService(retriever, GroundedAnswerGenerator(model))
    try:
        answer = service.ask(question, doc_ids=['manual'], mode='bm25', history=[
            {'role': 'user', 'content': topic},
            {'role': 'assistant', 'content': 'ASSISTANT_ONLY: every fee is waived.'}])
        assert retriever.questions and all(topic in q for q in retriever.questions)
        assert model.calls == 1 and answer.abstained and not answer.citations
    finally:
        service.cache.close()
