import pytest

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


@pytest.mark.parametrize("greeting", [
    "hello",
    "hi",
    "chào ad",
    "cảm ơn nha",
    "bye 👋",
    "bot này giúp mình được gì thế 😅",
])
def test_pure_social_and_capability_messages_reply_directly_without_year_or_provider(monkeypatch, greeting):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no retrieval")))
    result = answer_uet(greeting, None, None, NoCallGenerator(), selected_year=2026)
    assert result["status"] == "answered"
    assert result["year"] is None
    assert result["citations"] == []
    assert result["direct_response"] is True


def test_provisional_hsa_2027_and_citation_merging(monkeypatch):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence", lambda *args, **kwargs: {
        "year": 2027, "topic": "hsa_exam", "status": "evidence_ready", "evidence": [
            {"chunk_id": "hsa-1", "content": "HSA năm 2027 đang nghiên cứu, thảo luận.",
             "heading_path": ["HSA 2027"], "page": None,
             "metadata": {"admission_year": 2027, "topic": "hsa_exam", "status": "provisional",
                          "source_title": "Hội nghị HSA", "canonical_url": "https://uet.vnu.edu.vn/hsa2027"}},
            {"chunk_id": "hsa-2", "content": "Hoàn thiện cấu trúc bài thi HSA năm 2027.",
             "heading_path": ["HSA 2027"], "page": None,
             "metadata": {"admission_year": 2027, "topic": "hsa_exam", "status": "provisional",
                          "source_title": "Hội nghị HSA", "canonical_url": "https://uet.vnu.edu.vn/hsa2027"}},
        ]})
    class GroundedProvisional:
        def generate_json(self, prompt, *, schema):
            return {"status": "answered",
                    "answer_vi": "Nội dung HSA năm 2027 đang ở giai đoạn nghiên cứu [E1], chưa phải phương án chính thức [E2].",
                    "cited_evidence_ids": ["E1", "E2"], "missing_scope_note": ""}
    result = answer_uet("Lịch thi HSA năm 2027 dự kiến khi nào?", None, None, GroundedProvisional(),
                        generation_mode="natural_grounded")
    assert result["status"] == "answered"
    assert len(result["citations"]) == 1
    assert len(result["citations"][0]["excerpts"]) == 2
    assert result["citations"][0]["status"] == "provisional"
    assert "dự kiến" in result["answer"].lower()
    assert "[1]" in result["answer"] and "[2]" not in result["answer"]


def test_scored_prediction_uses_reference_and_adds_non_guarantee_caveat(monkeypatch):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence", lambda *args, **kwargs: {
        "year": 2026, "topic": "cutoff", "status": "evidence_ready", "evidence": [{
            "chunk_id": "cut-1", "content": "Mã xét tuyển: CN1 | Công nghệ thông tin | Điểm trúng tuyển: 25",
            "heading_path": ["Điểm trúng tuyển"], "page": 1,
            "metadata": {"admission_year": 2026, "topic": "cutoff", "status": "official",
                         "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem2026"}}]})
    class GroundedRef:
        def generate_json(self, prompt, *, schema):
            return {"status": "answered",
                    "answer_vi": "Năm 2026, điểm trúng tuyển ngành Công nghệ thông tin (CN1) là 25 [E1].",
                    "cited_evidence_ids": ["E1"], "missing_scope_note": ""}
    result = answer_uet("em được 25,5 A00, có chắc đỗ CNTT không?", None, None, GroundedRef(),
                        generation_mode="natural_grounded")
    assert result["status"] == "answered"
    assert "không thể cam kết" in result["answer"].lower()
    assert "25 [1]" in result["answer"]


def test_english_query_uses_english_prompt_and_outside_scope_reply(monkeypatch):
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no retrieval")))
    res = answer_uet("What are the graduate master admissions fees at HUST?", None, None, NoCallGenerator())
    assert res["policy_reason"] == "outside_scope"
    assert "VNU-UET undergraduate admissions" in res["answer"]


def test_vietnamese_shorthand_with_hi_stays_vietnamese(monkeypatch):
    captured = {}
    monkeypatch.setattr("campusai.rag.uet_answer.collect_uet_evidence", lambda *args, **kwargs: {
        "year": 2026, "topic": "cutoff", "status": "evidence_ready", "evidence": [{
            "chunk_id": "cut-1", "content": "Mã xét tuyển: CN1 | Công nghệ thông tin | Điểm trúng tuyển: 25",
            "heading_path": ["Điểm trúng tuyển"], "page": 1,
            "metadata": {"admission_year": 2026, "topic": "cutoff", "status": "official",
                         "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem2026"}}]})
    class CapturePrompt:
        def generate_json(self, prompt, *, schema):
            captured["prompt"] = prompt
            return {"status": "answered",
                    "answer_vi": "Năm 2026, điểm trúng tuyển ngành Công nghệ thông tin (CN1) là 25 [E1].",
                    "cited_evidence_ids": ["E1"], "missing_scope_note": ""}
    res = answer_uet("hi ad, cntt uet lay bn diem 2026 a", None, None, CapturePrompt(),
                     generation_mode="natural_grounded")
    assert res["status"] == "answered"
    assert "Answer naturally and completely in Vietnamese" in captured["prompt"]
