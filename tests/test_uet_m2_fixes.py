"""Regression tests for M2 generalizable fixes across UET intent, retrieval, direct lookup, validation, ingress, and UI."""
from __future__ import annotations

import json
import os
from io import BytesIO
from pathlib import Path
import sqlite3
from wsgiref.util import setup_testing_defaults

import pytest

from campusai.deployment.uet_admission import DurableQueryAdmission
from campusai.deployment.uet_ingress import public_uet_ingress
from campusai.llm.client import LLMResponseError
from campusai.rag.uet_answer import answer_uet
from campusai.rag.uet_direct import try_direct_verified_answer
from campusai.rag.uet_evidence import _detected_topics, _requested_years, collect_uet_evidence
from campusai.rag.uet_grounded import validate_grounded_response
from campusai.rag.uet_intent import (
    classify_semantic_intent,
    extract_corpus_programmes,
    fuzzy_find_programme,
    is_english_query,
)
from campusai.retrieval.uet import programme_codes, retrieve_uet
from campusai.uet_web import (
    _dedup_citation_titles,
    _normalize_web_question,
    _reconcile_citation_year,
    _unsupported_exam_response,
    make_uet_wsgi_app,
)
from scripts.operations.uet_lite import load_lite_index


ROOT = Path(__file__).resolve().parents[1]
INDEX_DIR = ROOT / "data" / "uet" / "index-release-reviewed-final-20261129"
RELEASE_ARCHIVE = ROOT / "releases" / "uet" / "reviewed-index-20261129.zip"
UI_DIR = ROOT / "src" / "campusai" / "ui"


class _FailLLM:
    def generate_json(self, prompt, *, schema):
        raise AssertionError("Expected zero-LLM path, but generate_json was called")

    def generate_text(self, prompt, **kwargs):
        raise AssertionError("Expected zero-LLM path, but generate_text was called")


@pytest.fixture(scope="module")
def active_bm25(tmp_path_factory):
    if (INDEX_DIR / "bm25.json").exists() and (INDEX_DIR / "sources.json").exists():
        return load_lite_index(INDEX_DIR)
    import zipfile
    tmp_dir = tmp_path_factory.mktemp("uet_lite_index")
    with zipfile.ZipFile(RELEASE_ARCHIVE) as zf:
        for name in ("bm25.json", "sources.json"):
            (tmp_dir / name).write_bytes(zf.read(name))
    return load_lite_index(tmp_dir)


def test_extract_corpus_programmes_uses_latest_official_year_and_no_stale_cn16(active_bm25):
    bm25, _ = active_bm25
    by_code = dict(extract_corpus_programmes(bm25.items))
    assert by_code["CN3"] == "Vật lý kỹ thuật"
    assert by_code["CN8"] == "Khoa học máy tính"
    assert by_code["CN17"] == "Kỹ thuật Robot"
    assert "CN16" not in by_code


def test_is_english_query_handles_can_and_vietnamese_shorthand():
    assert is_english_query("Can you clarify how VNU-UET evaluates IELTS Academic 6.5 and SAT for 2026 entry?") is True
    assert is_english_query("hi ad, cho minh hoi cntt uet lay bn diem 2026 a") is False


def test_semantic_intent_routing_and_affiliation_guards():
    broad = classify_semantic_intent(
        "Trong năm 2026 UET tuyển bao nhiêu ngành đại học và sinh viên học tại các cơ sở nào?",
        has_programme=False,
        has_year=True,
    )
    assert broad["kind"] == "admissions"
    assert broad["intent"] == "programmes"

    doc_clause = classify_semantic_intent("lịch thi chính thức chưa ạ", has_programme=False, has_year=False)
    assert doc_clause["intent"] != "affiliation"

    plan_clause = classify_semantic_intent("UET đã công bố đề án tuyển sinh chính thức chưa?", has_programme=False, has_year=False)
    assert plan_clause["intent"] != "affiliation"

    portal = classify_semantic_intent(
        "Cổng web này có phải trang tuyển sinh chính thức của UET không?",
        has_programme=False,
        has_year=False,
    )
    assert portal == {"kind": "meta", "intent": "affiliation", "scores": portal["scores"]}

    oos = classify_semantic_intent("Tiện cho mình hỏi hôm nay ở Hà Nội trời có mưa không?", has_programme=False, has_year=False)
    assert oos["kind"] == "meta"
    assert oos["intent"] == "outside_scope"

    correction = classify_semantic_intent(
        "À nhầm, ý em là ngành Công nghệ sinh học CN21 cơ ạ.",
        has_programme=True,
        has_year=False,
    )
    assert correction["kind"] == "admissions"
    assert correction["intent"] is None


def test_retrieval_scholarships_typo_qhi_hsa_and_sat(active_bm25):
    bm25, _ = active_bm25
    assert programme_codes("Chính sách học bổng cho ngành CN18", "scholarships") == set()

    typo_rows = retrieve_uet(
        "Chi tieu CN20, CN21 voi ki thuat robot nam 2026",
        bm25,
        None,
        year=2026,
        topic="programmes",
        top_k=8,
    )
    typo_text = "\n".join(r["content"] for r in typo_rows)
    assert "CN17" in typo_text and "CN20" in typo_text and "CN21" in typo_text

    qhi_rows = retrieve_uet(
        "Đăng ký trên hệ thống chung thì mã trường UET là gì và cổng đăng ký trực tuyến là gì?",
        bm25,
        None,
        year=2026,
        topic=None,
        top_k=8,
    )
    assert any("QHI" in r["content"] for r in qhi_rows)

    hsa_rows = retrieve_uet(
        "Xét HSA vào UET năm 2026 còn hạn bao lâu và ngưỡng đầu vào từng nhóm ngành thế nào?",
        bm25,
        None,
        year=2026,
        topic="entry_threshold",
        top_k=8,
    )
    assert any("2.2.2." in r["content"] for r in hsa_rows)
    assert any("Ngưỡng đầu vào: 24" in r["content"] for r in hsa_rows)
    assert any("Ngưỡng đầu vào: 22" in r["content"] for r in hsa_rows)

    sat_ielts_rows = retrieve_uet(
        "Phương thức xét tuyển Explain IELTS Academic 6.5 and SAT for 2026 admissions",
        bm25,
        None,
        year=2026,
        topic="methods",
        top_k=8,
    )
    assert any("2.2.3." in r["content"] for r in sat_ielts_rows)
    assert any("6.5" in r["content"] and "9,0" in r["content"] for r in sat_ielts_rows)


def test_direct_verified_answers_and_multiturn_correction(active_bm25, monkeypatch):
    monkeypatch.setenv("CAMPUSAI_UET_GENERATION_MODE", "natural_grounded")
    bm25, _ = active_bm25
    llm = _FailLLM()

    # Single-programme programmes query
    r_cn8 = answer_uet(
        "Mã xét tuyển CN8 ở UET năm 2026 là ngành gì, mã ngành 7 số và chỉ tiêu bao nhiêu?",
        bm25, None, llm, selected_year=2026, generation_mode="natural_grounded", allow_provider_fallback=False,
    )
    assert r_cn8["status"] == "answered"
    assert "Khoa học máy tính" in r_cn8["answer"] and "7480101" in r_cn8["answer"] and "400" in r_cn8["answer"]

    # Multi-programme with typo (unaccented)
    r_multi = answer_uet(
        "Cho minh hoi nganh Khoa hoc du lieu CN20, Cong nghe sinh hoc CN21 voi ki thuat robot nam 2026 chi tieu bao nhieu?",
        bm25, None, llm, selected_year=2026, generation_mode="natural_grounded", allow_provider_fallback=False,
    )
    assert r_multi["status"] == "answered"
    for expected in ("CN20", "120", "CN21", "60", "CN17", "140"):
        assert expected in r_multi["answer"]
    assert "CN16" not in r_multi["answer"]

    # IELTS decimal conversion + bonus (normalized conversion phrase)
    q_ielts = _normalize_web_question(
        "Mình có IELTS Academic 7.5, năm 2026 quy đổi sang điểm Tiếng Anh được mấy điểm và cộng khuyến khích bao nhiêu?"
    )
    r_ielts = answer_uet(
        q_ielts, bm25, None, llm, selected_year=2026, generation_mode="natural_grounded", allow_provider_fallback=False,
    )
    assert r_ielts["status"] == "answered"
    assert "10 điểm" in r_ielts["answer"] and "1,25 điểm" in r_ielts["answer"]

    # English IELTS 6.5 + SAT
    r_en = answer_uet(
        "Could you explain how VNU-UET applies IELTS Academic 6.5 and SAT scores in 2026?",
        bm25, None, llm, selected_year=2026, generation_mode="natural_grounded", allow_provider_fallback=False,
    )
    assert r_en["status"] == "answered"
    assert "9.0/10" in r_en["answer"] and "1.0 point(s)" in r_en["answer"] and "SAT" in r_en["answer"] and "2 years" in r_en["answer"]

    # HSG direct admission + bonus + conditions
    q_hsg = _normalize_web_question(
        "Đạt giải Nhì học sinh giỏi quốc gia môn Tin học thì năm 2026 có được xét tuyển thẳng không và cộng mấy điểm nếu không dùng?"
    )
    r_hsg = answer_uet(
        q_hsg, bm25, None, llm, selected_year=2026, generation_mode="natural_grounded", allow_provider_fallback=False,
    )
    assert r_hsg["status"] == "answered"
    for expected in ("Tất cả các ngành", "3 năm", "tốt nghiệp THPT năm 2026", "2,5 điểm", "10%", "30 điểm"):
        assert expected in r_hsg["answer"]

    # Decree 179 scholarship membership check
    r_sch = answer_uet(
        "Học bổng Nghị định 179 năm 2026 áp dụng cho bao nhiêu ngành và mã CN18 có thuộc danh sách không?",
        bm25, None, llm, selected_year=2026, generation_mode="natural_grounded", allow_provider_fallback=False,
    )
    assert r_sch["status"] == "answered"
    assert "18/20" in r_sch["answer"] and "CN18" in r_sch["answer"]

    # Multi-turn self-correction preserves tuition topic (CN4 -> CN21)
    r_t1 = answer_uet(
        "Học phí cả năm của ngành Cơ kỹ thuật CN4 khóa 2026-2027 là bao nhiêu?",
        bm25, None, llm, generation_mode="natural_grounded", allow_provider_fallback=False,
    )
    r_t2 = answer_uet(
        "À nhầm, ý em là ngành Công nghệ sinh học CN21 cơ ạ.",
        bm25, None, llm,
        history=[
            {"role": "user", "content": "Học phí cả năm của ngành Cơ kỹ thuật CN4 khóa 2026-2027 là bao nhiêu?"},
            {"role": "assistant", "content": r_t1["answer"]},
        ],
        generation_mode="natural_grounded", allow_provider_fallback=False,
    )
    assert r_t2["topic"] == "tuition"
    assert "CN21" in r_t2["answer"] and "38.000.000" in r_t2["answer"]


def test_grounded_validator_missing_evidence_english_year_and_digit_descriptor():
    packed = {
        "E1": {
            "content": "Mã xét tuyển: CN8 | Tên ngành xét tuyển: Khoa học máy tính | Mã ngành: 7480101 | Số lượng tuyển sinh: 400",
            "metadata": {"admission_year": 2026, "topic": "programmes"},
        }
    }
    # Allows pure missing-evidence disclosure, English "2026 <noun>", and "7-digit" / "7 số" descriptor
    assert validate_grounded_response(
        {
            "status": "answered",
            "answer_vi": (
                "The 2026 quota for CN8 (7-digit major code 7480101) is 400 [E1]. "
                "The provided evidence does not mention the tuition fee."
            ),
            "cited_evidence_ids": ["E1"],
            "missing_scope_note": "",
        },
        packed,
    ) is True
    # Still blocks uncited critical factual claim
    with pytest.raises(LLMResponseError, match="Uncited critical UET clause"):
        validate_grounded_response(
            {
                "status": "answered",
                "answer_vi": "CN8 có 400 chỉ tiêu [E1] và áp dụng cho mọi phương thức.",
                "cited_evidence_ids": ["E1"],
                "missing_scope_note": "",
            },
            packed,
        )


def test_web_unsupported_exam_and_title_dedup(active_bm25):
    bm25, _ = active_bm25
    unsup = _unsupported_exam_response(
        "UET năm 2026 có xét tuyển bằng điểm thi Đánh giá tư duy TSA hoặc ACT không?",
        bm25.items,
        2026,
    )
    assert unsup is not None
    assert unsup["status"] == "insufficient_evidence"
    assert unsup["topic"] == "methods"
    assert unsup["citations"] == []

    # Supported exams must NOT trigger unsupported abstention
    assert _unsupported_exam_response("UET năm 2026 có xét tuyển bằng điểm HSA và SAT không?", bm25.items, 2026) is None

    deduped = _dedup_citation_titles({"citations": [{"title": "Thông báo 2026 / Thông báo 2026", "url": "https://uet.vnu.edu.vn"}]})
    assert deduped["citations"][0]["title"] == "Thông báo 2026"


def test_ingress_invalid_4xx_consumes_zero_admission_quota(active_bm25, tmp_path):
    bm25, manifest = active_bm25
    wsgi_app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    admission = DurableQueryAdmission(tmp_path, daily_limit=50, global_rpm=15, client_rpm=12)
    app = public_uet_ingress(
        wsgi_app,
        admission,
        host="api.example.test",
        origin="https://ui.example.test",
        trusted_proxy="127.0.0.1",
        fast_path_rpm=60,
    )

    def call(body: bytes, ctype: str = "application/json") -> int:
        env = {}
        setup_testing_defaults(env)
        env.update({
            "REQUEST_METHOD": "POST",
            "PATH_INFO": "/api/query",
            "REMOTE_ADDR": "127.0.0.1",
            "HTTP_HOST": "api.example.test",
            "HTTP_X_FORWARDED_FOR": "203.0.113.77",
            "HTTP_X_FORWARDED_PROTO": "https",
            "HTTP_ORIGIN": "https://ui.example.test",
            "CONTENT_TYPE": ctype,
            "CONTENT_LENGTH": str(len(body)),
            "wsgi.input": BytesIO(body),
        })
        status_holder = {}
        list(app(env, lambda st, hdrs, exc=None: status_holder.setdefault("status", int(st.split()[0]))))
        return status_holder["status"]

    assert call(b"{bad json") == 400
    assert call(json.dumps({"question": "Alo test"}).encode(), ctype="text/plain") == 415
    assert call(json.dumps({"question": "Alo test", "extra": 1}).encode()) == 400
    assert call(json.dumps({"question": "   "}).encode()) == 400
    assert call(json.dumps({"question": "Alo test", "admission_year": "2026"}).encode()) == 400
    assert call(json.dumps({"question": "Alo test", "history": [{"role": "system", "content": "x"}]}).encode()) == 400

    with sqlite3.connect(admission.path) as db:
        count = db.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
    assert count == 0


def test_ui_assets_safe_markdown_dedup_and_complete_tiles():
    html = (UI_DIR / "pages" / "admissions.html").read_text(encoding="utf-8")
    js = (UI_DIR / "scripts" / "admissions.js").read_text(encoding="utf-8")
    css = (UI_DIR / "styles" / "admissions.css").read_text(encoding="utf-8")

    assert 'data-question="Học phí ngành "' not in html
    assert 'data-question="Điểm chuẩn ngành "' not in html
    assert 'data-question="Học phí của UET là bao nhiêu?"' in html
    assert "dedupTitleSegments" in js
    assert "cite-chip-punct" in js and ".cite-chip.cite-chip-punct" in css
    assert "answer-table" in js and ".answer-table" in css
    assert "answer-olist" in js and ".answer-olist" in css
    assert "innerHTML" not in js


def _post_query(app, question: str, *, year: int | None = 2026) -> dict:
    body = json.dumps({"question": question, "admission_year": year}).encode("utf-8")
    env = {}
    setup_testing_defaults(env)
    env.update({
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/query",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(body)),
        "wsgi.input": BytesIO(body),
    })
    return json.loads(b"".join(app(env, lambda _st, _hdrs, _exc=None: None)))


def test_unsupported_exam_avoids_non_exam_acronyms_and_catches_lowercase_exams(active_bm25):
    bm25, _ = active_bm25
    # Common uppercase acronyms and open "điểm thi nào" / "which exam" queries must not abstain
    for ok_prompt in (
        "AD ơi, năm 2026 trường UET xét tuyển dùng điểm thi nào vậy?",
        "Em có GPA khá cao thì năm 2026 UET xét tuyển bằng điểm thi nào?",
        "Ngành DS bên UET năm 2026 xét tuyển theo điểm thi nào thế?",
        "Which exam score does UET accept for 2026 admission?",
        "Năm 2026 UET có xét tuyển bằng điểm SAT hoặc ACT không?",
    ):
        assert _unsupported_exam_response(ok_prompt, bm25.items, 2026) is None

    # Lowercase unsupported external exams in exam-noun context must abstain directly
    for unsup_prompt in (
        "Trường ĐH Công nghệ năm 2026 có xét tuyển bằng điểm thi tsa hay act không?",
        "Năm 2026 UET có nhận chứng chỉ topik hoặc gmat để xét tuyển không?",
    ):
        resp = _unsupported_exam_response(unsup_prompt, bm25.items, 2026)
        assert resp is not None
        assert resp["status"] == "insufficient_evidence"
        assert resp["direct_response"] is True


def test_hsg_citation_year_reconciliation_sets_official_year(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    res = _post_query(
        app,
        "Thí sinh đoạt giải Nhì học sinh giỏi quốc gia môn Tin học năm 2025 thì năm 2026 có được xét tuyển thẳng mọi ngành của UET không, và nếu không dùng quyền đó thì cộng mấy điểm?",
        year=2026,
    )
    assert res["status"] == "answered"
    assert res["year"] == 2026
    assert res["citations"]
    assert all(c["admission_year"] == 2026 for c in res["citations"])
    assert "Tất cả các ngành" in res["answer"] and "2,5" in res["answer"]

    reconciled = _reconcile_citation_year({"status": "answered", "year": 2025, "citations": [{"admission_year": 2026}]})
    assert reconciled["year"] == 2026


def test_grounded_validator_blocks_uncited_claim_piggyback_and_4digit_year_code():
    packed = {
        "E1": {
            "content": "Mã xét tuyển: CN8 | Tên ngành xét tuyển: Khoa học máy tính | Số lượng tuyển sinh: 400",
            "metadata": {"admission_year": 2026, "topic": "programmes"},
        }
    }
    assert validate_grounded_response(
        {
            "status": "answered",
            "answer_vi": "Năm 2026 chỉ tiêu CN8 là 400 [E1]. Tài liệu chưa đề cập mức học phí.",
            "cited_evidence_ids": ["E1"],
            "missing_scope_note": "",
        },
        packed,
    ) is True

    for bypass in (
        "Ngành CN8 có 400 chỉ tiêu [E1]. Ngành CN8 được miễn học phí và áp dụng tuyển thẳng nhưng không đề cập lịch học.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Ngành CN8 không áp dụng xét tuyển học bạ nhưng tài liệu không đề cập học phí.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Ngành CN8 được miễn học phí, chưa đề cập lịch học.",
    ):
        with pytest.raises(LLMResponseError, match="Uncited critical UET clause"):
            validate_grounded_response(
                {"status": "answered", "answer_vi": bypass, "cited_evidence_ids": ["E1"], "missing_scope_note": ""},
                packed,
            )

    with pytest.raises(LLMResponseError, match="UET numeric value is not in cited evidence"):
        validate_grounded_response(
            {
                "status": "answered",
                "answer_vi": "Năm 2026 CN8 có mã 4 số là 400 [E1].",
                "cited_evidence_ids": ["E1"],
                "missing_scope_note": "",
            },
            packed,
        )


def test_english_smart_typography_and_academic_period_normalization(active_bm25):
    bm25, manifest = active_bm25
    q = "How much is VNU-UET’s annual tuition for Materials Engineering (CN19) in 2026–2027?"
    assert is_english_query(q) is True
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    res = _post_query(app, q, year=2026)
    assert res["status"] == "answered"
    assert "38.000.000" in res["answer"] and "CN19" in res["answer"]
    assert "academic year 2026-2027" in res["answer"]
    assert "chưa có dữ liệu" not in res["answer"].lower()


def test_affiliation_with_year_and_no_portal_fuzzy_collision(active_bm25):
    bm25, manifest = active_bm25
    q = "Trang web này có phải cổng thông tin tuyển sinh chính thức năm 2026 của VNU-UET không?"
    assert fuzzy_find_programme(q, extract_corpus_programmes(bm25.items)) == ""
    sem = classify_semantic_intent(q, has_programme=False, has_year=True)
    assert sem["kind"] == "meta" and sem["intent"] == "affiliation"

    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    res = _post_query(app, q, year=2026)
    assert res["status"] == "answered"
    assert res["policy_reason"] == "affiliation"
    assert res["direct_response"] is True
    assert "tuyensinh.uet.vnu.edu.vn" in res["answer"]


def test_comma_less_oos_price_and_admissions_mixed_query(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    res = _post_query(
        app,
        "Hôm nay giá vàng bao nhiêu với học phí ngành Kỹ thuật xây dựng CN5 khóa 2026-2027 là mấy triệu?",
        year=2026,
    )
    assert res["status"] == "answered"
    assert "ngoài phạm vi" in res["answer"].lower()
    assert "44.000.000" in res["answer"] and "CN5" in res["answer"]


def test_decree_dynamic_extraction_and_non_listed_hsg_subject_with_major(active_bm25):
    bm25, manifest = active_bm25
    direct_src = (Path(__file__).resolve().parents[1] / "src" / "campusai" / "rag" / "uet_direct.py").read_text(encoding="utf-8")
    assert "179/2026/NĐ-CP" not in direct_src

    assert programme_codes("Đạt giải Nhất HSG quốc gia môn Tiếng Anh năm 2026 xét tuyển thẳng CN1", "methods") == set()

    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    res = _post_query(
        app,
        "Đạt giải Nhất học sinh giỏi quốc gia môn Tiếng Anh năm 2026 có được xét tuyển thẳng vào ngành CN1 của UET không?",
        year=2026,
    )
    assert res["status"] == "answered"
    assert res["direct_lookup"] is True
    for expected in ("Toán", "Tin học", "Vật lý", "Hóa học", "Sinh học", "không có môn Tiếng Anh", "3,0 điểm"):
        assert expected in res["answer"]

    absent = _post_query(app, "Ngành CN99 năm 2026 có được xét tuyển thẳng không?", year=2026)
    assert absent["status"] == "insufficient_evidence"


def test_cutoff_comparison_range_keeps_both_years_and_english_mixed_major_name(active_bm25):
    bm25, manifest = active_bm25
    for q in (
        "Compare CN8 cutoff scores in 2025-2026.",
        "How did CN1 cutoff scores change in 2025-2026?",
    ):
        nq = _normalize_web_question(q)
        assert "academic year" not in nq.lower()
        assert _requested_years(nq) == {2025, 2026}
        ev = collect_uet_evidence(nq, bm25, None, selected_year=2026)
        ev_years = {row.get("metadata", {}).get("admission_year") for row in ev["evidence"]}
        assert {2025, 2026}.issubset(ev_years)

    assert is_english_query("What is the 2026 tuition fee for ngành Kỹ thuật máy tính (CN2)?") is True
    assert is_english_query("Học phí ngành Computer Science (CN8) năm 2026 là bao nhiêu?") is False
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    en_res = _post_query(app, "What is the 2026 tuition fee for ngành Kỹ thuật máy tính (CN2)?", year=2026)
    assert en_res["status"] == "answered"
    assert "44.000.000" in en_res["answer"] and "academic year 2026-2027" in en_res["answer"]


def test_unsupported_exam_handles_hyphenated_lowercase_direct_accept_and_diem_thi_routing(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)

    vsat_res = _post_query(app, "Năm 2026 UET có nhận điểm thi v-sat hay gre không?", year=2026)
    assert vsat_res["status"] == "insufficient_evidence"
    assert vsat_res["direct_response"] is True
    assert "V-SAT" in vsat_res["answer"] and "GRE" in vsat_res["answer"]

    en_res = _post_query(app, "Does UET accept act or gmat for 2026 admission?", year=2026)
    assert en_res["status"] == "insufficient_evidence"
    assert en_res["direct_response"] is True
    assert "ACT" in en_res["answer"] and "GMAT" in en_res["answer"]

    assert _unsupported_exam_response("Does UET accept direct admission for 2026?", bm25.items, 2026) is None

    mock_q = "Năm 2026 UET có nhận điểm thi thử hay điểm phỏng vấn không?"
    assert _unsupported_exam_response(mock_q, bm25.items, 2026) is None
    ev = collect_uet_evidence(_normalize_web_question(mock_q), bm25, None, selected_year=2026)
    assert ev["status"] != "clarification"
    assert ev["topic"] == "methods"


def test_grounded_validator_blocks_contrast_and_eligibility_prohibition_bypasses():
    packed = {
        "E1": {
            "content": "Mã xét tuyển: CN8 | Tên ngành xét tuyển: Khoa học máy tính | Số lượng tuyển sinh: 400",
            "metadata": {"admission_year": 2026, "topic": "programmes"},
        }
    }
    assert validate_grounded_response(
        {
            "status": "answered",
            "answer_vi": "Năm 2026 chỉ tiêu CN8 là 400 [E1]. Tài liệu chưa đề cập chỉ tiêu bổ sung, học phí.",
            "cited_evidence_ids": ["E1"],
            "missing_scope_note": "",
        },
        packed,
    ) is True

    for bypass in (
        "Ngành CN8 có 400 chỉ tiêu [E1]. Thí sinh tự do không đủ điều kiện nộp hồ sơ, song tài liệu không đề cập học phí.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Ngành Khoa học máy tính bị cấm đăng ký nguyện vọng, mặc dù tài liệu không đề cập học phí.",
        "CN8 has quota 400 [E1]. Independent candidates are ineligible to register, though the source does not mention tuition.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Trong khi đó thí sinh tự do bị loại hồ sơ nhưng tài liệu không đề cập học phí.",
    ):
        with pytest.raises(LLMResponseError, match="Uncited critical UET clause"):
            validate_grounded_response(
                {"status": "answered", "answer_vi": bypass, "cited_evidence_ids": ["E1"], "missing_scope_note": ""},
                packed,
            )


def test_oos_con_joiner_split_and_unaccented_shorthand_with_english_noun(active_bm25):
    bm25, manifest = active_bm25
    assert is_english_query("Nam 2026 UET co xet score SAT ko?") is False

    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    res = _post_query(
        app,
        "Hôm nay giá vàng bao nhiêu còn học phí ngành Kỹ thuật xây dựng CN5 năm học 2026-2027 là bao nhiêu?",
        year=2026,
    )
    assert res["status"] == "answered"
    assert "ngoài phạm vi" in res["answer"].lower()
    assert "44.000.000" in res["answer"] and "CN5" in res["answer"]


def test_english_query_handles_mixed_vi_major_names_and_nhat_ban_khong_gian(active_bm25):
    bm25, manifest = active_bm25
    for en_prompt in (
        "What is the quota for ngành Khoa học máy tính (CN8)?",
        "What is the 2026 tuition fee for ngành Công nghệ thông tin định hướng thị trường Nhật Bản (CN1)?",
        "How many seats does ngành Khoa học máy tính (CN8) have in 2026?",
        "What are the entry thresholds for ngành Kỹ thuật Robot (CN17) in 2026?",
        "What is the 2026 quota for ngành Kỹ thuật không gian (CN7)?",
    ):
        assert is_english_query(en_prompt) is True

    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)
    r_cn8 = _post_query(app, "What is the quota for ngành Khoa học máy tính (CN8)?", year=2026)
    assert r_cn8["status"] == "answered" and "400" in r_cn8["answer"]
    assert "chỉ tiêu tuyển sinh" not in r_cn8["answer"].lower()

    r_cn1 = _post_query(
        app,
        "What is the 2026 tuition fee for ngành Công nghệ thông tin định hướng thị trường Nhật Bản (CN1)?",
        year=2026,
    )
    assert r_cn1["status"] == "answered" and "44.000.000" in r_cn1["answer"]
    assert "academic year 2026-2027" in r_cn1["answer"]


def test_grounded_validator_condition_rule_parity_causal_split_and_chi_so_chi_tiet():
    packed = {
        "E1": {
            "content": "Mã xét tuyển: CN8 | Tên ngành xét tuyển: Khoa học máy tính | Số lượng tuyển sinh: 400",
            "metadata": {"admission_year": 2026, "topic": "programmes"},
        }
    }
    for valid in (
        "Năm 2026 chỉ tiêu CN8 là 400 [E1]. Tài liệu chưa đề cập chỉ số phụ hay học phí.",
        "Năm 2026 chỉ tiêu CN8 là 400 [E1]. Tài liệu chưa đề cập chi tiết học phí.",
    ):
        assert validate_grounded_response(
            {"status": "answered", "answer_vi": valid, "cited_evidence_ids": ["E1"], "missing_scope_note": ""},
            packed,
        ) is True

    for bypass in (
        "Ngành CN8 có 400 chỉ tiêu [E1]. Thí sinh chỉ cần nộp bản sao, tài liệu không đề cập học phí.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Ngoại trừ thí sinh tự do vì tài liệu không đề cập học phí.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Trừ trường hợp thí sinh quốc tế vì tài liệu không đề cập học phí.",
        "CN8 has quota 400 [E1]. Except international applicants since the source does not mention tuition.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Thí sinh bị từ chối hồ sơ nếu thiếu chứng chỉ, vì nguồn không nêu học phí.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Thí sinh bắt buộc thi bổ sung, tuy vậy tài liệu chưa đề cập học phí.",
        "CN8 has quota 400 [E1]. International candidates are excluded from this track, while the source does not mention tuition.",
    ):
        with pytest.raises(LLMResponseError, match="Uncited critical UET clause"):
            validate_grounded_response(
                {"status": "answered", "answer_vi": bypass, "cited_evidence_ids": ["E1"], "missing_scope_note": ""},
                packed,
            )


def test_unsupported_exam_scores_dung_diem_in_year_and_increase_range_preservation(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)

    r_gre = _post_query(app, "Does UET accept gre scores for 2026?", year=2026)
    assert r_gre["status"] == "insufficient_evidence" and r_gre["direct_response"] is True
    assert "GRE" in r_gre["answer"]

    r_vsat = _post_query(app, "UET có dùng điểm v-sat để xét tuyển năm 2026 không?", year=2026)
    assert r_vsat["status"] == "insufficient_evidence" and r_vsat["direct_response"] is True
    assert "V-SAT" in r_vsat["answer"]

    r_multi = _post_query(app, "Does UET take topik or act in 2026?", year=2026)
    assert r_multi["status"] == "insufficient_evidence" and r_multi["direct_response"] is True
    assert "TOPIK" in r_multi["answer"] and "ACT" in r_multi["answer"]

    for ok_prompt in (
        "Does UET accept international certificates for 2026?",
        "UET có nhận chứng chỉ ngoại ngữ không?",
    ):
        assert _unsupported_exam_response(ok_prompt, bm25.items, 2026) is None

    nq = _normalize_web_question("Did CN19 tuition increase in 2025-2026?")
    assert "academic year" not in nq.lower()
    assert _requested_years(nq) == {2025, 2026}


def test_unsupported_exam_boundary_no_midword_backtrack_article_repeated_nouns_and_ap_ib(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)

    for ok_prompt in (
        "Does UET accept online applications in 2026?",
        "Does UET accept original transcripts in 2026?",
        "Does UET accept electronic transcripts in 2026?",
        "Does UET accept conditional admission in 2026?",
        "Does UET accept independent applicants in 2026?",
        "Does UET accept bachelor degrees in 2026?",
        "Does UET accept second degrees in 2026?",
        "Does UET accept an English test in 2026?",
    ):
        assert _unsupported_exam_response(ok_prompt, bm25.items, 2026) is None

    duol_res = _post_query(app, "Does UET take Duolingo English Test or PTE in 2026?", year=2026)
    assert duol_res["status"] == "insufficient_evidence" and duol_res["direct_response"] is True
    assert "DUOL," not in duol_res["answer"] and "PTE" in duol_res["answer"]

    pte_res = _post_query(app, "Does UET recognize a pte certificate for 2026?", year=2026)
    assert pte_res["status"] == "insufficient_evidence" and pte_res["direct_response"] is True
    assert "PTE" in pte_res["answer"]

    gre_act_res = _post_query(app, "Does UET accept gre scores or act scores for 2026?", year=2026)
    assert gre_act_res["status"] == "insufficient_evidence" and gre_act_res["direct_response"] is True
    assert "GRE" in gre_act_res["answer"] and "ACT" in gre_act_res["answer"]

    ap_ib_res = _post_query(app, "Does UET accept AP or IB scores in 2026?", year=2026)
    assert ap_ib_res["status"] == "insufficient_evidence" and ap_ib_res["direct_response"] is True
    assert "AP" in ap_ib_res["answer"] and "IB" in ap_ib_res["answer"]


def test_english_query_strips_coded_and_uncoded_vi_majors_including_ban_dan(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)

    for en_prompt in (
        "Does UET offer ngành Trí tuệ nhân tạo (CN12) in 2026?",
        "What is the 2026 quota for ngành Vật lý kỹ thuật và công nghệ bán dẫn?",
        "Does UET offer ngành Vật lý kỹ thuật và công nghệ bán dẫn in 2026?",
    ):
        assert is_english_query(en_prompt) is True

    for vi_prompt in (
        "What is điểm chuẩn CN8 năm 2026?",
        "What is học phí ngành Vật lý kỹ thuật và công nghệ bán dẫn?",
        "Does UET có xét tuyển ngành Trí tuệ nhân tạo (CN12) năm 2026 không?",
    ):
        assert is_english_query(vi_prompt) is False

    r_cn12 = _post_query(app, "Does UET offer ngành Trí tuệ nhân tạo (CN12) in 2026?", year=2026)
    assert r_cn12["status"] == "answered" and "320" in r_cn12["answer"]
    assert "chỉ tiêu tuyển sinh" not in r_cn12["answer"].lower()

    r_cn3 = _post_query(app, "What is the 2026 quota for ngành Vật lý kỹ thuật và công nghệ bán dẫn?", year=2026)
    assert r_cn3["status"] == "answered" and "160" in r_cn3["answer"]
    assert "chỉ tiêu tuyển sinh" not in r_cn3["answer"].lower()


def test_grounded_validator_blocks_uncited_neu_doi_voi_and_allows_chi_nhanh_chi_muc():
    packed = {
        "E1": {
            "content": "Mã xét tuyển: CN8 | Tên ngành xét tuyển: Khoa học máy tính | Số lượng tuyển sinh: 400",
            "metadata": {"admission_year": 2026, "topic": "programmes"},
        }
    }
    for valid in (
        "Năm 2026 chỉ tiêu CN8 là 400 [E1]. Tài liệu chưa đề cập chi nhánh đào tạo hay học phí.",
        "Năm 2026 chỉ tiêu CN8 là 400 [E1]. Tài liệu chưa đề cập chi mục hay học phí.",
        "Năm 2026 chỉ tiêu CN8 là 400 [E1]. Nếu thí sinh nộp muộn thì cần kiểm tra thông báo [E1].",
    ):
        assert validate_grounded_response(
            {"status": "answered", "answer_vi": valid, "cited_evidence_ids": ["E1"], "missing_scope_note": ""},
            packed,
        ) is True

    for bypass in (
        "Ngành CN8 có 400 chỉ tiêu [E1]. Nếu thí sinh nộp muộn thì tài liệu không đề cập học phí.",
        "Ngành CN8 có 400 chỉ tiêu [E1]. Đối với thí sinh quốc tế thì tài liệu không đề cập học phí.",
    ):
        with pytest.raises(LLMResponseError, match="Uncited critical UET clause"):
            validate_grounded_response(
                {"status": "answered", "answer_vi": bypass, "cited_evidence_ids": ["E1"], "missing_scope_note": ""},
                packed,
            )


def test_english_query_allows_uncoded_may_tinh_majors_and_exam_check_skips_generic_modifiers(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)

    for en_prompt in (
        "Does UET offer ngành Khoa học máy tính in 2026?",
        "Does UET have ngành Mạng máy tính và truyền thông dữ liệu in 2026?",
    ):
        assert is_english_query(en_prompt) is True

    assert is_english_query("Ngành Khoa học máy tính năm 2026 lấy mấy điểm vậy?") is False

    r_cs = _post_query(app, "Does UET offer ngành Khoa học máy tính in 2026?", year=2026)
    assert r_cs["status"] == "answered"
    assert "2026" in r_cs["answer"] and "Khoa học máy tính" in r_cs["answer"] and "Năm 2026" not in r_cs["answer"]

    for generic_prompt in (
        "Does UET accept language tests in 2026?",
        "Does UET accept health certificates in 2026?",
        "Does UET accept entrance exams in 2026?",
    ):
        assert _unsupported_exam_response(generic_prompt, bm25.items, 2026) is None

    alevel_res = _unsupported_exam_response("Does UET accept A-Level or IB in 2026?", bm25.items, 2026)
    assert alevel_res is not None
    assert "A-Level" in alevel_res["answer"] and "IB" in alevel_res["answer"]


def test_universal_off_domain_boundary_school_code_and_source_pool(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)

    for vi_oos in (
        "code cho mình bài sort bằng python đi",
        "lỗi 404 là gì",
        "ai vô địch world cup 2022",
        "Tiền phòng ký túc xá UET một tháng bao nhiêu?",
        "UET có đào tạo hệ vừa học vừa làm không?",
    ):
        res = _post_query(app, vi_oos, year=2026)
        assert res["status"] == "insufficient_evidence", vi_oos
        assert res["policy_reason"] == "outside_scope", vi_oos
        assert "tuyển sinh đại học chính quy" in res["answer"].lower(), vi_oos

    for banter in ("2 + 2 bằng mấy", "hôm nay ăn gì ngon?", "bot thông minh ghê", "haha đùa tí thôi"):
        res_b = _post_query(app, banter, year=2026)
        assert res_b["status"] == "answered", banter
        assert res_b["policy_reason"] == "banter", banter

    en_oos = _post_query(app, "how to cook pho bo?", year=2026)
    assert en_oos["status"] == "insufficient_evidence" and en_oos["policy_reason"] == "outside_scope"
    assert "VNU-UET undergraduate admissions" in en_oos["answer"]

    for casual in ("asdfghjkl", "haha lol", "alo?"):
        res = _post_query(app, casual, year=2026)
        assert res["status"] == "answered"
        assert res["direct_response"] is True

    qhi = _post_query(app, "Mã trường UET là gì?", year=2026)
    assert qhi["status"] == "answered" and "QHI" in qhi["answer"] and len(qhi["citations"]) == 1

    from campusai.rag.uet_evidence import collect_uet_evidence
    sc = collect_uet_evidence("Nguồn tuyển sinh đại học chính quy năm 2026 gồm những thí sinh nào?", bm25, None, selected_year=2026)
    assert sc["topic"] == "methods"
    assert "2.1. Nguồn tuyển" in sc["evidence"][0]["content"]


def test_nam_nay_provincial_hsg_online_ielts_academic_range_and_applications_portal(active_bm25):
    bm25, manifest = active_bm25
    app = make_uet_wsgi_app(bm25, None, _FailLLM(), manifest=manifest)

    # First-turn "năm nay" resolves cleanly with dropdown year instead of false clarification
    cn19 = _post_query(app, "Chỉ tiêu ngành CN19 năm nay là bao nhiêu bạn nhỉ?", year=2026)
    assert cn19["status"] == "answered" and "120" in cn19["answer"]

    # Provincial / VNU-HSG uses 7.2(b) bonus (+1.5, academic rank), never national direct admission (+3.0)
    prov = _post_query(app, "Giải nhất học sinh giỏi cấp tỉnh môn Hóa học cộng bao nhiêu điểm và điều kiện thế nào?", year=2026)
    assert prov["status"] == "answered" and "1,5" in prov["answer"] and "không phải xét tuyển thẳng cấp quốc gia" in prov["answer"].lower()

    # English "the 2026-2027 annual tuition" does not emit spurious 2027 missing-year warning
    en_fee = _post_query(app, "How much is the 2026-2027 annual tuition fee for CN18?", year=2026)
    assert en_fee["status"] == "answered" and "38.000.000" in en_fee["answer"]
    assert "2027;" not in en_fee["answer"] and "for 2027" not in en_fee["answer"]

    # Score before/after IELTS + online IELTS rejection resolve deterministically
    online = _post_query(app, "Chứng chỉ IELTS thi trực tuyến có dùng xét tuyển được không?", year=2026)
    assert online["status"] == "answered" and "không chấp nhận" in online["answer"].lower()
    ielts_vi = _post_query(app, "Chứng chỉ IELTS đạt 6.5 quy đổi điểm tiếng Anh bao nhiêu?", year=2026)
    assert ielts_vi["status"] == "answered" and "9,0" in ielts_vi["answer"]
    ielts_en = _post_query(app, "What is the conversion score for a 6.5 IELTS certificate in 2026?", year=2026)
    assert ielts_en["status"] == "answered" and "9.0" in ielts_en["answer"]

    # Applications quota + online registration URL (not hijacked by physical office contact)
    apps = _post_query(app, "Đăng ký nguyện vọng xét tuyển tối đa mấy nguyện vọng và tại địa chỉ web nào?", year=2026)
    assert apps["status"] == "answered" and "15" in apps["answer"] and "dkytuyensinh.uet.edu.vn" in apps["answer"]

    # Prediction framed with combination token (A00) still triggers cutoff reference without LLM 502
    pred = _post_query(app, "Em được 26,8 điểm khối A00 liệu có đỗ ngành CN11 không?", year=2026)
    assert pred["status"] == "answered" and "không thể cam kết" in pred["answer"].lower() and "27,78" in pred["answer"]
