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
        import json

        self.calls += 1
        records = json.loads(prompt.split("\n", 1)[1])["evidence"]
        return {"claims": [{"text": records[0]["content"], "support": [
            {"id": identifier, "quote": records[0]["content"]}]} for identifier in self.ids],
            "qualifications": [], "missing_information": False}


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
    with pytest.raises(LLMResponseError, match="Invalid UET support quote"):
        answer_uet("Học phí CN1 2026", bm25, dense, Selector([2]))


@pytest.mark.parametrize("text,quote,identifier", [
    ("CN1: 55.000.000 đồng", "CN1 | Học phí: 44.000.000 đồng", 1),
    ("CN2: 44.000.000 đồng", "CN1 | Học phí: 44.000.000 đồng", 1),
    ("CN1: 44.000.000 đồng [9]", "CN1 | Học phí: 44.000.000 đồng", 1),
    ("Xem https://example.com", "CN1 | Học phí: 44.000.000 đồng", 1),
    ("CN1: 44.000.000 đồng", "CN1 | Học phí: 55.000.000 đồng", 1),
    ("CN1: 44.000.000 đồng", "", 1),
    ("CN1: 44.000.000 đồng", "CN1 | Học phí: 44.000.000 đồng", True),
])
def test_generated_claim_rejects_unsupported_markers_and_forged_sources(text, quote, identifier):
    from campusai.rag.uet_answer import _validate_claims

    with pytest.raises(LLMResponseError):
        _validate_claims({"claims": [{"text": text, "support": [{"id": identifier, "quote": quote}]}],
                          "missing_information": False},
                         {1: {"content": "CN1 | Học phí: 44.000.000 đồng"}})


def test_supported_paraphrase_is_rendered_with_server_citations():
    from campusai.rag.uet_answer import _validate_claims

    assert _validate_claims({"claims": [{"text": "Mức học phí CN1 là 44.000.000 đồng.",
        "support": [{"id": 1, "quote": "CN1 | Học phí: 44.000.000 đồng"}]}],
        "missing_information": False},
        {1: {"content": "CN1 | Học phí: 44.000.000 đồng"}})[0][0].startswith("Mức học phí")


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


def test_multi_page_quotes_cannot_bridge_fragments_and_citations_keep_each_page():
    from campusai.rag.uet_answer import _validate_claims

    fragments = [{"page": 9, "content": "Điểm cộng: 1,5 điểm."},
                 {"page": 10, "content": "Cùng môn chỉ tính thành tích cao nhất."}]
    item = {"chunk_id": "award", "page": 9, "heading_path": ["Awards"],
            "content": "\n\n".join(fragment["content"] for fragment in fragments), "fragments": fragments,
            "metadata": {"admission_year": 2026, "topic": "methods", "status": "official",
                         "canonical_url": "https://uet.vnu.edu.vn/source.pdf"}}
    draft = {"claims": [{"text": "Điểm cộng là 1,5 điểm.", "support": [
        {"id": 1, "quote": fragments[0]["content"]}]}], "missing_information": False}
    assert _validate_claims(draft, {1: item})

    class Generator:
        def generate_json(self, prompt, *, schema):
            return {**draft, "qualifications": []}

    dense = DenseIndex()
    dense.build([item])
    result = answer_uet("Phương thức xét tuyển 2026", BM25Index([item]), dense, Generator())
    assert result["citations"][0]["fragments"] == fragments
    assert result["citations"][0]["page"] == 9
    draft["claims"][0]["support"][0]["quote"] = item["content"]
    with pytest.raises(LLMResponseError, match="support quote"):
        _validate_claims(draft, {1: item})
