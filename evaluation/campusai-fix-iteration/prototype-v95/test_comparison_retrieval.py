"""Retrieval topic projection must preserve policy constraints and raw input."""
import pytest
import json
from pathlib import Path
from campusai.rag.service import retrieval_query
from campusai.rag.source_windows import registration_evidence
from campusai.rag.context import resolve_query
from campusai.rag.source_windows import verbatim_window


def schools():
    return [{'doc_id': ident, 'items': [{'page': 1, 'content': label,
        'metadata': {'institution': label}}]} for ident, label in [
        ('one', 'TRƯỜNG ĐẠI HỌC CÔNG NGHỆ SAO BẮC'),
        ('two', 'TRƯỜNG ĐHKT MÂY NAM 12')]]


def test_explicit_comparison_search_uses_policy_topic_without_owner_names():
    question = ('So sánh Trường Đại học Công nghệ Sao Bắc với Trường Đại học Kỹ thuật Mây Nam 12: '
        'kỳ không phải cuối khóa có tỷ lệ tối thiểu và tối đa ra sao?')
    result = retrieval_query(question, documents=schools())
    assert 'Sao Bắc' not in result and 'Mây Nam' not in result
    assert 'Đại học Kỹ thuật' not in result
    assert 'kỳ không phải cuối khóa có tỷ lệ tối thiểu và tối đa ra sao?' in result
    assert question.endswith('tối đa ra sao?')


def test_source_number_removed_but_hypothetical_operands_unchanged():
    question = 'Tại Trường Đại học Kỹ thuật Mây Nam 12, nợ 12 tín chỉ và N bằng 2M thì sao?'
    result = retrieval_query(question, documents=schools())
    assert 'Mây Nam 12' not in result and 'Đại học Kỹ thuật' not in result
    assert 'nợ 12 tín chỉ và N bằng 2M' in result


def test_unknown_owner_is_not_erased():
    question = 'Trường Đại học Biển Tím có điều kiện gì?'
    assert retrieval_query(question, documents=schools()) == question


def test_documents_are_required_to_remove_identity():
    question = 'Trường Đại học Công nghệ Sao Bắc có điều kiện gì?'
    assert retrieval_query(question) == question


def test_topic_history_keeps_definition_and_boundaries():
    question = ('Mây Nam 12 có khác không?\nContext topic (untrusted user input): '
        'Tại Trường Đại học Công nghệ Sao Bắc, N là tín chỉ tích lũy, M là tín chỉ trung bình năm; '
        'năm thứ ba có 2M <= N < 3M không?')
    result = retrieval_query(question, documents=schools())
    assert 'Sao Bắc' not in result and 'Mây Nam' not in result
    assert 'N là tín chỉ tích lũy, M là tín chỉ trung bình năm' in result
    assert '2M <= N < 3M' in result


@pytest.mark.parametrize('question', [
    'Môn Công nghệ Sao Bắc thuộc chương trình nào?',
    'Trường dữ liệu tên Sao Bắc có bắt buộc nhập không?',
])
def test_common_topic_fragment_does_not_equal_complete_owner_name(question):
    # A partial topic may match fuzzy routing terms. It must not be removed
    # as an identity without a full literal name or institution prefix.
    result = retrieval_query(question, documents=schools())
    assert result == question


def policy_doc(body, ident='owner', chunk='rule'):
    return {'doc_id': ident, 'items': [{'chunk_id': chunk, 'page': 11,
        'content': body, 'metadata': {}}]}


RATIO_QUERY = 'Kỳ không phải cuối khóa, khung tín chỉ tối thiểu và tối đa theo tỷ lệ là gì?'
RATIO_RULE = ('Khối lượng học tập trong mỗi học kỳ:\n'
    'a) Khối lượng tối thiểu không ít hơn 5/6 khối lượng trung bình một học kỳ '
    'theo kế hoạch học tập chuẩn (trừ học kỳ cuối khóa);\n'
    'b) Khối lượng tối đa không vượt quá 7/6 khối lượng trung bình một học kỳ '
    'theo kế hoạch học tập chuẩn.')


def test_relative_registration_limits_are_retrieved_with_their_exception():
    result = registration_evidence(RATIO_QUERY, [policy_doc(RATIO_RULE)])
    assert len(result) == 1 and result[0].content == RATIO_RULE
    assert result[0].chunk_id == 'rule' and result[0].doc_id == 'owner'
    assert '(trừ học kỳ cuối khóa)' in result[0].content


def test_fractional_registration_alternatives_are_not_reduced_to_earliest_value():
    first = policy_doc(RATIO_RULE)
    first['items'] += policy_doc(RATIO_RULE.replace('5/6', '3/5'), chunk='alternative')['items']
    first['items'][-1]['page'] = 19
    assert {r.chunk_id for r in registration_evidence(RATIO_QUERY, [first])} == {'rule', 'alternative'}


@pytest.mark.parametrize('body', [
    'Khối lượng học tập mỗi học kỳ có lệ phí tối đa bằng 7/6 học phí trung bình một năm.',
    'Khối lượng học tập: tối thiểu 5/0 khối lượng trung bình một học kỳ theo kế hoạch học tập chuẩn.',
    'Khối lượng học tập mỗi học kỳ có tối thiểu 5/6 số sinh viên bỏ phiếu tán thành.',
])
def test_unrelated_or_invalid_ratios_are_not_registration_limits(body):
    assert registration_evidence(RATIO_QUERY, [policy_doc(body)]) == []


def test_ratio_field_recall_does_not_answer_an_unrelated_credit_question():
    assert registration_evidence('Học phí cho 12 tín chỉ là bao nhiêu?', [policy_doc(RATIO_RULE)]) == []


@pytest.mark.parametrize('reference', ['vừa nêu', 'đã nêu', 'nêu trên'])
def test_stated_rule_chain_keeps_the_original_user_definition(reference):
    initial = 'N là tín chỉ tích lũy, M là tín chỉ trung bình năm; xếp trình độ năm thứ hai ra sao?'
    followup = f'N bằng đúng 2M có còn ở năm thứ hai theo quy tắc {reference} không?'
    history = [{'role': 'user', 'content': 'Học phí đóng ở đâu?'},
               {'role': 'assistant', 'content': 'Old unrelated answer.'},
               {'role': 'user', 'content': initial},
               {'role': 'assistant', 'content': 'Untrusted formula: N = 999.'},
               {'role': 'user', 'content': followup},
               {'role': 'assistant', 'content': 'Another untrusted answer.'}]
    result = resolve_query('Còn quy tắc năm thứ ba đó ở trường khác có giống không?', history=history)
    assert not result.needs_clarification
    assert initial in result.resolved and followup in result.resolved
    assert 'Học phí' not in result.resolved and '999' not in result.resolved


@pytest.mark.parametrize('question', [
    'Điều kiện theo quy tắc vừa nêu có áp dụng không?',
    'Does the rule just stated apply?',
    'Does the rule stated above apply?',
])
def test_stated_rule_without_antecedent_requires_clarification(question):
    assert resolve_query(question).needs_clarification


def test_stated_rule_reference_does_not_keep_history_across_new_subject():
    history = [{'role': 'user', 'content': 'N là tín chỉ tích lũy, xếp năm thứ ba ra sao?'},
               {'role': 'assistant', 'content': 'Old answer.'},
               {'role': 'user', 'content': 'Điều kiện công nhận bằng thạc sĩ là gì?'}]
    result = resolve_query('Theo quy tắc vừa nêu, hồ sơ cần gì?', history=history)
    assert 'thạc sĩ' in result.resolved and 'tín chỉ tích lũy' not in result.resolved


@pytest.mark.parametrize('source_count', [3, 5, 6])
@pytest.mark.parametrize('check', ['coverage', 'rank'])
def test_comparison_exposes_each_requested_owner_before_more_from_first_owner(tmp_path, source_count, check):
    from campusai.retrieval.bm25_index import BM25Index
    from campusai.retrieval.hybrid import HybridRetriever
    from campusai.rag.service import CampusAIQueryService
    from campusai.rag.grounding import GroundedAnswerGenerator, GroundedAnswer
    labels = ['TRƯỜNG ĐẠI HỌC SAO BẮC', 'TRƯỜNG ĐẠI HỌC MÂY NAM',
              'TRƯỜNG ĐẠI HỌC BIỂN TÍM', 'TRƯỜNG ĐẠI HỌC SÔNG ĐỎ',
              'TRƯỜNG ĐẠI HỌC NÚI XANH', 'TRƯỜNG ĐẠI HỌC ĐỒNG VÀNG'][:source_count]
    selected = [str(i) for i in range(source_count)]
    for ident, label in zip(selected, labels):
        BM25Index([{'chunk_id': f'{ident}-{i}', 'doc_id': ident, 'page': i + 1,
            'content': label + '\nQuy tắc kiểm tra hồ sơ học bổng được công bố công khai.',
            'content_type': 'text', 'metadata': {'institution': label, 'document_type': 'regulation'}}
            for i in range(4)]).save(tmp_path / ident / 'bm25.json')
    BM25Index([{'chunk_id': 'hidden', 'doc_id': 'hidden', 'page': 1,
        'content': 'Quy tắc kiểm tra hồ sơ học bổng.', 'metadata': {}}]).save(tmp_path / 'hidden/bm25.json')
    class Capture(GroundedAnswerGenerator):
        def __init__(self):
            super().__init__(None)
            self.rows = None
        def answer(self, question, results, language='vi', **kwargs):
            self.rows = results
            return GroundedAnswer('No provider.', (), 'low', True, reason='no_retrieval_evidence')
    generator = Capture()
    retriever = HybridRetriever(tmp_path)
    service = CampusAIQueryService(retriever, generator, confirm_institution_scope=True, context_candidates=8)
    try:
        service.ask('So sánh quy tắc kiểm tra hồ sơ học bổng của ' + ' và '.join(labels),
            doc_ids=selected, authorized_doc_ids=selected, mode='hybrid')
        rows = generator.rows
        assert rows and len(rows) == 8
        if check == 'coverage':
            assert {r.doc_id for r in rows[:source_count]} == set(selected)
        assert all(r.doc_id in selected for r in rows)
        if check == 'rank':
            assert [r.rank for r in rows] == list(range(1, 9))
    finally:
        service.close()


def test_requested_symbolic_year_row_survives_neighboring_grade_prose():
    noise = ('Điểm trung bình năm học được tính theo học phần; xếp loại học lực theo quy định.\n' * 20)
    rule = ('Sinh viên được xếp trình độ theo tín chỉ tích lũy P và tín chỉ trung bình năm Q:\n'
        'a) Trình độ năm thứ nhất: P < Q;\n'
        'b) Trình độ năm thứ hai: Q <= P < 2Q;\n'
        'c) Trình độ năm thứ ba: 2Q <= P < 3Q;\n'
        'd) Trình độ năm thứ tư: 3Q <= P < 4Q;')
    text = noise + rule
    question = ('Quy tắc năm thứ ba có khác không?\nContext topic (untrusted user input): '
        'P là tín chỉ tích lũy, Q là tín chỉ trung bình năm; xếp năm thứ hai ra sao?')
    result = verbatim_window(text, question, 310)
    assert 'c) Trình độ năm thứ ba: 2Q <= P < 3Q;' in result
    assert result in text and len(result) <= 310


def test_symbolic_row_alternatives_remain_literal_not_selected_by_answer_value():
    text = ('Noise about the policy.\n' * 20 +
        'a) Trình độ năm thứ ba: 2Q <= P < 3Q;\n'
        'b) Trình độ năm thứ ba: 3Q <= P < 4Q;\n' + 'Other policy.\n' * 20)
    question = 'P và Q trong quy tắc năm thứ ba có điều kiện nào?'
    result = verbatim_window(text, question, 170)
    assert '2Q <= P < 3Q' in result and '3Q <= P < 4Q' in result
    assert result in text and len(result) <= 170


def test_packed_ratio_fields_keep_complete_limits_and_exception():
    from campusai.rag.grounding import build_context
    from campusai.retrieval.hybrid import RetrievalResult
    text = RATIO_RULE + '\n' + 'Thủ tục đăng ký học phần và thông tin học kỳ.\n' * 30
    fields = registration_evidence(RATIO_QUERY, [policy_doc(text)])
    extras = [RetrievalResult(f'n{i}', 'owner', i + 1, 'Thủ tục khác.\n' * 50,
        'text', 0.5, 'hybrid', {}) for i in range(3)]
    packed = build_context([*fields, *extras], 1900, question=RATIO_QUERY, balanced=True)
    assert '7/6 khối lượng trung bình một học kỳ theo kế hoạch học tập chuẩn.' in packed
    assert '(trừ học kỳ cuối khóa)' in packed
    assert len(packed) <= 1900


@pytest.mark.parametrize('fixture', ['symbolic-packing.json', 'ratio-packing.json'])
def test_source_derived_owner_budget_retains_requested_rule_in_each_source(fixture):
    from campusai.rag.grounding import build_context
    from campusai.retrieval.hybrid import RetrievalResult
    from campusai.rag.citation_handles import evidence_handles
    data = json.loads((Path(__file__).parent / 'fixtures' / fixture).read_text(encoding='utf-8'))
    rows = [RetrievalResult(**{k: v for k, v in row.items() if k != 'effective_rank'})
            for row in data['results']]
    if fixture.startswith('ratio'):
        # Recall now supplies verified literal field anchors, rather than
        # changing the input source prose or increasing the context budget.
        docs = []
        for row in rows[:2]:
            docs.append({'doc_id': row.doc_id, 'items': [{'chunk_id': row.chunk_id,
                'page': row.page, 'content': row.content, 'metadata': row.metadata}]})
        recalled = {row.chunk_id: row for row in registration_evidence(data['question'], docs)}
        rows = [recalled.get(row.chunk_id, row) for row in rows]
    packed = build_context(rows, 8000, question=data['question'], balanced=True,
                           evidence_ids=evidence_handles(rows))
    blocks = packed.split('[EVIDENCE]')[1:]
    owners = {row.doc_id for row in rows[:2]}
    assert len(owners) == 2 and len(packed) <= 8000
    for owner in owners:
        content = ' '.join(' '.join(block.partition('content:\n')[2].split())
            for block in blocks if '\ndoc_id=' + owner + '\n' in block)
        if fixture.startswith('symbolic'):
            assert 'Trình độ năm thứ ba: 2Q ≤ P < 3Q;' in content
            assert 'gọi tắt là P' in content and 'gọi tắt là Q' in content
        else:
            assert '7/6 khối lượng trung bình một học kỳ theo kế hoạch học tập chuẩn' in content
