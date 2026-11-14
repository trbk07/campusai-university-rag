"""A query embedding is reusable only within one model revision and device."""
from types import SimpleNamespace
import pytest
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.hybrid import HybridRetriever


@pytest.mark.parametrize('second_revision,dimensions', [('rev-b', 2), ('rev-b', 3), ('rev-a', 2)])
def test_each_revision_uses_its_own_query_coordinates(tmp_path, second_revision, dimensions):
    retriever = HybridRetriever(tmp_path, query_cache_size=0)
    calls = []
    for doc, revision, vector in [('a', 'rev-a', [1., 0.]),
            ('b', second_revision, [1., 0.] if second_revision == 'rev-a' else [0.] * (dimensions - 1) + [1.])]:
        items = [{'chunk_id': doc + '-chunk', 'doc_id': doc, 'page': 1,
                  'content': 'laboratory safety procedures', 'content_type': 'text', 'metadata': {}}]
        BM25Index(items).save(tmp_path / doc / 'bm25.json')
        retriever.load_document(doc)
        index = DenseIndex(items, model_name='fixture-encoder', model_revision=revision)
        index.vectors = [vector]
        def encode(query, revision=revision, vector=vector):
            calls.append(revision)
            return vector
        index._provider_cache = SimpleNamespace(encode_query=encode)
        retriever._indexes[doc] = (retriever._indexes[doc][0], index)
    results = retriever.search('laboratory safety', ['a', 'b'], mode='dense')
    assert {item.chunk_id: item.raw_score for item in results} == {'a-chunk': 1., 'b-chunk': 1.}
    assert calls == (['rev-a'] if second_revision == 'rev-a' else ['rev-a', 'rev-b'])
