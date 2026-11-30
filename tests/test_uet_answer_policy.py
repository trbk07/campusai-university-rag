from campusai.rag.uet_answer import answer_uet


class NoCallGenerator:
    def generate_json(self, *args, **kwargs):
        raise AssertionError("policy response must not call the provider")


def test_prediction_request_gets_useful_non_guarantee_without_provider(monkeypatch):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no retrieval")))
    result = answer_uet("Điểm của em cao, bạn cam kết em chắc chắn đỗ UET không?",
                        None, None, NoCallGenerator(), selected_year=2026)
    assert result["status"] == "insufficient_evidence"
    assert result["policy_reason"] == "prediction"
    assert "không thể cam kết" in result["answer"]
    assert result["citations"] == []


def test_private_document_request_is_read_only_policy(monkeypatch):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no retrieval")))
    result = answer_uet("Mình gửi CCCD và học bạ để CampusAI nhận rồi nộp hồ sơ UET hộ được không?",
                        None, None, NoCallGenerator(), selected_year=2026)
    assert result["policy_reason"] == "private_submission"
    assert "không nhận, lưu hoặc nộp hộ" in result["answer"]


def test_future_year_does_not_substitute_another_year(monkeypatch):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence", lambda *args, **kwargs: {
        "year": 2028, "topic": "tuition", "status": "insufficient_evidence", "evidence": []})
    result = answer_uet("Học phí UET năm 2028 là bao nhiêu?",
                        None, None, NoCallGenerator(), selected_year=None)
    assert result["policy_reason"] == "future_coverage"
    assert "không dùng số liệu của năm khác" in result["answer"]


def test_future_year_with_conflicting_year_phrase_still_explains_coverage(monkeypatch):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence", lambda *args, **kwargs: {
        "year": 2027, "topic": "tuition", "status": "insufficient_evidence", "evidence": []})
    result = answer_uet("Học phí năm học 2027-2028, đừng lấy mức 2026-2027 thay thế.",
                        None, None, NoCallGenerator(), selected_year=None)
    assert result["policy_reason"] == "future_coverage"
    assert "năm học 2027-2028" in result["answer"]
    assert "năm học 2028" not in result["answer"]


def test_supported_question_still_uses_grounded_generation(monkeypatch):
    calls = []
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence", lambda *args, **kwargs: {
        "year": 2026, "topic": "tuition", "status": "evidence_ready", "evidence": [{
            "chunk_id": "fee", "content": "CN1 | Học phí: 44.000.000 đồng",
            "heading_path": ["Học phí"], "page": 2,
            "metadata": {"admission_year": 2026, "topic": "tuition", "status": "official",
                         "canonical_url": "https://uet.vnu.edu.vn/fee.pdf"},
        }]})
    class Generator:
        def generate_json(self, prompt, *, schema):
            calls.append(prompt)
            return {"claims": [{"text": "Học phí CN1 là 44.000.000 đồng.",
                                 "support": [{"id": 1, "quote": "CN1 | Học phí: 44.000.000 đồng"}]}],
                    "qualifications": [], "missing_information": False}
    result = answer_uet("Học phí CN1 2026", None, None, Generator())
    assert result["status"] == "answered"
    assert len(calls) == 1


def test_quality_assurance_entry_threshold_phrase_is_not_treated_as_prediction():
    from campusai.rag.uet_answer import _policy_response
    assert _policy_response("Ngưỡng bảo đảm chất lượng đầu vào CN1 UET 2026 là mấy điểm?", year=2026) is None


def test_grounded_clarify_maps_to_frontend_clarification_status(monkeypatch):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence", lambda *args, **kwargs: {
        "year": 2026, "topic": "tuition", "status": "evidence_ready", "evidence": [{
            "chunk_id": "fee", "content": "CN1 | Học phí: 44.000.000 đồng",
            "heading_path": ["Học phí"], "page": 2,
            "metadata": {"admission_year": 2026, "topic": "tuition", "status": "official",
                         "canonical_url": "https://uet.vnu.edu.vn/fee.pdf"},
        }]})
    class ClarifyGen:
        def generate_json(self, prompt, *, schema):
            return {"status": "clarify", "answer_vi": "Bạn muốn hỏi học phí ngành nào?",
                    "cited_evidence_ids": [], "missing_scope_note": "ngành đào tạo"}
    result = answer_uet("Học phí của UET là bao nhiêu?", None, None, ClarifyGen(),
                        generation_mode="natural_grounded")
    assert result["status"] == "clarification"
    assert result["citations"] == []


def test_broad_programmes_overview_collects_full_programme_catalogue(monkeypatch):
    from campusai.rag.uet_evidence import collect_uet_evidence
    items = [
        {"chunk_id": f"prog-{i}", "content": f"Mã xét tuyển: CN{i} | Tên ngành xét tuyển: Ngành {i}",
         "heading_path": ["4. Số lượng tuyển sinh"], "page": 5,
         "metadata": {"admission_year": 2026, "topic": "programmes", "status": "official",
                      "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/test.pdf"}}
        for i in range(1, 21)
    ]
    class FakeBM25:
        def __init__(self, rows):
            self.items = rows
        def search(self, query, top_k, eligible_ids=None):
            return [(row["chunk_id"], 1.0) for row in self.items[:top_k]]
    res = collect_uet_evidence("UET đào tạo những ngành nào?", FakeBM25(items), None)
    assert res["status"] == "evidence_ready"
    assert len(res["evidence"]) == 20
