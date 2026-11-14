"""Multi-PDF lexical scores must use the same selected-corpus statistics."""
import pytest
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.hybrid import HybridRetriever
from campusai.retrieval.tokenizer_vi import normalize_retrieval_query


def save_index(root, doc, texts):
    items = [{'chunk_id': f'{doc}-{i}', 'doc_id': doc, 'page': i + 1,
              'content': text, 'content_type': 'text', 'metadata': {'program': 'selected' if i == 0 else 'other'}}
             for i, text in enumerate(texts)]
    BM25Index(items).save(root / doc / 'bm25.json')
    return items


@pytest.mark.parametrize('mode', ['bm25', 'hybrid_rrf'])
def test_equal_evidence_is_not_penalized_by_document_size(tmp_path, mode):
    # Same relevant source passage; only the number of unrelated chunks differs.
    a = save_index(tmp_path, 'a', ['laboratory safety procedures'])
    b = save_index(tmp_path, 'b', ['laboratory safety procedures'] + ['botanical gardens'] * 30)
    retriever = HybridRetriever(tmp_path, query_cache_size=0)
    results = retriever.search('laboratory safety', ['a', 'b'], mode=mode)
    assert [r.chunk_id for r in results] == ['a-0', 'b-0']
    if mode == 'bm25':
        reference = BM25Index(a + b).search(normalize_retrieval_query('laboratory safety'))
        assert [(r.chunk_id, r.raw_score) for r in results] == reference


def test_selected_documents_match_a_single_logical_bm25_corpus(tmp_path):
    items = save_index(tmp_path, 'a', ['laboratory safety procedures', 'laboratory assessment'])
    items += save_index(tmp_path, 'b', ['safety guidelines for laboratory access', 'gardens'] * 5)
    # This index is intentionally outside the selected source scope.
    save_index(tmp_path, 'private', ['laboratory safety'] * 60)
    reference = BM25Index(items).search(normalize_retrieval_query('laboratory safety'), top_k=5)
    retriever = HybridRetriever(tmp_path, query_cache_size=0)
    for docs in (['a', 'b'], ['b', 'a'], ['a', 'b', 'a']):
        results = retriever.search('laboratory safety', docs, mode='bm25')
        assert [(r.chunk_id, r.raw_score) for r in results] == reference
        assert not any(r.doc_id == 'private' for r in results)


def test_filtered_search_keeps_statistics_of_selected_corpus(tmp_path):
    items = save_index(tmp_path, 'a', ['laboratory safety', 'laboratory assessment'])
    items += save_index(tmp_path, 'b', ['laboratory safety procedures', 'gardens'] * 4)
    eligible = {r['chunk_id'] for r in items if r['page'] == 1}
    reference = BM25Index(items).search(normalize_retrieval_query('laboratory safety'), eligible_ids=eligible)
    results = HybridRetriever(tmp_path).search('laboratory safety', ['a', 'b'],
                                               filters={'program': 'selected'}, mode='bm25')
    assert [(r.chunk_id, r.raw_score) for r in results] == reference
