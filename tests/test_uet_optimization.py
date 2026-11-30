"""Regression tests for semantic intent, author config, direct lookup, fallback, and versioned caching."""
from io import BytesIO
import json
from pathlib import Path
from wsgiref.util import setup_testing_defaults

import pytest

from campusai.deployment.config.bot_identity import get_bot_author_statement, load_bot_identity
from campusai.llm.client import LLMProviderError, LLMRateLimitError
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
