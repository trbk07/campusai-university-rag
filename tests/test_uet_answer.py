import pytest

from campusai.llm.client import LLMResponseError
from campusai.rag.uet_answer import answer_uet
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex


class Selector:
    def __init__(self, ids):
        self.ids = ids
        self.calls = 0

    def generate_json(self, prompt, *, schema):
        self.calls += 1
        return {"evidence_ids": self.ids}


def test_uet_answer_uses_only_selected_evidence_and_preserves_pdf_citation():
    items = [{
        "chunk_id": "tuition-1", "page": 10, "heading_path": ["Tuition"],
        "content": "CN1 | Học phí: 44.000.000 đồng",
        "metadata": {
            "admission_year": 2026, "topic": "tuition", "status": "official",
            "canonical_url": "https://uet.vnu.edu.vn/source.pdf", "row_index": 1,
        },
    }]
    bm25 = BM25Index(items, "vi")
    dense = DenseIndex()
    dense.build(items)
    selector = Selector([1])
    result = answer_uet("Học phí CN1 2026", bm25, dense, selector)
    assert result["answer"] == items[0]["content"] + " [1]"
    assert result["citations"][0]["page"] == 10
    assert result["citations"][0]["url"] == items[0]["metadata"]["canonical_url"]
    assert answer_uet("Học phí CN2 2026", bm25, dense, selector)["status"] == "insufficient_evidence"
    assert answer_uet("Học phí CN1 và CN2 2026", bm25, dense, selector)["status"] == "insufficient_evidence"
    assert selector.calls == 1
    with pytest.raises(LLMResponseError, match="Invalid UET evidence selection"):
        answer_uet("Học phí CN1 2026", bm25, dense, Selector([2]))


def test_uet_rankers_receive_only_the_requested_programme_candidates():
    from campusai.retrieval.uet import retrieve_uet

    class RecordingIndex:
        def __init__(self, items):
            self.items = items

        def search(self, question, top_k, *, eligible_ids):
            assert eligible_ids == {"cn1"}
            return [("cn1", 1.0)]

    items = [
        {
            "chunk_id": code.lower(), "content": f"Mã xét tuyển: {code}",
            "metadata": {"admission_year": 2026, "status": "official", "topic": "cutoff"},
        }
        for code in ("CN10", "CN1", "CN11")
    ]
    index = RecordingIndex(items)
    assert retrieve_uet("Điểm chuẩn cn1", index, index, year=2026, topic="cutoff", top_k=1) == [items[1]]
