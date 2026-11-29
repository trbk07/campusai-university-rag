from campusai.retrieval.bm25_index import BM25Index
from campusai.rag.uet_evidence import collect_uet_evidence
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

    selection = collect_uet_evidence("Điểm chuẩn năm 2025", bm25, dense, selected_year=2026)
    assert selection["evidence"] == [items[0]]
    assert collect_uet_evidence("Điểm chuẩn 2025 và 2026", bm25, dense)["status"] == "clarification"
    assert collect_uet_evidence("Học phí năm học 2026–2027", bm25, dense)["year"] == 2026
    assert collect_uet_evidence("Điểm HSA năm 2027", bm25, dense)["status"] == "clarification"
    assert collect_uet_evidence("Định hướng kỳ thi HSA 2027", bm25, dense)["evidence"] == [items[2]]


def test_certificate_and_subject_combination_scope():
    from campusai.rag.uet_evidence import _scope

    assert _scope("Năm 2026 tổ hợp A02 áp dụng cho các ngành nào?", None) == (2026, "methods")
    assert _scope("UET quy đổi IELTS Academic 6.0 năm 2026?", None) == (2026, "methods")
    assert _scope("TOEFL iBT 88-95 được quy đổi thế nào năm 2026?", None) == (2026, "methods")
    assert _scope("IELTS 2026", None) == (None, None)
    assert _scope("Quy đổi IELTS 2025 và 2026", None) == (None, None)
