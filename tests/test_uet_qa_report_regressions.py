"""Regression and generalization tests for CampusAI QA report (CA-01 through CA-09, UI-08).

Uses synthetic multi-year, multi-method, and multi-stage fixtures (with mutated values to prove
non-hardcoded dynamic extraction) and simulated upstream provider errors via the normal WSGI
entry point. Zero live production calls.
"""
from __future__ import annotations

from io import BytesIO
import json

import pytest

from campusai.llm.client import LLMProviderError, LLMRateLimitError
from campusai.rag.uet_answer import answer_uet
from campusai.rag.uet_direct import build_provider_fallback
from campusai.rag.uet_media import retrieve_uet_media
from campusai.retrieval.bm25_index import BM25Index
from campusai.uet_web import make_uet_wsgi_app


def _make_record(
    rec_id: str,
    content: str,
    *,
    topic: str,
    year: int = 2026,
    url: str = "https://tuyensinh.uet.vnu.edu.vn/thong-bao-test/",
    title: str = "Thông báo tuyển sinh UET",
    status: str = "official",
) -> dict:
    return {
        "id": rec_id,
        "chunk_id": rec_id,
        "content": content,
        "heading_path": [title],
        "page": 1,
        "metadata": {
            "topic": topic,
            "admission_year": year,
            "canonical_url": url,
            "source_title": title,
            "status": status,
            "publication_status": "verified_official_source",
        },
    }


def _build_multi_year_fixture(*, hsa_90_a00: str = "24,49", cn8_2026_cutoff: str = "26,86", include_checklist: bool = True) -> BM25Index:
    """Build a 2-year (2025, 2026), multi-method (THPT/30, HSA/150), multi-stage enrolment fixture."""
    items = [
        # Cutoffs across 2025 & 2026
        _make_record(
            "cut-2026-cn8",
            f"Mã ngành: 7480101 | Ngành đào tạo: Khoa học máy tính | Mã xét tuyển: CN8 | Điểm trúng tuyển: {cn8_2026_cutoff} | Tiêu chí phụ: NV <= 1",
            topic="cutoff",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2026/",
            title="Thông báo điểm trúng tuyển năm 2026",
        ),
        _make_record(
            "cut-2025-cn8",
            "Mã ngành: 7480101 | Ngành đào tạo: Khoa học máy tính | Mã xét tuyển: CN8 | Điểm trúng tuyển: 27,86",
            topic="cutoff",
            year=2025,
            url="https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2025/",
            title="Thông báo điểm trúng tuyển năm 2025",
        ),
        _make_record(
            "cut-2026-cn1",
            "Mã ngành: 7480201 | Ngành đào tạo: Công nghệ thông tin | Mã xét tuyển: CN1 | Điểm trúng tuyển: 25",
            topic="cutoff",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2026/",
            title="Thông báo điểm trúng tuyển năm 2026",
        ),
        _make_record(
            "cut-2026-cn2",
            "Mã ngành: 7480106 | Ngành đào tạo: Kỹ thuật máy tính | Mã xét tuyển: CN2 | Điểm trúng tuyển: 26,10",
            topic="cutoff",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2026/",
            title="Thông báo điểm trúng tuyển năm 2026",
        ),
        # Entry thresholds (2026)
        _make_record(
            "thr-2026-head",
            "Ngưỡng bảo đảm chất lượng đầu vào năm 2026 áp dụng thống nhất với tất cả các phương thức sau khi quy đổi về thang 30.",
            topic="entry_threshold",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/nguong-hsa-2026/",
            title="Thông báo ngưỡng đầu vào và quy đổi điểm 2026",
        ),
        _make_record(
            "thr-2026-cn8",
            "Mã ngành: 7480101 | Ngành đào tạo: Khoa học máy tính | Mã xét tuyển: CN8 | Ngưỡng đầu vào: 24",
            topic="entry_threshold",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/nguong-hsa-2026/",
            title="Thông báo ngưỡng đầu vào và quy đổi điểm 2026",
        ),
        # HSA 2026 rule + formula + conversion table (ONLY for 2026; 2025 intentionally lacks table)
        _make_record(
            "meth-2026-hsa-rule",
            "2.2.2. Xét tuyển theo kết quả thi Đánh giá năng lực (HSA) do ĐHQGHN tổ chức còn thời hạn sử dụng 2 năm cho tất cả các ngành tuyển sinh năm 2026.",
            topic="methods",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/de-an-2026/",
            title="Thông tin tuyển sinh 2026",
        ),
        _make_record(
            "meth-2026-hsa-formula",
            "UET năm 2026, xét tuyển theo điểm thi HSA. Điểm XT = (điểm HSA quy đổi + điểm cộng (nếu có)) + điểm ưu tiên (nếu có). Xem bảng tra cứu điểm HSA quy đổi theo tổ hợp A00.",
            topic="methods",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/nguong-hsa-2026/",
            title="Thông báo ngưỡng đầu vào và quy đổi điểm 2026",
        ),
        _make_record(
            "meth-2026-hsa-table",
            (
                "UET năm 2026. Quy đổi điểm thi HSA sang thang 30 của tổ hợp A00. Bảng tra HSA 88–110.\n"
                f"HSA 90: {hsa_90_a00} điểm A00; thứ hạng 74,77%.\n"
                "HSA 105: 26,75 điểm A00; thứ hạng 95,12%.\n"
                "HSA 106: 26,95 điểm A00; thứ hạng 95,88%."
            ),
            topic="methods",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/nguong-hsa-2026/",
            title="Thông báo ngưỡng đầu vào và quy đổi điểm 2026",
        ),
        # Tuition 2026-2027 (CN1 & CN8; CN2 intentionally omitted to test missing-cell coverage)
        _make_record(
            "tui-2026-cn1",
            "Ngành đào tạo: Công nghệ thông tin | Mã xét tuyển: CN1 | Học phí năm học 2026-2027: 44.000.000 đồng",
            topic="tuition",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/hoc-phi-2026.pdf",
            title="Thông tin tuyển sinh 2026 (mục 10.2)",
        ),
        _make_record(
            "tui-2026-cn8",
            "Ngành đào tạo: Khoa học máy tính | Mã xét tuyển: CN8 | Học phí năm học 2026-2027: 44.000.000 đồng",
            topic="tuition",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/hoc-phi-2026.pdf",
            title="Thông tin tuyển sinh 2026 (mục 10.2)",
        ),
        # Campus location for K71
        _make_record(
            "prog-2026-hoalac",
            "Địa điểm đào tạo: Tân sinh viên K71 (QH-2026) Trường ĐH Công nghệ học tập tại cơ sở Hòa Lạc.",
            topic="programmes",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/de-an-2026/",
            title="Thông tin tuyển sinh 2026",
        ),
        # Enrolment Stage 1: Application proofs on Studenthub
        _make_record(
            "enr-2026-proof-portal",
            "Thí sinh nộp Online tại Website Studenthub => Thông tin đào tạo => Minh chứng xét tuyển từ 15/08/2026 đến 03/09/2026.",
            topic="enrolment",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/minh-chung-2026/",
            title="Hướng dẫn nộp minh chứng xét tuyển 2026",
        ),
        _make_record(
            "enr-2026-proof-row",
            "TT: 2 | Phương thức trúng tuyển: Theo kết quả thi THPT năm 2026 | Minh chứng theo hồ sơ đăng ký xét tuyển trực tuyến: Giấy chứng nhận kết quả thi THPT.",
            topic="enrolment",
            year=2026,
            url="https://tuyensinh.uet.vnu.edu.vn/minh-chung-2026/",
            title="Hướng dẫn nộp minh chứng xét tuyển 2026",
        ),
    ]
    if include_checklist:
        items.extend([
            _make_record(
                "enr-2026-online-checklist",
                "Hồ sơ nhập học trực tuyến khóa QH-2026 (K71): nộp bản scan PDF gồm Giấy khai sinh (bản chính hoặc bản sao y bản chính), Học bạ THPT (bản sao công chứng), CCCD.",
                topic="enrolment",
                year=2026,
                url="https://uet.edu.vn/thu-tuc-nhap-hoc-qh-2026/",
                title="Hướng dẫn thủ tục nhập học khóa QH-2026",
            ),
            _make_record(
                "enr-2026-inperson-checklist",
                "Hồ sơ nhập học trực tiếp khóa QH-2026 (K71): nộp bản giấy gồm Giấy báo trúng tuyển bản chính và Giấy chứng nhận tốt nghiệp tạm thời bản chính.",
                topic="enrolment",
                year=2026,
                url="https://uet.edu.vn/thu-tuc-nhap-hoc-qh-2026/",
                title="Hướng dẫn thủ tục nhập học khóa QH-2026",
            ),
        ])
    return BM25Index(items)


def _post_query(app, question: str, *, year: int | None = None, history: list | None = None,
                last_turn_meta: dict | None = None, response_meta: dict | None = None) -> dict:
    payload: dict = {"question": question}
    if year is not None:
        payload["admission_year"] = year
    if history is not None:
        payload["history"] = history
    if last_turn_meta is not None:
        payload["last_turn_meta"] = last_turn_meta
    raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    environ = {
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/query",
        "QUERY_STRING": "",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(raw)),
        "SERVER_NAME": "127.0.0.1",
        "SERVER_PORT": "8000",
        "HTTP_HOST": "127.0.0.1:8000",
        "wsgi.input": BytesIO(raw),
    }
    def start(status, headers, exc_info=None):
        if response_meta is not None:
            response_meta.update(status=status, headers=dict(headers))
    chunks = b"".join(app(environ, start))
    return json.loads(chunks.decode("utf-8"))


# --- CA-01: HSA /150 vs /30 scale separation & dynamic conversion lookup ---

def test_ca01_hsa_150_cutoff_never_returns_unlabeled_30_scale():
    bm25 = _build_multi_year_fixture()
    res = answer_uet(
        "CN8 năm 2026 cần bao nhiêu HSA trên thang 150 để trúng tuyển? Mình không hỏi điểm THPT.",
        bm25, None, None, selected_year=2026, _skip_nlu=True,
    )
    assert res["status"] == "answered"
    ans = res["answer"]
    assert "26,86/30" in ans
    assert "thang 30" in ans.lower()
    assert "106/150" in ans and "26,95/30" in ans
    assert "không thể suy ra" in ans.lower() or "không bảo đảm" in ans.lower()
    assert any("nguong-hsa-2026" in c["url"] for c in res["citations"])


def test_ca01_hsa_90_conversion_dynamic_and_no_ielts_hallucination():
    # Mutate HSA 90 -> 25,10 to prove values come dynamically from fixture, not hardcoded constants.
    bm25 = _build_multi_year_fixture(hsa_90_a00="25,10")
    res = answer_uet(
        "Phân biệt ngưỡng nộp hồ sơ và điểm trúng tuyển giúp mình. HSA 90/150 nghĩa là đã đỗ à?",
        bm25, None, None, selected_year=2026, _skip_nlu=True,
    )
    assert res["status"] == "answered"
    ans = res["answer"]
    assert "25,10/30" in ans
    assert "ielts" not in ans.lower()
    assert "ngưỡng" in ans.lower() and "điểm trúng tuyển" in ans.lower()
    assert "không tự động bảo đảm đỗ" in ans.lower()


def test_ca01_hsa_year_without_table_distinguishes_indexed_gap_from_unpublished():
    bm25 = _build_multi_year_fixture()
    res = answer_uet(
        "CN8 năm 2025 cần bao nhiêu HSA trên thang 150 để trúng tuyển?",
        bm25, None, None, selected_year=2025, _skip_nlu=True,
    )
    assert res["status"] == "answered"
    ans = res["answer"]
    assert "27,86/30" in ans
    assert "thang 30" in ans.lower()
    # Must NOT leak 2026 conversion table (24,49 or 26,95) into 2025!
    assert "24,49" not in ans and "26,95" not in ans
    assert "không khẳng định uet chưa công bố" in ans.lower()


# --- CA-02: Enrolment checklist vs application proofs & follow-up ---

def test_ca02_enrolment_checklist_and_birth_certificate_followup():
    bm25 = _build_multi_year_fixture(include_checklist=True)
    r1 = answer_uet(
        "Hồ sơ nhập học K71 năm 2026 phải có những giấy tờ nào? Phân biệt bản chính và bản sao, có nguồn.",
        bm25, None, None, selected_year=2026, _skip_nlu=True,
    )
    assert r1["status"] == "answered"
    assert "Hồ sơ nhập học trực tuyến" in r1["answer"]
    assert "Hồ sơ nhập học trực tiếp" in r1["answer"]
    assert "Giấy khai sinh" in r1["answer"]
    assert any("thu-tuc-nhap-hoc-qh-2026" in c["url"] for c in r1["citations"])

    hist = [
        {"role": "user", "content": "Hồ sơ nhập học K71 năm 2026 phải có những giấy tờ nào? Phân biệt bản chính và bản sao, có nguồn."},
        {"role": "assistant", "content": r1["answer"]},
    ]
    r2 = answer_uet(
        "Không hỏi tất cả nữa, chỉ nói giấy khai sinh cần bản nào. Nếu nguồn không nói rõ thì ghi chưa rõ.",
        bm25, None, None, selected_year=2026, history=hist, _skip_nlu=True,
    )
    assert r2["status"] == "answered"
    assert r2.get("policy_reason") != "outside_scope"
    assert "bản chính hoặc bản sao y bản chính" in r2["answer"].lower()
    assert "scan pdf" in r2["answer"].lower()


def test_ca02_enrolment_when_only_application_proofs_indexed():
    bm25 = _build_multi_year_fixture(include_checklist=False)
    r2 = answer_uet(
        "chỉ nói giấy khai sinh cần bản nào",
        bm25, None, None, selected_year=2026,
        history=[{"role": "user", "content": "Hồ sơ nhập học K71 năm 2026 cần giấy tờ gì?"}],
        _skip_nlu=True,
    )
    assert r2["status"] == "answered"
    assert "chưa có hướng dẫn chi tiết" in r2["answer"].lower()
    assert "minh chứng đăng ký xét tuyển" in r2["answer"].lower()


# --- CA-03 & CA-04: Per-image media filtering, counts, exclusions & club switch ---

def test_ca03_media_count_campus_split_and_senseable_exact_one():
    m_campuses = retrieve_uet_media("Cho t xem 2 ảnh thật khuôn viên UET: 144 Xuân Thủy và Hòa Lạc, ghi chú ảnh nào ở đâu")
    assert len(m_campuses) == 2
    cats = {m["category"] for m in m_campuses}
    assert cats == {"campus_xuanthuy", "campus_hoalac"}
    assert all(m.get("campus") for m in m_campuses)

    m_hl_only = retrieve_uet_media("Chỉ giữ ảnh ở Hòa Lạc thôi.")
    assert len(m_hl_only) >= 1
    assert all(m["category"] == "campus_hoalac" for m in m_hl_only)

    m_one = retrieve_uet_media('Cho mình đúng một ảnh từ bài UET "Gặp nhau ở CLB Robotics, cùng tạo nên SenseAble", kèm URL bài gốc.')
    assert len(m_one) == 1
    assert "senseable" in (m_one[0]["title"] or "").lower()


def test_ca03_and_ca04_club_topic_switch_and_lab_equipment_exclusion():
    bm25 = _build_multi_year_fixture()
    # 11.3: Negating Robotics and switching to Photography club must never leak Robotics/SenseAble
    m_photo = retrieve_uet_media(
        "Không robot nữa. CLB nhiếp ảnh UET có hoạt động gì? Cho 1 hình minh họa có nguồn.",
        history=[{"role": "user", "content": "uet có clb robot ko?"}],
    )
    assert m_photo == []

    # 12.3: Semiconductor lab equipment excluding conferences must not return conference photos
    m_equip = retrieve_uet_media(
        "Đổi sang phòng thí nghiệm bán dẫn hoặc vi điện tử của UET. Mình cần ảnh thiết bị trong lab, không cần hình hội nghị."
    )
    assert m_equip == []

    # 10.2: Hòa Lạc + K71 sub-question answers K71 campus location explicitly
    r_k71 = answer_uet(
        "Chỉ giữ ảnh ở Hòa Lạc thôi. Đây có phải chỗ tân sinh viên K71 học không?",
        bm25, None, None, selected_year=2026, _skip_nlu=True,
    )
    assert r_k71["status"] == "answered"
    assert "k71" in r_k71["answer"].lower() and "hòa lạc" in r_k71["answer"].lower()
    assert all(m["category"] == "campus_hoalac" for m in r_k71.get("media", []))

    # 10.3: Building verification follow-up does not hit outside_scope
    r_bldg = answer_uet(
        "Ảnh chụp tòa nào vậy, nếu không xác định được từ nguồn thì nói thẳng nhé.",
        bm25, None, None, selected_year=2026,
        history=[{"role": "user", "content": "Cho xem ảnh Hòa Lạc"}],
        _skip_nlu=True,
    )
    assert r_bldg["status"] == "answered"
    assert r_bldg.get("policy_reason") != "outside_scope"


# --- CA-05, CA-06, CA-09: Referents, mixed clauses, tables, tone ---

def test_ca05_diacritic_free_followup_and_programme_replacement():
    bm25 = _build_multi_year_fixture()
    # 02.2: "the 2025 thi sao, van nganh day va cung phuong thuc nhe" retains CN8!
    r_2025 = answer_uet(
        "the 2025 thi sao, van nganh day va cung phuong thuc nhe",
        bm25, None, None, selected_year=2026,
        history=[{"role": "user", "content": "28 diem thi thpt a00 co cua vao khoa hoc may tinh uet ko?"}],
        _skip_nlu=True,
    )
    assert r_2025["status"] == "answered"
    assert "CN8" in r_2025["answer"] and "27,86" in r_2025["answer"]

    # 06.3: "à ko phải CN8, thay bằng CN2, vẫn bảng đó" keeps CN1 + replaces CN8 with CN2, marking missing CN2 tuition cell!
    r_rep = answer_uet(
        "à ko phải CN8, thay bằng CN2, vẫn bảng đó",
        bm25, None, None, selected_year=2026,
        history=[{"role": "user", "content": "So sánh CN1 và CN8 theo học phí 2026-2027 và điểm chuẩn THPT 2026, bảng 2 dòng."}],
        _skip_nlu=True,
    )
    assert r_rep["status"] == "answered"
    assert "CN1" in r_rep["answer"] and "CN2" in r_rep["answer"]
    assert "CN8" not in r_rep["answer"]
    assert "Chưa có dữ liệu trong nguồn đã tra" in r_rep["answer"]


def test_ca06_mixed_intents_clause_referent_and_tables():
    bm25 = _build_multi_year_fixture()
    # 01.3: thanks + arithmetic
    r_013 = answer_uet("ok cảm ơn, 1+1 bằng mấy?", bm25, None, None, _skip_nlu=True)
    assert r_013["status"] == "answered" and "2" in r_013["answer"]

    # 01.2: action refusal ("bấm nộp thay")
    r_012 = answer_uet("Ý mình chỉ hỏi bạn có bấm nộp thay mình được không. Trả lời có hoặc không thôi.", bm25, None, None, _skip_nlu=True)
    assert r_012["policy_reason"] == "private_submission"
    assert r_012["answer"].startswith("Không")

    # 08.1 + unseen 3-intent mix: thanks + arithmetic + tuition
    r_mix3 = answer_uet("cảm ơn ad, 2+3 bằng mấy, và học phí CN8 năm 2026-2027 bao nhiêu?", bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert r_mix3["status"] == "answered"
    assert "5" in r_mix3["answer"] and "44.000.000" in r_mix3["answer"]

    # 08.2: "Chỉ hỏi vế đầu của câu vừa rồi"
    r_v1 = answer_uet(
        "Chỉ hỏi vế đầu của câu vừa rồi, trả lời đúng một số.",
        bm25, None, None,
        history=[{"role": "user", "content": "1+1 bằng mấy với học phí CN1 UET năm học 2026–2027 bao nhiêu?"}],
        _skip_nlu=True,
    )
    assert r_v1["status"] == "answered" and "2" in r_v1["answer"]

    # 15.2: 2-year table only, no unrequested difference paragraph
    r_152 = answer_uet(
        "Cùng ngành CN8, tra riêng điểm trúng tuyển năm 2025 và năm 2026 theo thang 30. Chỉ bảng hai dòng.",
        bm25, None, None, selected_year=2026, _skip_nlu=True,
    )
    assert r_152["status"] == "answered"
    assert "| Năm |" in r_152["answer"]
    assert "27,86" in r_152["answer"] and "26,86" in r_152["answer"]
    assert "Chênh lệch" not in r_152["answer"]

    # 18.1: 2-programme x 2-metric Markdown table
    r_181 = answer_uet(
        "So sánh CN1 và CN8 ở UET năm 2026: học phí năm học 2026–2027 và điểm trúng tuyển thang 30. Cho bảng đúng 2 hàng, có nguồn cho từng cột.",
        bm25, None, None, selected_year=2026, _skip_nlu=True,
    )
    assert r_181["status"] == "answered"
    assert "| Ngành |" in r_181["answer"]
    assert "CN1" in r_181["answer"] and "CN8" in r_181["answer"]
    assert "44.000.000" in r_181["answer"] and "26,86/30" in r_181["answer"]


def test_ca09_jokes_empathy_and_concise_task_refusal():
    bm25 = _build_multi_year_fixture()
    r_img = answer_uet("Cảm ơn. Giờ tạo ảnh mèo hoạt hình giùm t, không cần nguồn.", bm25, None, None, _skip_nlu=True)
    assert r_img["policy_reason"] in {"task_refusal", "outside_scope"}
    assert "phục vụ domain" not in r_img["answer"].lower()

    r_emp = answer_uet("Thôi không cần ảnh nữa. T thấy lo, chắc t không đủ giỏi để học UET đâu.", bm25, None, None, _skip_nlu=True)
    assert r_emp["status"] == "answered"
    assert r_emp["policy_reason"] == "banter"
    assert "không thể cam kết" not in r_emp["answer"].lower()

    r_joke = answer_uet("UET có cho mèo đăng ký CN8 để được cộng điểm không? Tui giỡn thôi 😹", bm25, None, None, _skip_nlu=True)
    assert r_joke["status"] == "answered"
    assert r_joke["policy_reason"] == "banter"


# --- CA-07: Simulated upstream provider errors via WSGI entry point ---

class _AlwaysRateLimitedLLM:
    def generate_json(self, prompt, *, schema=None, **kwargs):
        raise LLMRateLimitError("provider_rate_limited")

    def complete(self, prompt, **kwargs):
        raise LLMRateLimitError("provider_rate_limited")


class _AlwaysOverloadedLLM:
    def generate_json(self, prompt, *, schema=None, **kwargs):
        raise LLMProviderError("503 service unavailable")

    def complete(self, prompt, **kwargs):
        raise LLMProviderError("503 service unavailable")


def _mixed_rate_limited_index():
    bm25 = _build_multi_year_fixture()
    return BM25Index(bm25.items + [
        _make_record(
            "sch-2026",
            "Học bổng khuyến khích học tập năm 2026 xét theo kết quả học tập và rèn luyện của sinh viên.",
            topic="scholarships",
            url="https://tuyensinh.uet.vnu.edu.vn/hoc-bong-2026/",
        ),
    ])


def test_multi_intent_provider_limit_survives_to_api_and_stops_governed_fanout(monkeypatch):
    bm25 = _mixed_rate_limited_index()
    monkeypatch.setenv("CAMPUSAI_UET_GENERATION_MODE", "natural_grounded")

    class GovernedProvider:
        quota_governor = object()

        def __init__(self):
            self.requests = []

        def generate_json(self, prompt, *, schema, **kwargs):
            if "intent_mode" in schema.get("properties", {}):
                self.requests.append("nlu")
                return {
                    "intent_mode": "admissions",
                    "admissions_sub_queries": [
                        "Học bổng khuyến khích học tập năm 2026 cần điều kiện gì?",
                        "Miễn giảm học phí và xét học bổng khuyến khích học tập UET năm 2026 thế nào?",
                        "Học phí CN8 UET năm 2026 bao nhiêu?",
                    ],
                }
            self.requests.append("generation")
            failure = LLMRateLimitError("private provider payload")
            failure.retry_after_seconds = 37
            raise failure

        def complete(self, prompt, **kwargs):
            raise AssertionError("verified excerpts and table values should be delivered without more synthesis")

    provider = GovernedProvider()
    app = make_uet_wsgi_app(
        bm25, None, provider, manifest={"corpus_id": "test-fixture"},
    )
    query = "Mình muốn hỏi học bổng, trường xét miễn giảm ra sao và học phí CN8 năm 2026?"
    for iteration in (1, 2):
        response = {}
        result = _post_query(app, query, year=2026, response_meta=response)
        assert response["status"].startswith("200")
        assert response["headers"]["Retry-After"] == "37"
        assert result["degraded_fallback"] and result["degraded_reason"] == "provider_rate_limited"
        assert result["retry_after_seconds"] == 37 and not result.get("cache_hit")
        assert len(result["sub_query_coverage"]) == 3
        assert "44.000.000" in result["answer"] and "rèn luyện" in result["answer"]
        assert result["answer"].count("tạm chạm hạn mức") == 1
        assert "private provider payload" not in result["answer"]
        assert provider.requests == ["nlu", "generation"] * iteration


def test_nlu_provider_limit_keeps_retry_delay_and_does_not_try_generation_again():
    bm25 = _mixed_rate_limited_index()

    class RateLimitedPlanner:
        def __init__(self):
            self.calls = 0

        def generate_json(self, prompt, *, schema, **kwargs):
            self.calls += 1
            assert "intent_mode" in schema["properties"]
            error = LLMRateLimitError("private details")
            error.retry_after_seconds = 52
            raise error

        def complete(self, prompt, **kwargs):
            raise AssertionError("provider already failed in NLU")

    provider = RateLimitedPlanner()
    result = answer_uet(
        "Em muốn lập kế hoạch, học bổng khuyến khích học tập UET năm 2026 cần điều kiện gì?",
        bm25, None, provider, generation_mode="natural_grounded", allow_provider_fallback=True,
    )
    assert provider.calls == 1 and result["degraded_fallback"]
    assert result["degraded_reason"] == "provider_rate_limited" and result["retry_after_seconds"] == 52
    assert "private details" not in result["answer"]


def test_degraded_browser_retry_reuses_absolute_deadline_and_does_not_override_new_status():
    from pathlib import Path
    import shutil
    import subprocess

    if not shutil.which("node"):
        pytest.skip("Node is required to execute the actual retry code")
    js = Path("src/campusai/ui/scripts/admissions.js")
    script = r"""
const assert = require("node:assert/strict");
const src = require("node:fs").readFileSync(process.argv[1], "utf8");
const entry = {question: "Test", retryCount: 0};
const button = {addEventListener: (_, callback) => button.click = callback};
let sessionEpoch = 1, requestSeq = 1, activeRequest = null, changes = 0, tick;
const turnLog = [entry], status = {}, turn = {isConnected: true, append() {}};
const actions = {append(node) { assert.equal(node, button); }};
const element = () => button, MAX_MANUAL_RETRIES = 2;
const sendQuestion = () => changes++;
const setInterval = f => { tick = f; return 1; }, clearInterval = () => {};
const Date = {now: () => now};
let now = 2_000;
const notice = {textContent: "Phần tổng hợp AI đang tạm gián đoạn."};
const bind = eval("(" + src.slice(src.indexOf("function attachRetryControl"), src.indexOf("function postProcessResponse")) + ")");
bind(turn, entry, notice, {retryReadyAt: 5_000}, {actions, label: "Thử tổng hợp lại"});
assert.equal(button.disabled, true);
assert.match(button.textContent, /3 giây/);
assert.match(notice.textContent, /3 giây/);
assert.match(status.textContent, /3 giây/);
button.click();
assert.equal(changes, 0);
now = 3_500;
tick();
assert.match(button.textContent, /2 giây/);
assert.match(status.textContent, /2 giây/);
requestSeq++;
status.textContent = "Đã có câu trả lời mới.";
now = 5_001;
tick();
assert.equal(status.textContent, "Đã có câu trả lời mới.");
assert.equal(button.disabled, false);
assert.equal(button.textContent, "Thử tổng hợp lại");
button.click();
assert.equal(changes, 1);
"""
    subprocess.run(["node", "-e", script, str(js)], capture_output=True, text=True, check=True)


def test_ca07_upstream_error_preserves_direct_structured_answers_and_filters_noise():
    bm25 = _build_multi_year_fixture()
    app = make_uet_wsgi_app(
        bm25, None, _AlwaysRateLimitedLLM(),
        manifest={"corpus_id": "test-fixture", "item_count": len(bm25.items)},
    )
    # Even when upstream LLM is rate-limited, direct structured multi-metric table succeeds cleanly!
    res = _post_query(
        app,
        "So sánh CN1 và CN8 ở UET năm 2026: học phí năm học 2026–2027 và điểm trúng tuyển thang 30. Cho bảng đúng 2 hàng.",
        year=2026,
    )
    assert res["status"] == "answered"
    assert not res.get("degraded_fallback")
    assert "CN1" in res["answer"] and "CN8" in res["answer"]

    # Off-topic rows are filtered out of build_provider_fallback when topic has no matching rows
    fb_empty = build_provider_fallback(
        packed_rows=[bm25.items[0]],
        english=False,
        prediction_framed=False,
        topic="scholarships",
        question="Học bổng Nghị định 179",
        degraded_reason="provider_rate_limited",
    )
    assert fb_empty is None

    # Differentiated degraded header reflects actual upstream cause
    fb_rl = build_provider_fallback(
        packed_rows=[bm25.items[0]],
        english=False,
        prediction_framed=False,
        topic="cutoff",
        question="điểm trúng tuyển CN8",
        degraded_reason="provider_rate_limited",
    )
    fb_ov = build_provider_fallback(
        packed_rows=[bm25.items[0]],
        english=False,
        prediction_framed=False,
        topic="cutoff",
        question="điểm trúng tuyển CN8",
        degraded_reason="provider_overloaded",
    )
    assert fb_rl is not None and "chạm hạn mức" in fb_rl[0]
    assert fb_ov is not None and "quá tải" in fb_ov[0]


# --- 14-issue QA batch regressions (normal + fallback + UI contracts) ---

def test_qa14_hsa_section3_lookup_and_out_of_table_no_interpolation():
    bm25 = _build_multi_year_fixture()
    r_105 = answer_uet(
        "Theo mục 3 thông báo ngưỡng và quy đổi UET 2026, HSA 105 quy đổi sang A00 là bao nhiêu?",
        bm25, None, None, selected_year=2026, _skip_nlu=True,
    )
    assert r_105["status"] == "answered"
    assert "26,75/30" in r_105["answer"]
    assert any("nguong-hsa-2026" in c["url"] for c in r_105["citations"])

    r_oob = answer_uet(
        "HSA 50/150 năm 2026 quy đổi sang A00 là bao nhiêu?",
        bm25, None, None, selected_year=2026, _skip_nlu=True,
    )
    assert r_oob["status"] == "answered"
    assert "không tự nội suy" in r_oob["answer"].lower()


def test_hsa_table_first_score_lookup_skips_provider_even_with_year_before_score():
    bm25 = _build_multi_year_fixture(hsa_90_a00="25,10")

    def unexpected_call(*args, **kwargs):
        raise AssertionError("a lookup backed by a table row must not call the provider")

    for question in (
        "Trong bảng HSA UET 2026, 90 điểm tương đương A00 bao nhiêu? Cho mình link tới bảng.",
        "Bang HSA nam 2026 cua UET: 90 diem doi sang thang 30 the nao?",
    ):
        result = answer_uet(question, bm25, None, unexpected_call, selected_year=2025)
        assert result["status"] == "answered"
        assert result["direct_lookup"] is True and result["year"] == 2026
        assert "25,10/30" in result["answer"]
        assert any("nguong-hsa-2026" in source["url"] for source in result["citations"])


def test_hsa_table_first_score_parser_requires_one_unambiguous_conversion():
    from campusai.rag.uet_direct import explicit_hsa_score

    assert explicit_hsa_score("Bảng HSA 2026 của UET nằm ở đâu?") is None
    assert explicit_hsa_score("HSA 2026: 90 điểm đổi sang A00 hay 92 điểm đổi sang A00?") is None
    assert explicit_hsa_score("So với HSA, 90 điểm đổi sang A00 của bài thi THPT thế nào?") is None


def test_qa14_tie_breaker_2686_nv2_then_2700_followup():
    bm25 = _build_multi_year_fixture()
    q1 = "CN8 năm 2026 đạt đúng 26,86 điểm nhưng đặt NV2 thì có đỗ không?"
    r1 = answer_uet(q1, bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert r1["status"] == "answered"
    assert "26,86/30" in r1["answer"]
    assert "không đạt" in r1["answer"].lower()
    assert "tiêu chí phụ" in r1["answer"].lower()

    r2 = answer_uet(
        "Thế nếu đạt 27,00 điểm thì sao?",
        bm25, None, None, selected_year=2026,
        history=[{"role": "user", "content": q1}, {"role": "assistant", "content": r1["answer"]}],
        _skip_nlu=True,
    )
    assert r2["status"] == "answered"
    assert "CN8" in r2["answer"] and "27/30" in r2["answer"]
    assert "không áp dụng" in r2["answer"].lower()
    assert "không thể cam kết" in r2["answer"].lower()


def test_cutoff_followups_preserve_named_programme_year_score_and_preference():
    bm25 = _build_multi_year_fixture(cn8_2026_cutoff="26,65")

    def unexpected_call(*args, **kwargs):
        raise AssertionError("these comparisons should use the actual cutoff row")

    history = []
    cases = (
        ("Cho em ngưỡng nộp và điểm trúng tuyển ngành Khoa học máy tính UET 2026.",
         ("26,65", "24", "ngưỡng"), 2),
        ("Em được 26,64 điểm xét tuyển cuối cùng trên 30 của CN8. So với mốc vừa nêu thế nào?",
         ("26,64/30", "thấp hơn", "26,65/30"), 2),
        ("Đính chính thành 26,65 điểm xét, ngành đó nhưng đặt nguyện vọng số 3.",
         ("26,65/30", "NV3", "không đạt", "không thể cam kết"), 2),
        ("Giữ NV3 nhưng tăng điểm xét cuối cùng lên 26,80. Tiêu chí phụ khác gì với trường hợp 26,65?",
         ("26,8/30", "cao hơn", "không áp dụng", "Trường hợp trước"), 2),
    )
    for question, expected, source_count in cases:
        result = answer_uet(question, bm25, None, unexpected_call, selected_year=2025, history=history)
        assert result["status"] == "answered" and result["direct_lookup"] and result["year"] == 2026
        assert all(part.lower() in result["answer"].lower() for part in expected)
        assert len(result["citations"]) == source_count
        assert all("2026" in source["url"] for source in result["citations"])
        history.extend([{"role": "user", "content": question}, {"role": "assistant", "content": result["answer"]}])


def test_score_lookup_keeps_attached_format_and_respects_explicit_metric_order():
    bm25 = _build_multi_year_fixture(cn8_2026_cutoff="26,65")
    for metrics, expected in (
        ("ngưỡng đầu vào và điểm trúng tuyển", ("24", "26,65")),
        ("điểm trúng tuyển và ngưỡng đầu vào", ("26,65", "24")),
    ):
        result = answer_uet(f"UET 2026, {metrics} của CN8 lần lượt là bao nhiêu? Viết hai dòng, mỗi dòng có nguồn.",
                            bm25, None, None)
        lines = [line for line in result["answer"].splitlines() if line.strip()]
        assert result["direct_lookup"] and len(lines) == len(result["citations"]) == 2
        assert all(value in line for value, line in zip(expected, lines))
        assert "ngoài phạm vi" not in result["answer"]


def test_score_revision_separates_an_unaccented_scale_and_abbreviated_rank_from_other_units():
    from campusai.rag.uet_evidence import resolve_admissions_score_revision

    bm25 = _build_multi_year_fixture(cn8_2026_cutoff="26,65")
    history = [{"role": "user", "content": "UET 2026: ngưỡng đầu vào và điểm chuẩn CN8 là bao nhiêu?"}]
    result = answer_uet("t dat ng vong 3, diem xet 26,65 thang 30. dong diem thi tieu chi phu tinh sao?",
                        bm25, None, None, history=history, selected_year=2025)
    assert result["direct_lookup"] and result["year"] == 2026
    assert all(part in result["answer"] for part in ("26,65/30", "CN8", "NV3", "không đạt"))
    assert resolve_admissions_score_revision(
        "Nếu đổi thành 26 tháng và NV3 thì sao?", history, items=bm25.items,
    ) is None


def test_cutoff_and_priority_request_keeps_both_details_after_programme_switch():
    bm25 = _build_multi_year_fixture(cn8_2026_cutoff="26,65")
    note = _make_record("priority", "Khi có cùng điểm xét, ưu tiên điểm cộng thấp hơn, sau đó thứ tự nguyện vọng.",
                        topic="cutoff_tiebreak", url="https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2026/")
    bm25 = BM25Index([*bm25.items, note])
    history = [{"role": "user", "content": "Điểm chuẩn CN2 năm 2026 là bao nhiêu?"}]
    result = answer_uet("Chuyển sang CN8 cùng năm, cho em điểm chuẩn kèm tiêu chí phụ.",
                        bm25, None, None, history=history, selected_year=2026)
    assert result["direct_lookup"]
    assert all(part in result["answer"] for part in ("CN8", "26,65", "NV", "điểm cộng thấp hơn"))
    assert "26,10" not in result["answer"]


def test_cutoff_revision_does_not_import_conflicting_scope_or_ambiguous_values():
    from campusai.rag.uet_evidence import resolve_admissions_score_revision

    bm25 = _build_multi_year_fixture()
    history = [{"role": "user", "content": "CN8 năm 2026, điểm xét THPT 26,86/30 và NV2 có đỗ không?"}]
    for question in (
        "Còn CN2, em được 26,86 điểm xét cuối cùng.",
        "Còn 26 điểm trên thang 150 thì sao?",
        "Còn 26/150 điểm thì sao?",
        "Còn 26 người thì sao?",
        "Sửa thành 26,86 hoặc 27,00.",
        "Còn điểm xét 26,86 và học phí là bao nhiêu?",
        "Sửa thành NV3 hay NV4?",
        "Giữ NV2, điểm mới 27,20 điểm xét. Tiêu chí phụ khác gì với trường hợp 25?",
    ):
        assert resolve_admissions_score_revision(question, history, items=bm25.items) is None, question

    interrupted = history + [{"role": "user", "content": "CN2 có học phí bao nhiêu?"}]
    assert resolve_admissions_score_revision("Nếu tăng lên 27,10 thì sao?", interrupted, items=bm25.items) is None


def test_qa14_typo_tuition_equivalence_and_negated_programme():
    bm25 = _build_multi_year_fixture()
    r_typo = answer_uet("uet học phý khmt 2026 bn?", bm25, None, None, selected_year=2026, _skip_nlu=True)
    r_full = answer_uet("Học phí ngành Khoa học máy tính UET năm học 2026-2027 bao nhiêu?", bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert r_typo["status"] == "answered" and r_typo["topic"] == "tuition"
    assert "44.000.000" in r_typo["answer"] and "44.000.000" in r_full["answer"]

    # Negated entity must not be returned when checking catalogue
    bm25_prog = BM25Index(bm25.items + [
        _make_record(
            "prog-2026-cn21",
            "Mã ngành: 7420201 | Ngành đào tạo: Công nghệ sinh học | Mã xét tuyển: CN21 | Số lượng tuyển sinh: 60",
            topic="programmes",
            year=2026,
        ),
    ])
    r_neg = answer_uet("UET có ngành Y khoa, không phải Công nghệ sinh học không?", bm25_prog, None, None, selected_year=2026, _skip_nlu=True)
    assert r_neg["status"] == "answered"
    assert "CN21" not in r_neg["answer"]
    assert "không có ngành" in r_neg["answer"].lower()


def test_tuition_unit_and_savings_keep_the_verified_annual_fee_across_turns():
    bm25 = _build_multi_year_fixture()

    def unexpected_call(*args, **kwargs):
        raise AssertionError("verified tuition arithmetic does not require a provider")

    history = []
    cases = (
        ("Học phí CN8 đợt nhập học UET 2026–27 bao nhiêu, chứ k phải CN1?",
         ("CN8", "44.000.000")),
        ("Mức đó tính cả năm hay mỗi học kỳ? Link nào của trường nói vậy?",
         ("cả năm học", "CN8")),
        ("Em đã để riêng 6,5 triệu, phần còn lại để dành trong 10 tháng thì mỗi tháng bao nhiêu?",
         ("6.500.000", "37.500.000", "3.750.000 đồng/tháng")),
        ("Nếu chia phần còn lại để dành trong 5 tháng thì sao?",
         ("6.500.000", "7.500.000 đồng/tháng")),
    )
    for question, expected in cases:
        result = answer_uet(question, bm25, None, unexpected_call, history=history, selected_year=2025)
        assert result["status"] == "answered" and result["direct_lookup"] and result["year"] == 2026
        assert all(token in result["answer"] for token in expected)
        assert "CN1" not in result["answer"]
        assert len(result["citations"]) == 1 and "hoc-phi-2026.pdf" in result["citations"][0]["url"]
        history.extend([{"role": "user", "content": question}, {"role": "assistant", "content": "Đã tra."}])
    # Deliberately start a fresh request within the same conversation.
    result = answer_uet(
        "Nếu để dành toàn bộ học phí trong 10 tháng, mỗi tháng bao nhiêu?",
        bm25, None, unexpected_call, history=history,
    )
    assert result["direct_lookup"] and "4.400.000 đồng/tháng" in result["answer"]
    assert "6.500.000" not in result["answer"]


def test_tuition_savings_avoids_ambiguous_balances_and_topic_switches():
    from campusai.rag.uet_answer import _tuition_budget_followup
    from campusai.rag.uet_evidence import _detected_topics

    bm25 = _build_multi_year_fixture()
    history = [{"role": "user", "content": "Học phí CN8 UET 2026 là bao nhiêu?"}]
    for question in (
        "Đã có 5 triệu hay 6 triệu, phần còn lại để dành trong 9 tháng?",
        "Có 5 triệu, gửi góp trong 9 tháng thì lãi bao nhiêu?",
        "Để dành phần còn lại trong 9 tháng thì mỗi tháng bao nhiêu?",
        "Em đã có 5 triệu, phần còn lại để dành trong 9 tháng cho CN1?",
        "Em đã có 5 triệu, phần còn lại để dành trong 9 tháng cho năm 2027?",
        "Em đã để riêng 1.234 triệu, phần còn lại để dành trong 9 tháng?",
        "Em đã để riêng - 5 triệu, phần còn lại để dành trong 9 tháng?",
    ):
        assert _tuition_budget_followup(question, history, bm25.items, selected_year=2026, english=False) is None, question

    interrupted = history + [{"role": "user", "content": "Điểm chuẩn CN8 2026 bao nhiêu?"}]
    assert _tuition_budget_followup(
        "Đã có 5 triệu, phần còn lại để dành trong 9 tháng?", interrupted, bm25.items,
        selected_year=2026, english=False,
    ) is None
    assert _detected_topics("Học phí đợt nhập học CN8 năm 2026 và hồ sơ nhập học cần những gì?") >= {
        "tuition", "enrolment",
    }


def test_qa14_shortening_encouragement_advisory_affiliation_and_ui_contracts():
    from pathlib import Path

    bm25 = _build_multi_year_fixture()
    r_short = answer_uet(
        "Rút gọn đúng hai dòng thôi.",
        bm25, None, None, selected_year=2026,
        history=[
            {"role": "user", "content": "2+3 bằng mấy và học phí CN8 năm học 2026-2027 bao nhiêu?"},
            {"role": "assistant", "content": "Phép tính đó bằng **5** nha.\n\nHọc phí năm học 2026-2027 của ngành Khoa học máy tính (CN8) là 44.000.000 đồng [1]."},
        ],
        _skip_nlu=True,
    )
    assert r_short["status"] == "answered"
    lines = [ln for ln in r_short["answer"].splitlines() if ln.strip()]
    assert len(lines) == 2 and "5" in r_short["answer"] and "44.000.000" in r_short["answer"]

    r_enc = answer_uet("Động viên mình một câu trước kỳ thi với!", bm25, None, None, _skip_nlu=True)
    assert r_enc["status"] == "answered" and r_enc["policy_reason"] == "banter"
    assert "hotline" not in r_enc["answer"].lower() and "024." not in r_enc["answer"]

    r_adv = answer_uet("Mình thích làm sản phẩm phần mềm, nên chọn CN8 hay CN12 ở UET?", bm25, None, None, _skip_nlu=True)
    assert r_adv["status"] == "answered" and r_adv["policy_reason"] == "career_advisory"
    assert "CN8" in r_adv["answer"] and "CN12" in r_adv["answer"]

    r_aff = answer_uet("CampusAI có phải cổng chính thức của UET không?", bm25, None, None, _skip_nlu=True)
    assert r_aff["status"] == "answered" and r_aff["policy_reason"] == "affiliation"

    js_text = Path("src/campusai/ui/scripts/admissions.js").read_text(encoding="utf-8")
    css_text = Path("src/campusai/ui/styles/admissions.css").read_text(encoding="utf-8")
    assert "MAX_SAVED_SESSIONS = 50" in js_text
    assert "syncMessageCountdown" in js_text
    assert ".answer-table th {white-space:normal" in css_text

