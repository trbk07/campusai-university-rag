from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.uet import retrieve_uet


def test_season_boundaries_and_provisional_hsa_scope():
    items = [
        {
            "chunk_id": str(year),
            "content": content,
            "metadata": {"admission_year": year, "topic": topic, "status": status},
        }
        for year, topic, status, content in [
            (2025, "cutoff", "official", "Điểm trúng tuyển"),
            (2026, "cutoff", "official", "Điểm trúng tuyển"),
            (2027, "hsa_exam", "provisional", "Định hướng HSA"),
        ]
    ]
    bm25 = BM25Index(items, "vi")
    dense = DenseIndex()
    dense.build(items)
    assert retrieve_uet("Điểm trúng tuyển", bm25, dense) == [items[1]]
    assert retrieve_uet("Điểm trúng tuyển", bm25, dense, year=2025) == [items[0]]
    assert retrieve_uet("HSA", bm25, dense, year=2027) == []
    assert retrieve_uet("HSA", bm25, dense, year=2027, topic="hsa_exam") == [items[2]]
