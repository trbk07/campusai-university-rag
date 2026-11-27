import pytest

from campusai.rag.grounding import GroundedAnswer, GroundedAnswerGenerator
from campusai.rag.service import CampusAIQueryService
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.hybrid import HybridRetriever


NORTH = 'TRƯỜNG ĐẠI HỌC SUỐI BẠC'
SOUTH = 'TRƯỜNG ĐẠI HỌC ĐỒI VÀNG'


def build(root, ident, owner, topic=True, source=None):
    bodies = ['Thời gian tối đa hoàn thành chương trình đào tạo theo kế hoạch học tập chuẩn.'] * 12 if topic else ['Lưu trữ hồ sơ hành chính sau khi cấp bằng.'] * 12
    rows = [dict(chunk_id=ident + '-' + str(i), doc_id=ident, page=i + 1,
        content=owner + '\n' + body, content_type='text',
        metadata=dict(institution=owner, source_name=source or ident + '.pdf', document_type='regulation'))
        for i, body in enumerate(bodies)]
    BM25Index(rows).save(root / ident / 'bm25.json')


class Capture(GroundedAnswerGenerator):
    def __init__(self):
        super().__init__(None)
        self.rows = None
    def answer(self, question, results, language='vi', **kwargs):
        self.rows = results
        return GroundedAnswer('No provider.', (), 'low', True, reason='no_retrieval_evidence')


def run(root, ids, question, *, authorized=None):
    retriever = HybridRetriever(root, query_cache_size=0)
    original = retriever.search
    calls = []
    def search(query, **kwargs):
        result = original(query, **kwargs)
        calls.append(dict(query=query, **kwargs))
        return result
    retriever.search = search
    capture = Capture()
    service = CampusAIQueryService(retriever, capture, context_candidates=8, confirm_institution_scope=True)
    try:
        service.ask(question, doc_ids=ids, authorized_doc_ids=authorized or ids, mode='hybrid')
        return calls, capture.rows
    finally:
        service.close()


@pytest.mark.parametrize('count', [2, 4, 9])
def test_same_institution_files_share_one_relevance_budget(tmp_path, count):
    ids = ['file-' + str(i) for i in range(count)]
    for i, ident in enumerate(ids):
        build(tmp_path, ident, NORTH, topic=i == 0)
    calls, rows = run(tmp_path, ids, 'Tại ' + NORTH + ', thời gian tối đa hoàn thành chương trình đào tạo là bao lâu?')
    assert len(calls) == 1
    assert set(calls[0]['doc_ids']) == set(ids) and calls[0]['top_k'] == 8
    assert rows and {row.doc_id for row in rows} == {ids[0]}


def test_two_institutions_share_budget_by_owner_not_pdf_count(tmp_path):
    ids = ['north-1', 'north-2', 'north-3', 'south']
    for ident in ids:
        build(tmp_path, ident, SOUTH if ident == 'south' else NORTH)
    calls, rows = run(tmp_path, ids, 'So sánh thời gian tối đa hoàn thành chương trình đào tạo của ' + NORTH + ' và ' + SOUTH + '.')
    assert len(calls) == 2
    scopes = {frozenset(call['doc_ids']): call['top_k'] for call in calls}
    assert scopes == {frozenset(ids[:3]): 4, frozenset(['south']): 4}
    assert len(rows) == 8
    assert len({NORTH if row.doc_id != 'south' else SOUTH for row in rows[:2]}) == 2
    assert [row.rank for row in rows] == list(range(1, 9))


def test_explicitly_named_two_files_keep_document_coverage_even_with_one_owner(tmp_path):
    build(tmp_path, 'rules', NORTH, source='study-rules.pdf')
    build(tmp_path, 'process', NORTH, source='review-workflow.pdf')
    calls, rows = run(tmp_path, ['rules', 'process'],
        'Trong study-rules.pdf và review-workflow.pdf, thời gian tối đa hoàn thành chương trình đào tạo được nêu thế nào?')
    assert {frozenset(call['doc_ids']) for call in calls} == {frozenset(['rules']), frozenset(['process'])}
    assert {row.doc_id for row in rows[:2]} == {'rules', 'process'}


def test_same_owner_group_does_not_add_an_unselected_document(tmp_path):
    build(tmp_path, 'selected', NORTH)
    build(tmp_path, 'hidden', NORTH)
    calls, rows = run(tmp_path, ['selected'], 'Tại ' + NORTH + ', thời gian tối đa hoàn thành chương trình đào tạo là bao lâu?')
    assert calls and all(set(call['doc_ids']) == {'selected'} for call in calls)
    assert rows and all(row.doc_id == 'selected' for row in rows)


def test_distinct_numbered_schools_remain_separate_owners(tmp_path):
    from campusai.retrieval.institution_scope import institution_retrieval_groups
    first, second = NORTH + ' 1', NORTH + ' 2'
    documents = [dict(doc_id=ident, items=[dict(page=1, content=label, metadata=dict(institution=label))])
                 for ident, label in [('one', first), ('two', second)]]
    groups = institution_retrieval_groups('So sánh ' + first + ' và ' + second, documents, ['one', 'two'])
    assert {frozenset(group) for group in groups} == {frozenset(['one']), frozenset(['two'])}


def test_grouping_intersects_the_authorized_selection_before_reserving_budget():
    from campusai.retrieval.institution_scope import institution_retrieval_groups
    documents = [dict(doc_id=ident, items=[dict(page=1, content=NORTH, metadata=dict(institution=NORTH))])
                 for ident in ['allowed', 'hidden']]
    assert institution_retrieval_groups(NORTH, documents, ['allowed']) == [('allowed',)]


def test_grouping_keeps_member_schools_with_different_names_separate():
    from campusai.retrieval.institution_scope import institution_retrieval_groups
    documents = [dict(doc_id=ident, items=[dict(page=1, content=label, metadata=dict(institution=label))])
                 for ident, label in [('first', NORTH), ('second', SOUTH)]]
    groups = institution_retrieval_groups('So sánh ' + NORTH + ' và ' + SOUTH, documents, ['first', 'second'])
    assert {frozenset(group) for group in groups} == {frozenset(['first']), frozenset(['second'])}
