"""Regression tests for semantic intent, author config, direct lookup, fallback, and versioned caching."""
from io import BytesIO
import json
from pathlib import Path
from wsgiref.util import setup_testing_defaults

import pytest

from campusai.deployment.config.bot_identity import (
    get_bot_affiliation_statement,
    get_bot_author_statement,
    load_bot_identity,
)
from campusai.llm.client import LLMProviderError, LLMRateLimitError, LLMResponse
from campusai.rag.uet_answer import answer_uet
from campusai.rag.uet_evidence import resolve_uet_question
from campusai.retrieval.bm25_index import BM25Index
from campusai.uet_web import make_uet_wsgi_app


class _NeverCalledLLM:
    def __init__(self) -> None:
        self.calls = 0

    def generate_json(self, prompt, *, schema):
        self.calls += 1
        raise AssertionError(f"LLM should not be called: {prompt[:120]}")


def _reviewed_style_items():
    return [
        {
            "chunk_id": "cut-cn1-2026",
            "page": None,
            "heading_path": ["Điểm trúng tuyển 2026"],
            "content": "Nhóm ngành: Công nghệ thông tin | Mã ngành: 7480201 | Ngành đào tạo: Công nghệ thông tin | Mã xét tuyển: CN1 | Điểm trúng tuyển: 25",
            "metadata": {
                "admission_year": 2026,
                "topic": "cutoff",
                "status": "official",
                "source_title": "Thông báo điểm trúng tuyển 2026",
                "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem-2026",
            },
        },
        {
            "chunk_id": "cut-cn8-2026",
            "page": None,
            "heading_path": ["Điểm trúng tuyển 2026"],
            "content": "Nhóm ngành: Khoa học máy tính | Mã ngành: 7480101 | Ngành đào tạo: Khoa học máy tính | Mã xét tuyển: CN8 | Điểm trúng tuyển: 26,86",
            "metadata": {
                "admission_year": 2026,
                "topic": "cutoff",
                "status": "official",
                "source_title": "Thông báo điểm trúng tuyển 2026",
                "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem-2026",
            },
        },
        {
            "chunk_id": "tui-cn1-2026",
            "page": 10,
            "heading_path": ["Học phí"],
            "content": "Mã tuyển sinh: CN1 | Ngành/chương trình: Công nghệ thông tin | Học phí năm học 2026-2027: 44.000.000 đồng",
            "metadata": {
                "admission_year": 2026,
                "topic": "tuition",
                "status": "official",
                "source_title": "Thông tin tuyển sinh 2026",
                "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf",
            },
        },
        {
            "chunk_id": "contact-2026",
            "page": None,
            "heading_path": ["Liên hệ"],
            "content": "Thông tin liên hệ: Phòng Đào tạo, Trường Đại học Công nghệ, ĐHQGHN Địa chỉ: Phòng 105, Nhà G2, 144 Xuân Thủy, Cầu Giấy, Hà Nội Điện thoại: 024.3754 7865",
            "metadata": {
                "admission_year": 2026,
                "topic": "contact",
                "status": "official",
                "source_title": "Thông báo điều chỉnh 2026",
                "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/lien-he-2026",
            },
        },
        {
            "chunk_id": "sch-2026",
            "page": 12,
            "heading_path": ["Học bổng"],
            "content": "Thí sinh trúng tuyển vào Trường Đại học Công nghệ có cơ hội được xem xét hưởng chính sách học bổng của Chính phủ theo Nghị định số 179/2026/NĐ-CP.",
            "metadata": {
                "admission_year": 2026,
                "topic": "scholarships",
                "status": "official",
                "source_title": "Thông tin tuyển sinh 2026",
                "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf",
            },
        },
    ]


def test_author_identity_loaded_from_single_config_and_separated_from_staff_contact():
    load_bot_identity.cache_clear()
    cfg_path = Path("configs/uet_bot_identity.json")
    assert cfg_path.exists()
    assert "configs/uet_bot_identity.json" in Path("Dockerfile.lite").read_text(encoding="utf-8")
    statement = get_bot_author_statement(english=False)
    assert "Trương Bảo Kiên" in statement
    assert "25020207" in statement
    assert "K70I-IT4" in statement

    bm25 = BM25Index(_reviewed_style_items(), "vi")
    never = _NeverCalledLLM()

    for query, expected_lang in (
        ("Ai là tác giả tạo ra chatbot này vậy?", "Trương Bảo Kiên"),
        ("Chatbot này do sinh viên nào làm thế?", "Trương Bảo Kiên"),
        ("Who developed and built this chatbot?", "25020207"),
        ("Who built you?", "25020207"),
        ("Bạn do ai làm?", "Trương Bảo Kiên"),
    ):
        res = answer_uet(query, bm25, None, never, generation_mode="natural_grounded")
        assert res["status"] == "answered"
        assert res["policy_reason"] == "author"
        assert res["year"] is None and res["citations"] == []
        assert expected_lang in res["answer"]

    # Admissions staff contact must go to admissions contact sources, not author attribution.
    staff = answer_uet(
        "Cho mình xin số điện thoại cán bộ tư vấn tuyển sinh UET",
        bm25, None, never, generation_mode="natural_grounded",
    )
    assert staff["status"] == "answered"
    assert staff.get("policy_reason") != "author"
    assert "024.3754 7865" in staff["answer"]
    assert len(staff["citations"]) == 1
    assert never.calls == 0


@pytest.mark.parametrize("question", [
    "Em muốn phát triển thiết bị hỗ trợ người khiếm thị, nên học gì trước?",
    "em muon phat trien thiet bi ho tro nguoi khiem thi, nen hoc gi truoc?",
])
def test_development_goal_does_not_ask_for_the_chatbot_author(question):
    class AdvicePlanner:
        def generate_json(self, prompt, **kwargs):
            return {"intent_mode": "career_advisory", "language": "vi"}

        def complete(self, prompt, **kwargs):
            return LLMResponse("Bạn có thể học lập trình nhúng qua một nguyên mẫu nhỏ.", {}, 1.0)

    bm25 = BM25Index(_reviewed_style_items(), "vi")
    result = answer_uet(question, bm25, None, AdvicePlanner())
    assert result["policy_reason"] == "career_advisory"
    assert "lập trình nhúng" in result["answer"]


def test_clarification_1_word_and_typo_cutoff_direct_lookup():
    bm25 = BM25Index(_reviewed_style_items(), "vi")
    never = _NeverCalledLLM()

    # Step 1: ambiguous cutoff asks for clarification cleanly
    step1 = answer_uet("Điểm chuẩn 2026", bm25, None, never, generation_mode="natural_grounded")
    assert step1["status"] == "clarification"

    # Step 2: 1-word clarification reply resolves programme + keeps year 2026 + topic cutoff
    step2 = answer_uet(
        "CNTT",
        bm25,
        None,
        never,
        history=[{"role": "user", "content": "Điểm chuẩn 2026"}],
        generation_mode="natural_grounded",
    )
    assert step2["status"] == "answered"
    assert step2["year"] == 2026
    assert "25" in step2["answer"] and "CN1" in step2["answer"]
    assert len(step2["citations"]) == 1

    # Typo + unaccented novel phrasing routes to cutoff + CN8 directly
    typo_res = answer_uet(
        "dime chuan nganh khoa hoc may tinh 2026 la may vay ad",
        bm25, None, never, generation_mode="natural_grounded",
    )
    assert typo_res["status"] == "answered"
    assert "26,86" in typo_res["answer"] and "CN8" in typo_res["answer"]
    assert never.calls == 0

    # Novel paraphrase "Hỗ trợ tài chính cho sinh viên mới nhập học..." expands topic to scholarships
    from campusai.rag.uet_evidence import collect_uet_evidence
    ev = collect_uet_evidence(
        "Hỗ trợ tài chính cho sinh viên mới nhập học UET năm 2026 gồm những gì?",
        bm25, None,
    )
    assert ev["topic"] == "scholarships"
    assert any(row["metadata"]["topic"] == "scholarships" for row in ev["evidence"])


def test_social_goodbye_and_outside_scope_keep_no_year():
    bm25 = BM25Index(_reviewed_style_items(), "vi")
    never = _NeverCalledLLM()

    bye = answer_uet("tạm biệt bot nhé", bm25, None, never, generation_mode="natural_grounded")
    assert bye["status"] == "answered" and bye["year"] is None and bye["citations"] == []

    oos = answer_uet(
        "Truong Dai hoc Bach khoa Ha Noi lay bao nhieu diem 2026?",
        bm25, None, never, generation_mode="natural_grounded",
    )
    assert oos["policy_reason"] == "outside_scope"
    assert oos["year"] is None and oos["citations"] == []
    assert never.calls == 0


def test_casual_acknowledgments_and_vague_remarks_ask_what_user_needs():
    bm25 = BM25Index(_reviewed_style_items(), "vi")
    never = _NeverCalledLLM()

    for ack in ("oke nhé", "ok nha", "ừm", "got it"):
        res = answer_uet(ack, bm25, None, never, generation_mode="natural_grounded")
        assert res["status"] == "answered"
        assert res["policy_reason"] == "acknowledgment"
        assert res["year"] is None and res["citations"] == []

    for vague in ("cho mình hỏi chút", "tư vấn giúp mình với", "???", "asdfjklm", "mình đang hơi phân vân chút", "học hành dạo này sao rồi"):
        res = answer_uet(vague, bm25, None, never, generation_mode="natural_grounded")
        assert res["status"] == "answered"
        assert res["policy_reason"] in {"vague_clarify", "acknowledgment"}
        assert res["year"] is None and res["citations"] == []
        assert "UET" in res["answer"] and "?" in res["answer"] or "nha." in res["answer"]

    # Even if BM25 accidentally matches common tokens and LLM abstains on an unscoped remark, bot asks back cleanly
    class AbstainingLLM:
        def generate_json(self, prompt, *, schema):
            return {
                "status": "insufficient_evidence",
                "answer_vi": "Tài liệu không đề cập.",
                "cited_evidence_ids": [],
                "missing_scope_note": "",
            }
    res_llm_vague = answer_uet(
        "học bổng UET có dễ nhận không bạn ơi",
        bm25, None, AbstainingLLM(), generation_mode="natural_grounded",
    )
    assert res_llm_vague["status"] == "answered"
    assert res_llm_vague["policy_reason"] == "vague_clarify"
    assert "?" in res_llm_vague["answer"]

    # Substantive prefix starting with "ok" must still answer normally
    real_q = answer_uet("ok cho hỏi điểm chuẩn CNTT 2026", bm25, None, never, generation_mode="natural_grounded")
    assert real_q["status"] == "answered"
    assert real_q.get("policy_reason") is None
    assert "25" in real_q["answer"] and len(real_q["citations"]) == 1
    assert never.calls == 0


def test_versioned_answer_cache_reuses_hits_and_invalidates_on_corpus_change(monkeypatch):
    monkeypatch.setenv("CAMPUSAI_UET_GENERATION_MODE", "natural_grounded")
    items = _reviewed_style_items()
    bm25 = BM25Index(items, "vi")

    class CountingLLM:
        def __init__(self) -> None:
            self.calls = 0

        def generate_json(self, prompt, *, schema):
            self.calls += 1
            return {
                "status": "answered",
                "answer_vi": "Thí sinh có cơ hội xem xét học bổng theo Nghị định 179/2026/NĐ-CP [E1].",
                "cited_evidence_ids": ["E1"],
                "missing_scope_note": "",
            }

    def post(app, question):
        body = json.dumps({"question": question}).encode("utf-8")
        env = {}
        setup_testing_defaults(env)
        env.update(REQUEST_METHOD="POST", PATH_INFO="/api/query", CONTENT_TYPE="application/json",
                   CONTENT_LENGTH=str(len(body)), **{"wsgi.input": BytesIO(body)})
        statuses = []
        raw = b"".join(app(env, lambda st, hd: statuses.append((st, dict(hd)))))
        return int(statuses[0][0].split()[0]), statuses[0][1], json.loads(raw)

    llm = CountingLLM()
    app_v1 = make_uet_wsgi_app(bm25, None, llm, manifest={"corpus_id": "v1", "corpus_hash": "aaa", "created_at": "2026-11-29"})
    s1, h1, b1 = post(app_v1, "Hỗ trợ tài chính cho sinh viên mới nhập học UET năm 2026 gồm những gì?")
    s2, h2, b2 = post(app_v1, "  hỗ trợ tài chính cho sinh viên mới nhập học uet năm 2026 gồm những gì? ")
    assert s1 == 200 and s2 == 200
    assert llm.calls == 1
    assert b2.get("cache_hit") is True
    assert h2.get("Cache-Control") == "no-store"

    # Different corpus version must invalidate cache and invoke LLM cleanly.
    app_v2 = make_uet_wsgi_app(bm25, None, llm, manifest={"corpus_id": "v2", "corpus_hash": "bbb", "created_at": "2026-11-30"})
    s3, _, b3 = post(app_v2, "Hỗ trợ tài chính cho sinh viên mới nhập học UET năm 2026 gồm những gì?")
    assert s3 == 200 and b3.get("cache_hit") is not True
    assert llm.calls == 2


def test_answer_cache_excludes_personal_conversation_and_keeps_grounded_lookup():
    from campusai.uet_web import _VersionedAnswerCache

    cache = _VersionedAnswerCache("verified-corpus")
    for policy in ("banter", "general_knowledge", "task_refusal", "career_advisory"):
        cache.put(policy, {"status": "answered", "policy_reason": policy, "answer": "Reply"})
        assert cache.get(policy) is None
    cache.put("generated", {"status": "answered", "conversational_llm": True})
    assert cache.get("generated") is None
    knowledge = {"status": "answered", "policy_reason": "general_knowledge", "conversational_llm": True}
    cache.put("standalone", knowledge, stateless=True)
    assert cache.get("standalone") == knowledge
    cached = {"status": "answered", "answer": "Programme facts", "citations": [{"id": 1}]}
    cache.put("grounded", cached)
    assert cache.get("grounded") == cached


def test_provider_rate_or_overload_degrades_gracefully_with_verified_evidence(monkeypatch):
    monkeypatch.setenv("CAMPUSAI_UET_GENERATION_MODE", "natural_grounded")
    bm25 = BM25Index(_reviewed_style_items(), "vi")

    class FailingLLM:
        def generate_json(self, prompt, *, schema):
            raise LLMProviderError("upstream overloaded")

    app = make_uet_wsgi_app(bm25, None, FailingLLM(), manifest={"corpus_id": "v1", "corpus_hash": "aaa"})
    body = json.dumps({"question": "Chính sách học bổng năm 2026 có điều kiện gì?"}).encode("utf-8")
    env = {}
    setup_testing_defaults(env)
    env.update(REQUEST_METHOD="POST", PATH_INFO="/api/query", CONTENT_TYPE="application/json",
               CONTENT_LENGTH=str(len(body)), **{"wsgi.input": BytesIO(body)})
    statuses = []
    res = json.loads(b"".join(app(env, lambda st, hd: statuses.append(st))))
    assert int(statuses[0].split()[0]) == 200
    assert res["degraded_fallback"] is True
    assert len(res["citations"]) >= 1
    assert "179/2026/NĐ-CP" in res["answer"]


def _extended_regression_items():
    items = list(_reviewed_style_items())
    items.extend([
        {
            "chunk_id": "cut-cn12-2026", "page": None, "heading_path": ["Điểm trúng tuyển 2026"],
            "content": "Nhóm ngành: Máy tính | Mã ngành: 7480107 | Ngành đào tạo: Trí tuệ nhân tạo | Mã xét tuyển: CN12 | Điểm trúng tuyển: 26,26 | Tiêu chí phụ: NV<=3",
            "metadata": {"admission_year": 2026, "topic": "cutoff", "status": "official", "source_title": "Điểm trúng tuyển 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem-2026"},
        },
        {
            "chunk_id": "cut-cn12-2025", "page": None, "heading_path": ["Điểm trúng tuyển 2025"],
            "content": "STT: 12 | Mã xét tuyển: CN12 | Ngành đào tạo: Trí tuệ nhân tạo | Điểm trúng tuyển: 27.75",
            "metadata": {"admission_year": 2025, "topic": "cutoff", "status": "official", "source_title": "Điểm trúng tuyển 2025", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem-2025"},
        },
        {
            "chunk_id": "cut-cn8-2025", "page": None, "heading_path": ["Điểm trúng tuyển 2025"],
            "content": "STT: 8 | Mã xét tuyển: CN8 | Ngành đào tạo: Khoa học máy tính | Điểm trúng tuyển: 27.86",
            "metadata": {"admission_year": 2025, "topic": "cutoff", "status": "official", "source_title": "Điểm trúng tuyển 2025", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/diem-2025"},
        },
        {
            "chunk_id": "hsa-2027-prov", "page": None, "heading_path": ["HSA 2027"],
            "content": "Đối với HSA năm 2027, các nội dung được đưa ra tại Hội nghị hiện mới ở giai đoạn nghiên cứu, thảo luận và lấy ý kiến chuyên gia, chưa phải phương án chính thức. Trên cơ sở các ý kiến đóng góp, Viện Đào tạo số và Khảo thí sẽ tiếp tục hoàn thiện Đề án tổ chức Kỳ thi HSA năm 2027.",
            "metadata": {"admission_year": 2027, "topic": "hsa_exam", "status": "provisional", "source_title": "Hội nghị HSA 2027", "canonical_url": "https://uet.vnu.edu.vn/hsa2027"},
        },
        {
            "chunk_id": "enrol-hub-2026", "page": 4, "heading_path": ["Minh chứng"],
            "content": "Thí sinh nộp Online tại Website Studenthub => Thông tin đào tạo => Thông tin cá nhân => Minh chứng xét tuyển từ ngày 15/08/2026 đến ngày 03/09/2026",
            "metadata": {"admission_year": 2026, "topic": "enrolment", "status": "official", "source_title": "Hướng dẫn nhập học 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/nhap-hoc-2026.pdf"},
        },
        {
            "chunk_id": "enrol-doc-1", "page": 7, "heading_path": ["Minh chứng"],
            "content": "TT: 2 | Phương thức trúng tuyển: Theo kết quả thi THPT năm 2026 | Minh chứng theo hồ sơ đăng ký xét tuyển trực tuyến: – Giấy chứng nhận kết quả thi THPT 2026 (bản Scan); – Chứng chỉ IELTS/TOEFL (bản Scan) (nếu có)",
            "metadata": {"admission_year": 2026, "topic": "enrolment", "status": "official", "source_title": "Hướng dẫn nhập học 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/nhap-hoc-2026.pdf"},
        },
        {
            "chunk_id": "enrol-doc-2", "page": 7, "heading_path": ["Minh chứng"],
            "content": "TT: 4 | Phương thức trúng tuyển: – Xét tuyển theo SAT; – Xét tuyển theo HSA. | Minh chứng theo hồ sơ đăng ký xét tuyển trực tuyến: – Phiếu điểm SAT/HSA (bản Scan ). – Giấy chứng nhận kết quả thi THPT 2026 (bản Scan).",
            "metadata": {"admission_year": 2026, "topic": "enrolment", "status": "official", "source_title": "Hướng dẫn nhập học 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/nhap-hoc-2026.pdf"},
        },
        {
            "chunk_id": "app-portal-2026", "page": 1, "heading_path": ["Đăng ký"],
            "content": "Địa chỉ đăng ký: https://dkytuyensinh.uet.edu.vn/auth/login",
            "metadata": {"admission_year": 2026, "topic": "applications", "status": "official", "source_title": "Thông báo ĐKXT 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/dkxt-2026.pdf"},
        },
        {
            "chunk_id": "methods-22", "page": 2, "heading_path": ["Phương thức"],
            "content": "2.2. Phương thức tuyển sinh Năm 2026, Trường ĐHCN tuyển sinh theo các phương thức: xét tuyển thẳng/UTXT, thi THPT 2026, HSA và SAT.",
            "metadata": {"admission_year": 2026, "topic": "methods", "status": "official", "source_title": "Thông tin tuyển sinh 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf"},
        },
        {
            "chunk_id": "methods-hsa", "page": 3, "heading_path": ["Phương thức HSA"],
            "content": "2.2.2. Xét tuyển theo HSA áp dụng cho thí sinh có điểm thi HSA còn thời hạn sử dụng 2 năm kể từ ngày thi và đạt ngưỡng đầu vào do Trường ĐHCN quy định.",
            "metadata": {"admission_year": 2026, "topic": "methods", "status": "official", "source_title": "Thông tin tuyển sinh 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf"},
        },
        {
            "chunk_id": "methods-ielts-bonus", "page": 3, "heading_path": ["IELTS"],
            "content": "IELTS Academic: 5.5-6.5 | TOEFL iBT: 72-95 | Khung năng lực ngoại ngữ: Bậc 4 | Điểm cộng khuyến khích (thang 30): 1,0 | 2.2.4. cộng điểm khuyến khích vào bài thi HSA không có môn tiếng Anh.",
            "metadata": {"admission_year": 2026, "topic": "methods", "status": "official", "source_title": "Thông tin tuyển sinh 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf"},
        },
        {
            "chunk_id": "thresh-cn1-2026", "page": 14, "heading_path": ["Ngưỡng đầu vào"],
            "content": "TT: 1. | Mã xét tuyển: CN1 | Tên ngành: Công nghệ thông tin | Ngưỡng đầu vào: 24",
            "metadata": {"admission_year": 2026, "topic": "entry_threshold", "status": "official", "source_title": "Thông tin tuyển sinh 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf"},
        },
        {
            "chunk_id": "tui-cn2-2026", "page": 10, "heading_path": ["Học phí"],
            "content": "Mã tuyển sinh: CN2 | Ngành/chương trình: Kỹ thuật máy tính | Học phí năm học 2026-2027: 44.000.000 đồng",
            "metadata": {"admission_year": 2026, "topic": "tuition", "status": "official", "source_title": "Thông tin tuyển sinh 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf"},
        },
        {
            "chunk_id": "tui-cn8-2026", "page": 10, "heading_path": ["Học phí"],
            "content": "Mã tuyển sinh: CN8 | Ngành/chương trình: Khoa học máy tính | Học phí năm học 2026-2027: 44.000.000 đồng",
            "metadata": {"admission_year": 2026, "topic": "tuition", "status": "official", "source_title": "Thông tin tuyển sinh 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf"},
        },
        {
            "chunk_id": "tui-cn12-2026", "page": 10, "heading_path": ["Học phí"],
            "content": "Mã tuyển sinh: CN12 | Ngành/chương trình: Trí tuệ nhân tạo | Học phí năm học 2026-2027: 38.000.000 đồng",
            "metadata": {"admission_year": 2026, "topic": "tuition", "status": "official", "source_title": "Thông tin tuyển sinh 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf"},
        },
        {
            "chunk_id": "tui-cn20-2026", "page": 10, "heading_path": ["Học phí"],
            "content": "Mã tuyển sinh: CN20 | Ngành/chương trình: Khoa học dữ liệu | Học phí năm học 2026-2027: 38.000.000 đồng",
            "metadata": {"admission_year": 2026, "topic": "tuition", "status": "official", "source_title": "Thông tin tuyển sinh 2026", "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/2026.pdf"},
        },
    ])
    return items


def test_affiliation_single_config_and_composite_author_contact():
    bm25 = BM25Index(_extended_regression_items(), "vi")
    never = _NeverCalledLLM()

    aff = answer_uet("không phải trang chính thức của trường à", bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert aff["status"] == "answered"
    assert aff["year"] is None and aff["policy_reason"] == "affiliation"
    assert get_bot_affiliation_statement(english=False) == aff["answer"]
    assert "Trương Bảo Kiên" not in aff["answer"]
    assert "25020207" not in aff["answer"]

    joint = answer_uet("ai làm ra chatbot này và cho xin hotline phòng tuyển sinh UET?", bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert joint["status"] == "answered"
    assert "Trương Bảo Kiên" in joint["answer"] and "024.3754 7865" in joint["answer"]
    assert len(joint["citations"]) == 1
    assert never.calls == 0


def test_multi_year_comparison_correction_and_missing_future_year():
    bm25 = BM25Index(_extended_regression_items(), "vi")
    never = _NeverCalledLLM()

    q1 = "điểm chuẩn AI UET 2026 và 2025 chênh mấy điểm vậy?"
    res1 = answer_uet(q1, bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert res1["status"] == "answered"
    assert "26,26" in res1["answer"] and "27.75" in res1["answer"] and "1,49" in res1["answer"]
    assert len(res1["citations"]) == 2

    q2 = "lộn, ý em là Khoa học máy tính, vẫn hai năm đó"
    res2 = answer_uet(q2, bm25, None, never, selected_year=2024, history=[{"role": "user", "content": q1}], generation_mode="natural_grounded")
    assert res2["status"] == "answered"
    assert "26,86" in res2["answer"] and "27.86" in res2["answer"] and "1 điểm" in res2["answer"]
    assert all(c["admission_year"] in {2026, 2025} for c in res2["citations"])

    multi_prog = answer_uet("so sánh điểm chuẩn CNTT và Khoa học máy tính UET năm 2026", bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert multi_prog["status"] == "answered"
    assert "25" in multi_prog["answer"] and "26,86" in multi_prog["answer"] and "1,86" in multi_prog["answer"]

    partial_yr = answer_uet("điểm chuẩn ngành CNTT UET năm 2027 và năm 2026 thế nào?", bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert partial_yr["status"] == "answered"
    assert "25" in partial_yr["answer"] and "2027" in partial_yr["answer"] and "chưa có dữ liệu" in partial_yr["answer"]
    assert never.calls == 0


def test_cross_source_composite_and_partial_followup():
    bm25 = BM25Index(_extended_regression_items(), "vi")
    never = _NeverCalledLLM()

    hsa_cut = answer_uet("lịch thi HSA năm 2027 dự kiến thế nào và điểm chuẩn ngành Trí tuệ nhân tạo 2026 bao nhiêu?", bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert hsa_cut["status"] == "answered"
    assert "nghiên cứu" in hsa_cut["answer"] and "26,26" in hsa_cut["answer"]
    assert len(hsa_cut["citations"]) == 2

    enrol_joint = answer_uet("hồ sơ nhập học UET 2026 cần giấy tờ gì, nộp ở đâu và có hotline liên hệ không?", bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert enrol_joint["status"] == "answered"
    assert "Studenthub" in enrol_joint["answer"] and "dkytuyensinh.uet.edu.vn" in enrol_joint["answer"] and "024.3754 7865" in enrol_joint["answer"]
    assert len(enrol_joint["citations"]) >= 3

    methods_scores = answer_uet("năm 2026 UET xét tuyển theo những cách nào, em có IELTS 6.5 và HSA 105 thì áp dụng ra sao?", bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert methods_scores["status"] == "answered"
    assert "1,0 điểm" in methods_scores["answer"] and "HSA 105" in methods_scores["answer"] and "chưa công bố" in methods_scores["answer"]

    partial_res = answer_uet("cho hỏi điểm chuẩn và học phí năm 2026", bm25, None, never, selected_year=2024, generation_mode="natural_grounded")
    assert partial_res["status"] == "clarification" or partial_res["status"] == "answered"
    follow_cntt = answer_uet("CNTT", bm25, None, never, selected_year=2024, history=[{"role": "user", "content": "cho hỏi điểm chuẩn và học phí năm 2026"}], generation_mode="natural_grounded")
    assert follow_cntt["status"] == "answered"
    assert "25" in follow_cntt["answer"] and "44.000.000 đồng" in follow_cntt["answer"]
    assert never.calls == 0

    class MockEnrolLLM:
        def generate_json(self, prompt, *, schema):
            return {"status": "answered", "answer_vi": "Thời gian nộp minh chứng từ 15/08/2026 đến 03/09/2026 [E1].", "cited_evidence_ids": ["E1"], "missing_scope_note": ""}

    mixed = answer_uet("thời tiết Hà Nội hôm nay thế nào và hạn cuối nộp minh chứng xét tuyển UET 2026 là bao giờ?", bm25, None, MockEnrolLLM(), selected_year=2024, generation_mode="natural_grounded")
    assert mixed["status"] == "answered"
    assert "ngoài phạm vi" in mixed["answer"].lower() and "15/08/2026" in mixed["answer"]
    assert len(mixed["citations"]) == 1
