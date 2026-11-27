"""Quantity hypotheses retrieve source counts without matching the claimed value."""
import pytest

from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.hybrid import HybridRetriever


def index(root, doc, bodies):
    rows = [{'chunk_id': f'{doc}-{n}', 'doc_id': doc, 'page': n+1, 'content': body,
             'content_type': 'text', 'metadata': {'program': 'open' if n == 0 else 'other'}}
            for n, body in enumerate(bodies)]
    BM25Index(rows).save(root/doc/'bm25.json')
    dense = DenseIndex()
    dense.build(rows, document_id=doc)
    dense.save(root/doc/'dense.json')
    return rows


def test_false_count_hypothesis_recalls_a_different_source_count(tmp_path):
    noise = ('Confirm every application and correct the source if the explanation differs. '
             'Signed attachment processing follows the normal application procedures.')
    bodies = [noise + f' Office {n}.' for n in range(15)]
    target = 'Each application requires at least four signed attachments. Electronic applications require two.'
    index(tmp_path, 'manual', bodies+[target])
    query = 'Confirm every application has exactly one signed attachment, and correct me if the source differs.'
    rows = HybridRetriever(tmp_path, query_cache_size=0).search(query, ['manual'], mode='hybrid_rrf', top_k=5)
    assert any(row.content == target for row in rows)
    row = next(row for row in rows if row.content == target)
    assert row.retriever_ranks['count_field'] == 1
    assert 'count_field' in row.retriever_sources


def test_all_contradicting_source_counts_remain_available(tmp_path):
    first = 'Each record requires three signed attachments.'
    second = 'Each record requires five signed attachments.'
    index(tmp_path, 'manual', [first, second])
    rows = HybridRetriever(tmp_path).search('Does every record require exactly one signed attachment?',
        ['manual'], mode='hybrid_rrf', top_k=5)
    assert {row.content for row in rows} == {first, second}
    assert all('count_field' in row.retriever_sources for row in rows)


def test_count_field_channel_respects_selected_document_and_filter(tmp_path):
    target = 'Each record requires three signed attachments.'
    index(tmp_path, 'manual', [target, 'Each record requires four signed attachments.'])
    index(tmp_path, 'private', ['Each record requires seven signed attachments.'])
    rows = HybridRetriever(tmp_path).search('Does every record require exactly one signed attachment?',
        ['manual'], mode='hybrid_rrf', top_k=5, filters={'program': 'open'})
    assert len(rows) == 1 and rows[0].content == target
    assert rows[0].retriever_ranks['count_field'] == 1


@pytest.mark.parametrize('mode', ['bm25', 'dense'])
def test_explicit_single_retriever_modes_are_unchanged(tmp_path, mode):
    index(tmp_path, 'manual', ['Each record requires three signed attachments.'])
    rows = HybridRetriever(tmp_path).search('Does every record require exactly one signed attachment?',
        ['manual'], mode=mode)
    assert rows and all('count_field' not in row.retriever_sources for row in rows)


def test_metadata_only_count_cannot_create_a_source_field(tmp_path):
    rows = index(tmp_path, 'manual', ['Administrative processing follows the ordinary procedure.'])
    rows[0]['metadata']['program'] = 'Each record requires three signed attachments.'
    BM25Index(rows).save(tmp_path/'manual/bm25.json')
    # Avoid a stale dense corpus: this fixture deliberately uses lexical-only fallback.
    (tmp_path/'manual/dense.json').unlink()
    found = HybridRetriever(tmp_path).search('Does every record require exactly one signed attachment?',
        ['manual'], mode='hybrid_rrf')
    assert all('count_field' not in row.retriever_sources for row in found)
