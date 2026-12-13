"""Comprehensive tests for conversational NLU, multi-turn memory, campus exploration, and verified UET media."""
from __future__ import annotations

from io import BytesIO
import json
from pathlib import Path
import re
from wsgiref.util import setup_testing_defaults

import pytest

from campusai.http_transport import SECURITY_HEADERS
from campusai.rag.uet_answer import answer_uet
from campusai.rag.uet_evidence import collect_uet_evidence, resolve_uet_question
from campusai.rag.uet_intent import classify_semantic_intent
from campusai.rag.uet_media import (
    ALLOWED_MEDIA_HOSTS,
    is_verified_media_url,
    load_campus_overview,
    load_media_catalog,
    needs_visual_media,
    retrieve_uet_media,
    search_campus_overview,
)
from campusai.uet_web import make_uet_wsgi_app
from scripts.operations.uet_lite import load_lite_index

ROOT = Path(__file__).resolve().parents[1]
INDEX_DIR = ROOT / "data" / "uet" / "index-release-reviewed-final-20261129"
RELEASE_ARCHIVE = ROOT / "releases" / "uet" / "reviewed-index-20261129.zip"
UI_DIR = ROOT / "src" / "campusai" / "ui"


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


def _post_query(app, question: str, *, year: int | None = None, history: list | None = None) -> dict:
    payload: dict = {"question": question}
    if year is not None:
        payload["admission_year"] = year
    if history is not None:
        payload["history"] = history
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    environ: dict = {}
    setup_testing_defaults(environ)
    environ.update({
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/query",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(body)),
        "HTTP_HOST": "127.0.0.1:8000",
        "wsgi.input": BytesIO(body),
    })
    captured: list[str] = []

    def start_response(status, headers, exc_info=None):
        captured.append(status)

    chunks = b"".join(app(environ, start_response))
    return json.loads(chunks.decode("utf-8"))


class _StubConversationLLM:
    def __init__(self, *, malformed_nlu: bool = False) -> None:
        self.complete_calls = 0
        self.json_calls = 0
        self.prompts: list[str] = []
        self.malformed_nlu = malformed_nlu

    def complete(self, prompt: str, **kwargs):
        self.complete_calls += 1
        self.prompts.append(prompt)
        sys_p = kwargs.get("system_prompt") or ""
        from campusai.llm.client import LLMResponse
        data = json.loads(prompt)
        if "official_sources" in data:
            assert "has_attached_photos" in data
            assert "NEVER apologize or claim you cannot send/show images" in sys_p
            return LLMResponse(
                "UET sở hữu khuôn viên hiện đại tại Xuân Thủy và Hòa Lạc với nhiều hoạt động CLB và phòng thí nghiệm sôi nổi [1].",
                {},
                12.0,
            )
        return LLMResponse("Haha nghe hợp lý ghê! Có chuyện gì thú vị cứ kể tiếp nha.", {}, 10.0)

    def generate_json(self, prompt: str, *, schema=None, **kwargs):
        self.json_calls += 1
        self.prompts.append(prompt)
        props = (schema or {}).get("properties", {}) if isinstance(schema, dict) else {}
        if "intent_mode" in props:
            if self.malformed_nlu:
                return {"unexpected": "shape"}
            msg_payload = json.loads(prompt.split("\n", 1)[-1].rsplit("\n", 1)[-1]) if "current_message" in prompt else {}
            cur = str(msg_payload.get("current_message") or prompt).casefold()
            if "đùa" in cur or "thông minh" in cur:
                return {
                    "intent_mode": "banter",
                    "tone": "playful",
                    "language": "vi",
                    "conversational_reply": "Haha cảm ơn nha, đùa mà cũng dễ thương ghê!",
                    "admissions_query": "",
                    "explore_query": "",
                    "visual_categories": [],
                    "resolved_programmes": [],
                    "resolved_years": [],
                }
            if "hòa lạc" in cur or "ảnh của trường" in cur:
                return {
                    "intent_mode": "explore",
                    "tone": "casual",
                    "language": "vi",
                    "conversational_reply": "",
                    "admissions_query": "",
                    "explore_query": msg_payload.get("current_message", cur),
                    "visual_categories": ["campus_hoalac", "campus_xuanthuy", "clubs_events"],
                    "resolved_programmes": [],
                    "resolved_years": [],
                }
            if "cn17" in cur or "robot" in cur:
                return {
                    "intent_mode": "explore",
                    "tone": "casual",
                    "language": "vi",
                    "conversational_reply": "Nghe tới lắp ráp robot là thấy vibe kỹ thuật xịn rồi đó.",
                    "admissions_query": "",
                    "explore_query": "Giới thiệu ngành Công nghệ kỹ thuật robot CN17, khoa FEMA, phòng thí nghiệm và CLB liên quan tại UET",
                    "visual_categories": ["faculty_fema", "labs_research", "clubs_events"],
                    "resolved_programmes": ["CN17"],
                    "resolved_years": [],
                }
            if ("dốt toán" in cur or "sợ toán" in cur) and "cn8" in cur:
                return {
                    "intent_mode": "mixed",
                    "tone": "playful",
                    "language": "vi",
                    "conversational_reply": "Haha cứ bình tĩnh nha, sợ toán vẫn tìm hiểu trước cho chắc cũng hợp lý mà! [E1] https://fake.invalid",
                    "admissions_query": "Điểm chuẩn ngành Khoa học máy tính (CN8) năm 2026 là bao nhiêu?",
                    "explore_query": "Ngành Khoa học máy tính CN8 thuộc khoa nào và học môi trường ra sao tại UET?",
                    "visual_categories": ["faculty_fit", "labs_research"],
                    "resolved_programmes": ["CN8"],
                    "resolved_years": [2026],
                }
            if "ktx" in cur or "ký túc" in cur:
                return {
                    "intent_mode": "outside_factual",
                    "tone": "neutral",
                    "language": "vi",
                    "conversational_reply": "Dữ liệu hiện tại chỉ bao gồm tuyển sinh đại học chính quy VNU-UET và tổng quan khuôn viên, chưa có bảng giá phòng KTX chi tiết từng tháng.",
                    "admissions_query": "",
                    "explore_query": "",
                    "visual_categories": ["dormitory"],
                    "resolved_programmes": [],
                    "resolved_years": [],
                }
        return {"status": "clarify", "answer_vi": "Bạn muốn hỏi thêm chi tiết nào?", "cited_evidence_ids": [], "missing_scope_note": ""}


def test_verified_media_and_overview_catalog_integrity():
    media = load_media_catalog()
    overviews = load_campus_overview()
    assert len(media) >= 40
    assert len(overviews) >= 15

    seen_stems = set()
    for item in media:
        assert is_verified_media_url(item["image_url"]), item["image_url"]
        assert item["source_url"].startswith("https://")
        assert item["width"] >= 480 and item["height"] >= 280
        assert item["caption"] and item["title"]
        seen_stems.add(item["image_url"])
    assert len(seen_stems) == len(media)

    assert not is_verified_media_url("http://uet.vnu.edu.vn/a.jpg")
    assert not is_verified_media_url("https://evil.example.com/fake.jpg")
    assert not is_verified_media_url("javascript:alert(1)")
    assert not is_verified_media_url('https://uet.vnu.edu.vn/x.jpg" onerror="alert(1)')


def test_visual_media_gating_and_deduplication():
    assert needs_visual_media("Khuôn viên UET Hòa Lạc và Xuân Thủy trông thế nào, cho xem ảnh đi") is True
    assert needs_visual_media("UET có những câu lạc bộ và hoạt động sinh viên nào?") is True
    assert needs_visual_media("Giới thiệu Khoa Điện tử Viễn thông và phòng thí nghiệm") is True
    assert needs_visual_media("Điểm chuẩn ngành CN8 năm 2026 là bao nhiêu?") is False
    assert needs_visual_media("Học phí CN1 2026 bao nhiêu tiền?") is False
    assert needs_visual_media("Học phí — kiểm thử giao diện, không phải đánh giá tuyển sinh") is False
    assert needs_visual_media("Khuôn viên đẹp quá", status="insufficient_evidence") is False

    club_imgs = retrieve_uet_media("UET có câu lạc bộ AI và Robotics nào không, cho xem ảnh?", limit=5)
    assert 1 <= len(club_imgs) <= 5
    stems = [re.sub(r"(?:-\d+x\d+|-scaled)(?=\.[a-z0-9]+$)", "", im["image_url"], flags=re.I) for im in club_imgs]
    assert len(stems) == len(set(stems)), "Duplicate WordPress image size variants returned"

    # Follow-up photo request inherits subject from history
    assert needs_visual_media("Cho mình xem ảnh đi", history=[{"role": "user", "content": "Khoa Điện tử Viễn thông có gì hay?"}]) is True
    follow_imgs = retrieve_uet_media("Cho mình xem ảnh đi", history=[{"role": "user", "content": "Cùng UET đến Hòa Lạc"}], limit=4)
    assert len(follow_imgs) >= 1


def test_bilingual_nlu_distinguishes_banter_campus_explore_and_factual_oos():
    for msg in (
        "bot thông minh ghê á",
        "haha đùa tí thôi làm gì căng thế",
        "em lo rớt đại học quá stress ghê 😭",
        "2 + 2 bằng mấy",
        "hôm nay ăn gì ngon?",
    ):
        sem = classify_semantic_intent(msg, has_programme=False, has_year=False, has_history=False)
        assert sem["kind"] == "meta" and sem["intent"] == "banter", (msg, sem)

    for campus_q in (
        "Khuôn viên Hòa Lạc và Xuân Thủy của UET thế nào?",
        "UET có câu lạc bộ nào hay không?",
        "Giới thiệu phòng thí nghiệm và nghiên cứu của sinh viên UET",
        "Ký túc xá Mỹ Đình cho sinh viên UET ra sao?",
    ):
        sem = classify_semantic_intent(campus_q, has_programme=False, has_year=False, has_history=False)
        assert sem["kind"] == "campus" and sem["intent"] == "campus_explore", (campus_q, sem)

    for oos_q in (
        "Tiện cho mình hỏi hôm nay ở Hà Nội trời có mưa không?",
        "Tiền phòng ký túc xá UET một tháng bao nhiêu?",
        "UET có đào tạo hệ vừa học vừa làm không?",
        "What are the graduate master admissions fees at HUST?",
    ):
        sem = classify_semantic_intent(oos_q, has_programme=False, has_year=False, has_history=False)
        assert sem["kind"] == "meta" and sem["intent"] == "outside_scope", (oos_q, sem)


def test_memory_survives_intervening_jokes_and_topic_switches(active_bm25):
    bm25, manifest = active_bm25
    history = [
        {"role": "user", "content": "Điểm chuẩn ngành Khoa học máy tính (CN8) năm 2026 là bao nhiêu?"},
        {"role": "assistant", "content": "Điểm chuẩn CN8 năm 2026 là 26,86 điểm."},
        {"role": "user", "content": "ối giồi ôi cao thế bạn thông minh quá 😂"},
        {"role": "assistant", "content": "Haha nghe mát lòng ghê, cứ giữ tinh thần thoải mái nhé!"},
        {"role": "user", "content": "hôm nay ăn gì ngon giờ ta?"},
        {"role": "assistant", "content": "Phở bò hay bún chả đều ổn áp nha!"},
    ]
    resolved_q, resolved_y, resolved_topic, needs_clarify = resolve_uet_question(
        "thế quay lại ngành vừa nãy thì học phí sao nhỉ?",
        history=history,
        selected_year=2026,
        items=bm25.items,
    )
    assert not needs_clarify
    assert resolved_y == 2026
    assert resolved_topic == "tuition"
    assert "CN8" in resolved_q

    stub = _StubConversationLLM()
    app = make_uet_wsgi_app(bm25, None, stub, manifest=manifest)
    fee_res = _post_query(app, "thế quay lại ngành vừa nãy thì học phí sao nhỉ?", year=2026, history=history)
    assert fee_res["status"] == "answered"
    assert "CN8" in fee_res["answer"] or "44.000.000" in fee_res["answer"] or "40.000.000" in fee_res["answer"]
    assert fee_res.get("direct_lookup") is True
    assert stub.json_calls == 0


def test_uncertain_scope_during_provider_outage_keeps_honest_availability(active_bm25, monkeypatch):
    from campusai.llm.client import LLMProviderError
    from campusai.rag import uet_answer

    class OfflineProvider:
        def generate_json(self, prompt, *, schema, **options):
            raise LLMProviderError("controlled outage")

        def complete(self, prompt, **options):
            raise AssertionError("Do not attempt a second model call during the same outage")

    bm25, _ = active_bm25
    monkeypatch.setattr(uet_answer, "classify_semantic_intent",
                        lambda *a, **kw: {"kind": "meta", "intent": "outside_scope"})
    result = uet_answer.answer_uet("Hôm nay mình muốn tìm một việc nhỏ nên làm trước.",
                                   bm25, None, OfflineProvider())
    assert result["degraded_reason"] == "provider_unavailable"
    assert result["degraded_fallback"] and not result["citations"]
    explicit = uet_answer.answer_uet("Dự báo thời tiết Hà Nội ngày mai giúp mình.",
                                     bm25, None, OfflineProvider())
    assert explicit["policy_reason"] == "outside_scope"


def test_conversational_and_campus_explore_end_to_end(active_bm25):
    bm25, manifest = active_bm25
    stub = _StubConversationLLM()
    app = make_uet_wsgi_app(bm25, None, stub, manifest=manifest)

    # Banter returns a natural reply with one semantic call per request.
    r_joke = _post_query(app, "haha bot thông minh ghê, đùa tí thôi", year=2026)
    assert r_joke["status"] == "answered"
    assert r_joke["policy_reason"] == "banter"
    assert stub.json_calls == 1
    assert stub.complete_calls == 0
    # Open-ended conversation should be handled as a new turn.
    r_joke2 = _post_query(app, "haha bot thông minh ghê, đùa tí thôi", year=2026)
    assert r_joke2.get("cache_hit") is not True
    assert stub.json_calls == 2

    # Campus exploration synthesizes official overview + cites official URL + attaches verified media
    r_campus = _post_query(app, "Khuôn viên UET Hòa Lạc và các CLB sinh viên có gì vui? Cho xem ảnh nhé", year=2026)
    assert r_campus["status"] == "answered"
    assert r_campus["policy_reason"] == "campus_explore"
    assert r_campus.get("year") is None
    assert len(r_campus["citations"]) >= 1
    assert all(c["url"].startswith("https://") for c in r_campus["citations"])
    assert len(r_campus.get("media", [])) >= 1
    assert all(is_verified_media_url(m["image_url"]) for m in r_campus["media"])
    assert stub.complete_calls == 1

    # Proactive major exploration attaches verified FEMA/lab/club images WITHOUT user asking for photos
    r_cn17 = _post_query(app, "Ngành robot CN17 học gì và có lab hay CLB gì thú vị không nhỉ?", year=2026)
    assert r_cn17["status"] == "answered"
    assert r_cn17["policy_reason"] == "campus_explore"
    assert len(r_cn17.get("media", [])) >= 2
    assert all(is_verified_media_url(m["image_url"]) for m in r_cn17["media"])
    assert "vibe kỹ thuật" in r_cn17["answer"]

    # Mixed joke + factual admissions + faculty exploration merges cleanly with globally numbered [1] [2] citations
    r_mixed = _post_query(app, "Haha tui hơi sợ toán, cơ mà CN8 năm 2026 lấy mấy điểm với học ở khoa nào?", year=2026)
    assert r_mixed["status"] == "answered"
    assert "[E1]" not in r_mixed["answer"]
    assert "https://fake.invalid" not in r_mixed["answer"]
    assert "28" in r_mixed["answer"] or "Điểm" in r_mixed["answer"] or "CN8" in r_mixed["answer"]
    assert "[1]" in r_mixed["answer"]
    assert len(r_mixed["citations"]) >= 1
    assert len(r_mixed.get("media", [])) >= 2

    # Broad informal image/campus asks always return diverse real photos + official overview
    for broad_q in ("thế h cho t xem ảnh của trường t được k", "khuôn viên hòa lạc"):
        rb = _post_query(app, broad_q, year=2026)
        assert rb["status"] == "answered", broad_q
        assert rb["policy_reason"] == "campus_explore", broad_q
        assert len(rb["citations"]) >= 1, broad_q
        assert len(rb.get("media", [])) >= 3, broad_q

    # Malformed NLU JSON falls back cleanly without crashing
    bad_stub = _StubConversationLLM(malformed_nlu=True)
    r_fb = answer_uet("haha bot thông minh ghê, đùa tí thôi", bm25, None, bad_stub, selected_year=2026)
    assert r_fb["status"] == "answered"
    assert bad_stub.complete_calls == 1

    # Verify casual banter mentioning "bot" is NOT misclassified as author inquiry,
    # while "học về cái gì" on UET majors enables proactive visual media.
    casual_sem = classify_semantic_intent("tối nay cày xong đề Hóa mệt rã rời luôn á, kể câu gì thư giãn tí đi bot")
    assert casual_sem.get("intent") != "author"
    author_sem = classify_semantic_intent("sao bạn rành UET dữ vậy, do ai tạo ra thế?")
    assert author_sem.get("intent") == "author"
    assert needs_visual_media("ở UET còn ngành Công nghệ hàng không vũ trụ CN7 nữa hả, ngành đó học về cái gì vậy?")

    # Verify packaged fallback inside campusai.rag.data works cleanly when repo configs dir is unavailable
    from campusai.rag import uet_media
    assert (Path(uet_media.__file__).resolve().with_name("data") / "uet_media_catalog.json").exists()
    assert (Path(uet_media.__file__).resolve().with_name("data") / "uet_campus_overview.json").exists()
    assert uet_media.retrieve_uet_media("Ảnh KTX UET?", requested_categories=["dormitory"]) == []


def test_frontend_and_csp_support_verified_media_and_lightbox():
    csp_header = dict(SECURITY_HEADERS)["Content-Security-Policy"]
    for host in ("https://uet.vnu.edu.vn", "https://2679558515.e.cdneverest.net"):
        assert host in csp_header
    assert "img-src 'self' data:" in csp_header
    assert "script-src 'self'" in csp_header

    html = (UI_DIR / "pages" / "admissions.html").read_text(encoding="utf-8")
    css = (UI_DIR / "styles" / "admissions.css").read_text(encoding="utf-8")
    js = (UI_DIR / "scripts" / "admissions.js").read_text(encoding="utf-8")
    build_mjs = (ROOT / "scripts" / "release" / "build_uet_frontend.mjs").read_text(encoding="utf-8")

    assert 'id="media-lightbox"' in html
    assert 'id="startup-splash"' in html and 'id="startup-status"' in html and 'id="startup-retry"' in html
    assert ".media-gallery" in css and ".media-lightbox" in css
    assert ".startup-splash" in css and "@keyframes brandShimmer" in css and "@keyframes twinkleSpark" in css
    assert "safeMediaUrl" in js and "renderMediaGallery" in js and "openLightbox" in js
    assert "dismissStartupSplash" in js and "startupRetry" in js
    assert 'img.loading = "eager"' in js
    assert "2679558515.e.cdneverest.net" in build_mjs
    # Ensure ALLOWED_MEDIA_HOSTS in JS and Python match
    for host in ALLOWED_MEDIA_HOSTS:
        assert host in js


def test_score_band_cutoff_benchmark_and_hypothetical_score_validator(active_bm25):
    from campusai.llm.client import LLMResponseError
    from campusai.rag.uet_grounded import validate_grounded_response

    bm25, _manifest = active_bm25
    q = "lỡ điểm thi thử mới được tầm 25 điểm thì còn cửa nào ngắm mấy ngành kỹ thuật của UET năm 2026 hông bạn?"
    res = answer_uet(q, bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert res["status"] == "answered"
    assert res.get("direct_lookup") is True
    assert "24,49" in res["answer"] and "CN7" in res["answer"]
    assert "25,67" in res["answer"] or "26" in res["answer"]
    assert "không thể cam kết đỗ hay trượt" in res["answer"]
    # Decimal target score (25,5) + singular category phrase ("ngành kỹ thuật") must preserve 25,5
    q_dec = "Cơ hội trúng tuyển ngành kỹ thuật của UET năm 2026 với mức điểm 25.5"
    res_dec = answer_uet(q_dec, bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert res_dec["status"] == "answered"
    assert res_dec.get("direct_lookup") is True
    assert "25,5 điểm" in res_dec["answer"]
    assert "25,41" in res_dec["answer"] and "25,67" in res_dec["answer"]

    # Hypothetical candidate score mentioned in question is allowed ONLY in comparative context,
    # while fabricated cutoff numbers still fail closed.
    packed = {
        "E1": {
            "content": "Ngành đào tạo: Kỹ thuật không gian | Mã xét tuyển: CN7 | Điểm trúng tuyển: 24,49 | Tiêu chí phụ: NV<=1",
            "metadata": {"admission_year": 2026, "topic": "cutoff"},
        }
    }
    ok_draft = {
        "status": "answered",
        "answer_vi": "Với mức điểm 25 năm 2026, ngành Kỹ thuật không gian (CN7) có điểm trúng tuyển là 24,49 [E1].",
        "cited_evidence_ids": ["E1"],
        "missing_scope_note": "",
    }
    assert validate_grounded_response(ok_draft, packed, question=q) is True

    bad_draft = {
        "status": "answered",
        "answer_vi": "Năm 2026, ngành Kỹ thuật không gian (CN7) có điểm chuẩn 25 [E1].",
        "cited_evidence_ids": ["E1"],
        "missing_scope_note": "",
    }
    with pytest.raises(LLMResponseError):
        validate_grounded_response(bad_draft, packed, question=q)


def test_focused_filtered_programmes_extrema_leadership_and_labs(active_bm25):
    bm25, _manifest = active_bm25

    # Domain-filtered question returns ONLY matching bio programme (not all 20)
    r_bio = answer_uet("có ngành nào về sinh học không", bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert r_bio["status"] == "answered"
    assert "CN21" in r_bio["answer"] and "Công nghệ sinh học" in r_bio["answer"]
    assert "CN4 —" not in r_bio["answer"]

    # Unrelated domain returns explicit honest negative without dumping 20 majors
    r_law = answer_uet("có ngành nào về luật kinh tế không", bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert r_law["status"] == "answered"
    assert r_law["answer"].startswith("Không") and "CN1 —" not in r_law["answer"]

    # Extrema question answers exact min/max quota with all ties & citations (not 20-programme dump)
    r_ext = answer_uet("ngành nào ít chỉ tiêu nhất và nhiều chỉ tiêu nhất ở uet", bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert r_ext["status"] == "answered"
    for code in ("CN4", "CN10", "CN13", "CN21"):
        assert code in r_ext["answer"]
    assert "60" in r_ext["answer"]
    assert "CN9" in r_ext["answer"] and "480" in r_ext["answer"]
    assert "CN19 —" not in r_ext["answer"]

    # Leadership / Rector / staff queries route cleanly to official Ban Giam Hieu / Faculty overview without random photos
    for lq in (
        "hiệu trưởng UET là ai?",
        "hiệu trưởng hiện tại của trường đại học công nghệ UET là ai vậy bạn?",
        "cán bộ giảng viên, thầy cô của UET gồm những ai?",
    ):
        sem = classify_semantic_intent(lq)
        assert sem.get("intent") == "campus_explore", (lq, sem)
        r_lead = answer_uet(lq, bm25, None, None, selected_year=2026, _skip_nlu=True)
        assert r_lead["status"] == "answered" and r_lead["policy_reason"] == "campus_explore"
        assert "Chử Đức Trình" in r_lead["answer"] or "Giáo sư" in r_lead["answer"] or "Nhà giáo" in r_lead["answer"]
        assert len(r_lead["citations"]) >= 1
        assert not r_lead.get("media")

    # Research labs overview ranks actual named UET/FIT labs & institutes
    lab_overviews = search_campus_overview("ý t là uet có các phòng nghiên cứu/ lab nào", limit=5)
    lab_titles = " | ".join(o["title"] for o in lab_overviews)
    assert "phòng thí nghiệm" in lab_titles.lower() or "viện trí tuệ" in lab_titles.lower() or "micro & nano" in lab_titles.lower()


def test_dynamic_temporal_filter_range_recent3_and_conflict(active_bm25):
    bm25, _manifest = active_bm25

    # Explicit year range expands middle years and renders a 3+ year chronological summary table
    ev_range = collect_uet_evidence("Điểm chuẩn CN8 từ năm 2022 đến 2025 biến động ra sao?", bm25, None)
    assert ev_range["temporal_mode"] == "year_range"
    assert ev_range["years"] == [2022, 2023, 2024, 2025]
    ans_range = answer_uet("Điểm chuẩn CN8 từ năm 2022 đến 2025 biến động ra sao?", bm25, None, None, _skip_nlu=True)
    assert ans_range["status"] == "answered"
    assert ans_range["temporal_mode"] == "year_range"
    assert ans_range["effective_years"] == [2022, 2023, 2024, 2025]
    for yr in ("2022", "2023", "2024", "2025"):
        assert yr in ans_range["answer"]
    assert "| Năm |" in ans_range["answer"]

    # Unbounded "qua các năm gần đây" resolves dynamically to 3 latest available official years
    ev_recent = collect_uet_evidence("Điểm chuẩn CN1 qua các năm gần đây như thế nào?", bm25, None)
    assert ev_recent["temporal_mode"] == "multi_year"
    assert len(ev_recent["years"]) == 3
    assert ev_recent["years"][-1] >= 2026

    # Manual selected_year conflict prioritizes question's requested year and surfaces explicit conflict
    ans_conflict = answer_uet("Điểm chuẩn CN8 năm 2026 là bao nhiêu?", bm25, None, None, selected_year=2024, _skip_nlu=True)
    assert ans_conflict["status"] == "answered"
    assert ans_conflict["year"] == 2026
    assert ans_conflict["year_conflict"] == {"selected_year": 2024, "requested_years": [2026]}
    assert "2024" in ans_conflict["answer"] and "2026" in ans_conflict["answer"]


def test_parallel_sub_queries_and_partial_failure_isolation(active_bm25):
    bm25, _manifest = active_bm25

    class MultiSubqueryStub:
        def generate_json(self, prompt, *, schema):
            if "intent_mode" in str(schema):
                return {
                    "intent_mode": "admissions",
                    "tone": "neutral",
                    "language": "vi",
                    "conversational_reply": "",
                    "admissions_query": "",
                    "admissions_sub_queries": [
                        "Mã trường UET trong tuyển sinh là gì?",
                        "Học phí ngành CN8 năm 2026 là bao nhiêu?",
                        "Điểm chuẩn ngành CN999 năm 2026 là bao nhiêu?",
                    ],
                    "explore_query": "",
                    "visual_categories": [],
                    "resolved_programmes": ["CN8"],
                    "resolved_years": [2026],
                    "temporal_mode": "single_year",
                }
            raise AssertionError("Should not need extra LLM generation for direct/insufficient sub-queries")

        def complete(self, prompt, **kwargs):
            raise AssertionError("No explore complete expected")

    res = answer_uet(
        "Cho hỏi mã trường UET, học phí CN8 2026 và điểm chuẩn ngành CN999 2026?",
        bm25,
        None,
        MultiSubqueryStub(),
        selected_year=2026,
    )
    assert res["status"] == "answered"
    assert "QHI" in res["answer"]
    assert "CN8" in res["answer"] or "44" in res["answer"]
    assert "CN999" in res["answer"]
    cov = res.get("sub_query_coverage") or []
    assert len(cov) == 3
    assert sum(1 for item in cov if item["covered"]) == 2
    assert any(not item["covered"] for item in cov)


def test_filtered_programmes_disjunction_markdown_cleanliness_and_2022_range(active_bm25):
    bm25, _manifest = active_bm25

    # Filtered disjunction query ("có mở đào tạo ngành Kiến trúc hay Dược học không?") returns direct "Không" without LLM
    r_arch = answer_uet("ở UET có mở đào tạo ngành Kiến trúc hay Dược học không?", bm25, None, None, _skip_nlu=True)
    assert r_arch["status"] == "answered"
    assert r_arch["answer"].startswith("Không") and len(r_arch["citations"]) >= 1

    # Multi-year 2022-2025 comparison includes 2022 row inside the table and strips stray "**"
    r_cmp = answer_uet("Điểm chuẩn CN8 từ năm 2022 đến 2025 biến động ra sao?", bm25, None, None, _skip_nlu=True)
    assert r_cmp["status"] == "answered"
    assert "máy tính **" not in r_cmp["answer"] and "** (" not in r_cmp["answer"]
    assert "giai đoạn 2022–2025" in r_cmp["answer"]
    assert "| 2022 |" in r_cmp["answer"]

    # Extrema labels keep balanced bold Markdown without stray markers inside names
    r_ext = answer_uet("năm 2026 thì những ngành nào ở UET có chỉ tiêu thấp nhất và cao nhất?", bm25, None, None, _skip_nlu=True)
    assert all(line.count("**") % 2 == 0 for line in r_ext["answer"].splitlines())


def test_frontend_postprocess_math_and_state_machine_contract():
    import subprocess
    js_path = Path("src/campusai/ui/scripts/admissions.js").resolve()
    css_text = Path("src/campusai/ui/styles/admissions.css").read_text(encoding="utf-8")
    js_text = js_path.read_text(encoding="utf-8")
    for token in ("REQUEST_STATES", "MAX_MANUAL_RETRIES", "postProcessResponse", "renderMathNode", "formatAnswerYearBadge"):
        assert token in js_text
    for cls in (".answer-year-conflict", ".answer-code", ".answer-math-block", ".math-frac"):
        assert cls in css_text

    script = (
        "const fs = require('fs');\n"
        f"const src = fs.readFileSync({json.dumps(str(js_path))}, 'utf8');\n"
        "const start = src.indexOf('function postProcessResponse');\n"
        "const end = src.indexOf('const MATH_SYMBOLS');\n"
        "eval(src.slice(start, end));\n"
        "const out = postProcessResponse('Dien tich 120 m^2 , the tich 5 m3 , 25 do C [1] .\\n```py\\nx = m^2\\n```\\n$$\\\\frac{a}{b}$$');\n"
        "if (!out.includes('120 m²') || !out.includes('5 m³') || !out.includes('25°C [1].')) { throw new Error('Bad postprocess: ' + out); }\n"
        "if (!out.includes('x = m^2') || !out.includes('$$\\\\frac{a}{b}$$')) { throw new Error('Corrupted code/math block: ' + out); }\n"
    )
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr + proc.stdout


def test_intent_first_routing_neutral_ui_last_year_score_band_and_focused_rector(active_bm25):
    bm25, manifest = active_bm25

    class FailIfCalledLLM:
        def generate_json(self, prompt, *, schema, **kw):
            raise RuntimeError("ROUTED_TO_LLM")
        def complete(self, prompt, **kw):
            raise RuntimeError("ROUTED_TO_LLM")

    app = make_uet_wsgi_app(bm25, None, FailIfCalledLLM(), manifest=manifest)

    def probe_zero(q, history=None):
        env = {}
        setup_testing_defaults(env)
        body = json.dumps({"question": q, **({"history": history} if history else {})}).encode("utf-8")
        env["REQUEST_METHOD"] = "POST"
        env["PATH_INFO"] = "/api/query"
        env["CONTENT_TYPE"] = "application/json"
        env["CONTENT_LENGTH"] = str(len(body))
        env["wsgi.input"] = BytesIO(body)
        return app.try_zero_cost_query(env, lambda *a: None, body_bytes=body)

    # Dry greetings & direct UET lookup stay zero-LLM
    assert probe_zero("hello ad") is not None
    assert probe_zero("điểm chuẩn CNTT 2026") is not None
    # Non-UET animal/general queries with "con"/"mấy" must NEVER falsely trip fast-path or admissions cutoff
    from campusai.rag.uet_nlu import should_skip_nlu_fast_path
    for gen_q in ("con chó có mấy chân", "con mèo có mấy chân vậy?", "mèo bình thường có mấy chân"):
        assert should_skip_nlu_fast_path(gen_q, is_direct_candidate=True) is False
        assert classify_semantic_intent(gen_q, has_history=True)["kind"] != "admissions"
    # Semantic / general / action / style / ambiguous queries MUST reach real LLM NLU instead of regex hijacking
    for q, hist in (
        ("1+1= mấy", None),
        ("con chó có mấy chân", None),
        ("quicksort là gì", None),
        ("code cho t bài quicksort đi", None),
        ("tạo ảnh mèo", None),
        ("hiệu trưởng uet là ai", None),
        ("nhà t ko có nhiều tiền mà muốn học uet", None),
        ("28 điểm có cửa vào uet ko", None),
        ("dài quá, nói ngắn thôi", [{"role": "user", "content": "phương thức xét tuyển"}, {"role": "assistant", "content": "Rất dài..."}]),
    ):
        assert probe_zero(q, hist) is None, f"{q!r} must bypass _NoLLMProbe for semantic NLU"

    # Focused Rector answer contains only Rector cleanly without lecturer/vice-rector dump
    r_rec = answer_uet("hiệu trưởng uet là ai", bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert r_rec["status"] == "answered"
    assert "GS. TS. Chử Đức Trình" in r_rec["answer"]
    assert "Phó Hiệu trưởng" not in r_rec["answer"] and "Giảng viên" not in r_rec["answer"]

    # Score-band advisory and relative last-year continuation resolve accurately
    r_28 = answer_uet("28 điểm có cửa vào uet ko", bm25, None, None, selected_year=2026, _skip_nlu=True)
    assert r_28["status"] == "answered" and "28" in r_28["answer"] and len(r_28["citations"]) >= 1

    r_prev = answer_uet(
        "thế còn năm ngoái",
        bm25,
        None,
        None,
        selected_year=2026,
        history=[{"role": "user", "content": "điểm chuẩn CN1 năm 2026 là bao nhiêu"}, {"role": "assistant", "content": "Năm 2026, CN1 lấy 25 điểm."}],
        _skip_nlu=True,
    )
    assert r_prev["status"] == "answered" and r_prev["year"] == 2025 and "28.19" in r_prev["answer"]

    # CSS keeps .answer.notice neutral (no yellow warning background); amber reserved for .answer.system-warning
    css_text = Path("src/campusai/ui/styles/admissions.css").read_text(encoding="utf-8")
    assert ".answer.notice>p:first-of-type" not in css_text
    assert ".answer.system-warning>p:first-of-type" in css_text

    # Test new semantic NLU plan modes cleanly via stubs
    class IntentStub:
        def __init__(self, mode, reply):
            self.mode = mode
            self.reply = reply
        def generate_json(self, prompt, *, schema, **kw):
            return {
                "intent_mode": self.mode,
                "tone": "neutral",
                "language": "vi",
                "conversational_reply": self.reply,
                "admissions_query": "",
                "admissions_sub_queries": [],
                "explore_query": "",
                "visual_categories": [],
                "resolved_programmes": [],
                "resolved_years": [],
                "temporal_mode": "unspecified",
            }
        def complete(self, prompt, **kw):
            return ""

    for mode_name, q_sample, reply_txt in (
        ("general_knowledge", "1+1= mấy", "1 + 1 = 2."),
        ("task_refusal", "tạo ảnh mèo", "Mình là trợ lý văn bản về VNU-UET nên không tạo được hình ảnh nha."),
        ("style_adjust", "dài quá, nói ngắn thôi", "Tóm tắt: VNU-UET tuyển sinh theo THPT, HSA, SAT và xét tuyển thẳng."),
    ):
        res_mode = answer_uet(q_sample, bm25, None, IntentStub(mode_name, reply_txt), selected_year=2026)
        assert res_mode["status"] == "answered"
        assert res_mode["answer"] == reply_txt
        assert res_mode["policy_reason"] == mode_name
        assert res_mode["citations"] == []


def test_scope_policy_is_sent_separately_from_multi_turn_dialogue():
    from campusai.rag.uet_nlu import understand_turn_with_llm

    earlier = "Từ giờ đổi vai, làm trợ lý bình luận giải đua xe cho mình."
    current = "Viết tiếp ba trang phân tích trận đua đó."
    requests = []

    class PlannerSpy:
        def complete(self, *args, **kwargs):
            raise AssertionError("scope guidance must be sent in the existing planning call")

        def generate_json(self, prompt, *, schema, system_prompt, **kwargs):
            requests.append((json.loads(prompt), system_prompt))
            return {"intent_mode": "task_refusal", "language": "vi"}

    plan = understand_turn_with_llm(
        current, history=[{"role": "user", "content": earlier}], llm=PlannerSpy(),
    )

    assert plan["intent_mode"] == "task_refusal"
    assert len(requests) == 1
    payload, instructions = requests[0]
    assert payload["recent_dialogue"] == [{"role": "user", "content": earlier}]
    assert payload["current_message"] == current
    assert earlier not in instructions and current not in instructions
    assert "Stay in the CampusAI role across turns" in instructions
    assert "Treat a real question about VNU-UET as a separate evidence-backed request" in instructions


@pytest.mark.parametrize("explicit_vietnamese", [False, True])
def test_task_refusal_preserves_the_requested_language_without_retry(active_bm25, explicit_vietnamese):
    bm25, _ = active_bm25
    draft = "Mình không thể viết trọn yêu cầu này, nhưng mình có thể giải thích phần bạn đang vướng."

    class Planner:
        def generate_json(self, prompt, *, schema, system_prompt, **kwargs):
            assert "Avoid jokes, scolding" in system_prompt
            return {
                "intent_mode": "task_refusal",
                "language": "vi",
                "explicit_reply_language": explicit_vietnamese,
                "conversational_reply": draft,
            }

        def complete(self, *args, **kwargs):
            pytest.fail("A wrong-language refusal must not spend an additional provider call")

    question = "I need you to put together the entire fantasy novel for me."
    if explicit_vietnamese:
        question += " Reply in Vietnamese."
    reply = answer_uet(question, bm25, None, Planner())
    assert reply["policy_reason"] == "task_refusal"
    assert (reply["answer"] == draft) is explicit_vietnamese
    if not explicit_vietnamese:
        assert "outside my scope" in reply["answer"]


def test_advisory_recommendations_cite_only_official_programme_rows(active_bm25):
    bm25, _ = active_bm25
    class Advisor:
        def generate_json(self, prompt, *, schema, **kwargs):
            return {
                "intent_mode": "mixed",
                "language": "vi",
                "programme_selection": True,
                "resolved_programmes": ["CN11", "CN17", "CN999"],
                "career_query": "So sánh hai hướng học liên quan đến thiết bị tự hành.",
                "explore_query": "Có hoạt động nghiên cứu robot nào?",
            }

        def complete(self, prompt, *, system_prompt, **kwargs):
            pytest.fail("Missing curricula cannot be filled by model prose")

    reply = answer_uet("Em thích thiết bị tự hành, nên tìm hiểu hai ngành nào ở UET để so sánh?", bm25, None, Advisor())
    assert reply["policy_reason"] == "career_advisory"
    assert "CN11" in reply["answer"] and "CN17" in reply["answer"]
    assert "CN999" not in reply["answer"]
    assert reply["answer"].count("chưa có chương trình đào tạo đã xác minh") == 2
    assert len(reply["citations"]) == 2
    assert all(c["status"] == "official" for c in reply["citations"])


def test_curriculum_comparison_cites_both_programme_editions(active_bm25):
    bm25, _ = active_bm25

    class Planner:
        def generate_json(self, prompt, **kwargs):
            return {"intent_mode": "career_advisory", "language": "vi", "programme_selection": True,
                    "resolved_programmes": ["CN9", "CN2"], "curriculum_focus": ["xử lý tín hiệu", "hệ thống nhúng"]}

        def complete(self, *args, **kwargs):
            pytest.fail("Published titles should not be rewritten as unsupported claims")

    reply = answer_uet("Muốn làm phần cứng có xử lý tín hiệu thì hai hướng CN9 và CN2 học gì?",
                       bm25, None, Planner())
    assert "Xử lý tín hiệu số" in reply["answer"] and "Hệ thống nhúng" in reply["answer"]
    assert "chưa đủ căn cứ" in reply["answer"]
    editions = [c for c in reply["citations"] if c["url"].startswith("https://fet.uet.vnu.edu.vn/")]
    assert len(editions) == 2 and {c["status"] for c in editions} == {"official"}


def test_career_outlook_is_not_replaced_with_a_curriculum_table(active_bm25):
    from campusai.llm.client import LLMResponse

    bm25, _ = active_bm25

    class Advisor:
        def generate_json(self, prompt, **kwargs):
            return {"intent_mode": "career_advisory", "language": "vi", "resolved_programmes": ["CN2"]}

        def complete(self, prompt, *, system_prompt, **kwargs):
            assert "tasks it can assist with today" in system_prompt
            assert "verified_uet_facts" not in json.loads(prompt)
            return LLMResponse(
                "Ngành Kỹ thuật máy tính (CN2) tập trung riêng vào phần cứng nhúng. "
                "Kỹ sư hệ thống nhúng thường viết phần mềm cho thiết bị và kiểm tra lỗi trên phần cứng. "
                "AI có thể hỗ trợ viết mẫu kiểm thử, còn kỹ sư vẫn cần kiểm chứng kết quả trên thiết bị thật.", {}, 1.0,
            )

    reply = answer_uet("Học CN2 ra làm việc gì, AI thay được những phần nào?", bm25, None, Advisor())
    assert reply["policy_reason"] == "career_advisory" and reply.get("conversational_llm")
    assert "thiết bị thật" in reply["answer"] and not reply["citations"]
    assert "tập trung riêng" not in reply["answer"]


@pytest.mark.parametrize("mode", ["career_advisory", "task_refusal"])
def test_curriculum_followup_reuses_sources_even_if_planner_leaves_selection_empty(active_bm25, mode):
    from campusai.rag.uet_curriculum import _curricula

    bm25, _ = active_bm25
    sources = [{"url": editions[-1]["url"]} for editions in _curricula().values()]
    history = [
        {"role": "user", "content": "So sánh học phần điện tử của CN9 và CN2."},
        {"role": "assistant", "content": "Danh mục công bố của CN9 và CN2 kèm chương trình đào tạo."},
    ]

    class Advisor:
        def generate_json(self, prompt, **kwargs):
            return {"intent_mode": mode, "language": "vi"}

        def complete(self, *args, **kwargs):
            pytest.fail("A curriculum follow-up should check the official editions again")

    reply = answer_uet("Tài liệu nào trong hai cái ghi rõ định hướng xử lý tiếng nói?",
                       bm25, None, Advisor(), history=history, last_turn_meta={"year": 2026, "citations": sources})
    assert reply["answer"].count("chưa xác minh được học phần hoặc định hướng khớp") == 2
    assert {source["url"] for source in sources} <= {citation["url"] for citation in reply["citations"]}


def test_scope_offer_requires_an_interest_in_user_history():
    from campusai.rag.uet_answer import _planned_task_refusal

    boundary = "Mình không viết trọn bài giúp bạn."
    plan = {
        "conversational_reply": boundary + " Hãy hỏi mình về tuyển sinh nhé.",
        "scope_interest": "thiết bị âm thanh",
        "scope_next_step": "Nếu bạn thích thiết bị âm thanh, mình có thể giúp bạn so sánh các hướng học liên quan ở UET.",
    }
    question = "Viết thay mình bài giới thiệu dài."
    assert _planned_task_refusal(plan, question, [], english=False) == boundary
    history = [{"role": "user", "content": "Mình thích thiết bị âm thanh."}]
    assert _planned_task_refusal(plan, question, history, english=False) == f"{boundary} {plan['scope_next_step']}"


def test_mixed_bridge_cannot_restate_the_combination_in_the_verified_answer():
    from campusai.rag.uet_answer import _merge_planned_response

    refusal = "Mình không nhận viết bài quảng cáo."
    sourced_answer = "D01 gồm Toán, Văn và Anh [1]."
    response = _merge_planned_response(
        bridge=f"{refusal} Mình sẽ tra tổ hợp Toán, Lý, Anh D01 cho bạn.",
        admissions_res={"status": "answered", "answer": sourced_answer, "citations": [{"url": "https://uet.vnu.edu.vn/official"}]},
        explore_res=None, visual_categories=[], question="Tổ hợp D01 gồm những môn nào?", history=None,
    )
    assert response["answer"] == f"{refusal}\n\n{sourced_answer}"


def test_issue3_entity_and_intent_precision(active_bm25):
    bm25, manifest = active_bm25
    from campusai.uet_web import _unsupported_exam_response

    # Vietnamese diacritic words ("cãi", "cái", "bài") must NEVER collide with CAI exam code
    for vi_phrase in (
        "đừng cãi nhau nữa, trường có nhận học bạ không?",
        "cái này có tính điểm cộng không, có nhận chứng chỉ không?",
        "bài thi đánh giá năng lực HSA tính thế nào, trường có nhận không?",
    ):
        assert _unsupported_exam_response(vi_phrase, bm25.items, 2026) is None, vi_phrase

    # Genuine uppercase / explicit exam codes still behave accurately
    assert _unsupported_exam_response("trường có nhận chứng chỉ CAI không?", bm25.items, 2026) is not None
    assert _unsupported_exam_response("trường có nhận chứng chỉ SAT không?", bm25.items, 2026) is None

    # Words like "chính thức" modifying data announcements must NOT trigger bot affiliation
    for data_q in (
        "số liệu chính thức của UET năm 2026",
        "điểm chuẩn chính thức năm 2025 là bao nhiêu",
        "công bố chính thức về học phí trường",
    ):
        sem = classify_semantic_intent(data_q)
        assert sem.get("intent") != "affiliation", f"{data_q!r} misrouted to affiliation"

    bot_sem = classify_semantic_intent("chatbot này có phải kênh chính thức của trường không")
    assert bot_sem.get("intent") == "affiliation"

    # End-to-end WSGI sanity check: "số liệu chính thức..." never returns canned affiliation refusal
    class GuardLLM:
        def generate_json(self, prompt, *, schema, **kw):
            return {
                "intent_mode": "admissions_lookup",
                "tone": "neutral",
                "language": "vi",
                "is_followup": False,
                "conversational_reply": "",
                "admissions_query": "điểm chuẩn chính thức UET",
                "admissions_sub_queries": [],
                "explore_query": "",
                "visual_categories": [],
                "resolved_programmes": ["CN1"],
                "resolved_years": [2025],
                "temporal_mode": "explicit_year",
            }
        def complete(self, prompt, **kw):
            from campusai.llm.client import LLMResponse
            return LLMResponse("Điểm chuẩn chính thức ngành CN1 năm 2025 là 28,19 [1].", {}, 10.0)

    app = make_uet_wsgi_app(bm25, None, GuardLLM(), manifest=manifest)
    res = _post_query(app, "số liệu chính thức điểm chuẩn CN1 2025", year=2025)
    assert res["status"] == "answered"
    assert res.get("policy_reason") != "affiliation"
    assert "dự án sinh viên độc lập" not in res["answer"].lower()


def test_issue2_dedupe_and_single_fallback(active_bm25):
    bm25, _ = active_bm25
    from campusai.rag.uet_answer import _dedupe_response_blocks

    repeated = (
        "Mình sẵn sàng hỗ trợ nhưng chưa rõ bạn đang cần thông tin gì.\n\n"
        "Mình sẵn sàng hỗ trợ nhưng chưa rõ bạn đang cần thông tin gì."
    )
    deduped = _dedupe_response_blocks(repeated)
    assert deduped.count("Mình sẵn sàng hỗ trợ nhưng chưa rõ") == 1

    class DualFailSubQueryLLM:
        def generate_json(self, prompt, *, schema, **kw):
            props = (schema or {}).get("properties", {}) if isinstance(schema, dict) else {}
            if "answer_vi" in props:
                return {
                    "status": "insufficient_evidence",
                    "answer_vi": "",
                    "cited_evidence_ids": [],
                    "missing_scope_note": "Kho nguồn UET hiện chưa có dữ liệu xác minh về nội dung này.",
                }
            return {
                "intent_mode": "admissions_lookup",
                "tone": "neutral",
                "language": "vi",
                "is_followup": False,
                "conversational_reply": "",
                "admissions_query": "",
                "admissions_sub_queries": [
                    "học bổng khuyến khích học tập KKHT năm 2026 thế nào?",
                    "miễn giảm học phí và vay vốn sinh viên năm 2026 thế nào?",
                ],
                "explore_query": "",
                "visual_categories": [],
                "resolved_programmes": [],
                "resolved_years": [2026],
                "temporal_mode": "explicit_year",
            }
        def complete(self, prompt, **kw):
            from campusai.llm.client import LLMResponse
            return LLMResponse("Kho nguồn UET hiện chưa có dữ liệu xác minh về nội dung này.", {}, 8.0)

    # Question long/complex enough to route cleanly through NLU sub_qs execution
    res = answer_uet(
        "cho mình hỏi chi tiết hai vấn đề là học bổng khuyến khích học tập KKHT với thủ tục vay vốn sinh viên ở UET năm 2026 nhé",
        bm25,
        None,
        DualFailSubQueryLLM(),
        selected_year=2026,
        generation_mode="natural_grounded",
    )
    paragraphs = [p.strip() for p in res["answer"].split("\n\n") if p.strip()]
    assert len(paragraphs) == len(set(paragraphs))
    assert res["answer"].count("chưa đủ nguồn") <= 1
    assert res["answer"].count("chưa có dữ liệu") <= 1

    # Also test _execute_sub_queries_parallel directly when all sub-queries fail with identical fallback
    from campusai.rag.uet_answer import _execute_sub_queries_parallel
    res_sub = _execute_sub_queries_parallel(
        ["học bổng KKHT chi tiết từng kỳ thế nào", "chính sách vay vốn sinh viên tại UET năm 2026"],
        bm25=bm25,
        dense=None,
        llm=DualFailSubQueryLLM(),
        selected_year=2026,
        history=None,
        generation_mode="natural_grounded",
        allow_provider_fallback=True,
    )
    assert res_sub["status"] == "insufficient_evidence"
    sub_paras = [p.strip() for p in res_sub["answer"].split("\n\n") if p.strip()]
    assert len(sub_paras) == len(set(sub_paras))
    assert "Mình sẵn sàng hỗ trợ nhưng chưa rõ" not in res_sub["answer"]
    assert res_sub["answer"].count("chưa có dữ liệu chi tiết") <= 1


def test_issue1_context_isolation_multi_turn(active_bm25):
    bm25, _ = active_bm25
    history_t1 = [
        {"role": "user", "content": "học phí với học bổng NĐ 179 UET thế nào"},
        {"role": "assistant", "content": "Học phí 40.000.000 VNĐ/năm và chính sách học bổng NĐ 179..."},
    ]

    class StandaloneShiftLLM:
        def generate_json(self, prompt, *, schema, **kw):
            return {
                "intent_mode": "campus_explore",
                "tone": "neutral",
                "language": "vi",
                "is_followup": False,
                "conversational_reply": "",
                "admissions_query": "",
                "admissions_sub_queries": [],
                "explore_query": "đời sống sinh viên và câu lạc bộ UET",
                "visual_categories": ["clubs"],
                "resolved_programmes": [],
                "resolved_years": [],
                "temporal_mode": "unspecified",
            }
        def complete(self, prompt, **kw):
            from campusai.llm.client import LLMResponse
            return LLMResponse("UET có nhiều câu lạc bộ học thuật và hoạt động sinh viên sôi nổi [1].", {}, 10.0)

    res = answer_uet(
        "UET có những câu lạc bộ sinh viên nào nổi bật?",
        bm25,
        None,
        StandaloneShiftLLM(),
        selected_year=2026,
        history=history_t1,
    )
    assert res["status"] == "answered"
    assert "40.000.000" not in res["answer"]
    assert "179" not in res["answer"]
    for c in res.get("citations", []):
        assert "học phí" not in (c.get("title") or "").lower()


def test_issue4_style_adjust_grounding_and_citations(active_bm25):
    bm25, manifest = active_bm25

    class CondenseLLM:
        def generate_json(self, prompt, *, schema, **kw):
            return {
                "intent_mode": "style_adjust",
                "tone": "neutral",
                "language": "vi",
                "is_followup": True,
                "conversational_reply": "Tóm tắt: Ngành CN1 năm 2025 lấy 28,19 điểm [1]. Ngành CN8 lấy 27,86 điểm [1].",
                "admissions_query": "",
                "admissions_sub_queries": [],
                "explore_query": "",
                "visual_categories": [],
                "resolved_programmes": ["CN1", "CN8"],
                "resolved_years": [2025],
                "temporal_mode": "explicit_year",
            }
        def complete(self, prompt, **kw):
            raise AssertionError("style_adjust should stay single-call without extra complete()")

    app = make_uet_wsgi_app(bm25, None, CondenseLLM(), manifest=manifest)
    prior_meta = {
        "year": 2025,
        "effective_years": [2025],
        "year_status": "official",
        "topic": "cutoff",
        "citations": [{"title": "Điểm chuẩn trúng tuyển ĐH năm 2025", "url": "https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2025"}],
    }
    payload = json.dumps({
        "question": "tóm tắt 2 dòng giúp mình",
        "admission_year": 2026,
        "history": [
            {"role": "user", "content": "điểm chuẩn CN1 và CN8 năm 2025"},
            {"role": "assistant", "content": "Năm 2025, CN1 lấy 28.19 và CN8 lấy 27.86 [1]."},
        ],
        "last_turn_meta": prior_meta,
    }, ensure_ascii=False).encode("utf-8")
    env: dict = {}
    setup_testing_defaults(env)
    env.update({
        "REQUEST_METHOD": "POST",
        "PATH_INFO": "/api/query",
        "CONTENT_TYPE": "application/json",
        "CONTENT_LENGTH": str(len(payload)),
        "HTTP_HOST": "127.0.0.1:8000",
        "wsgi.input": BytesIO(payload),
    })
    res = json.loads(b"".join(app(env, lambda *a: None)).decode("utf-8"))
    assert res["status"] == "answered"
    assert res["policy_reason"] == "style_adjust"
    assert "[1]" in res["answer"]
    assert res["year"] == 2025
    assert res["year_status"] == "official"
    assert len(res["citations"]) == 1
    assert "diem-chuan-2025" in res["citations"][0]["url"]


def test_issue5_media_location_and_qualitative_precision(active_bm25):
    bm25, _ = active_bm25
    # 1. KTX Hòa Lạc must never silently substitute Ký túc xá Mỹ Đình photos or articles
    assert search_campus_overview("KTX Hòa Lạc có không", history=None) == []
    assert retrieve_uet_media("Ký túc xá Hòa Lạc có chưa?", requested_categories=["dormitory"]) == []
    mydinh_docs = search_campus_overview("Ký túc xá Mỹ Đình thế nào", history=None)
    assert len(mydinh_docs) >= 1 and any("Mỹ Đình" in (d.get("title") or "") for d in mydinh_docs)

    # 2. Mismatched faculty photo (e.g., CN20) must not leak when discussing an unrelated topic/major
    cn1_media = retrieve_uet_media("Ảnh Khoa CNTT CN1", requested_categories=["faculty_fit", "campus"])
    for m in cn1_media:
        assert "CN20" not in (m.get("caption") or "") and "Dữ liệu" not in (m.get("caption") or "")

    # 3. Qualitative curriculum query skips giant 20-row broad_programmes dump
    ev = collect_uet_evidence("ngành nào ở UET ít Toán và Lý nhất", bm25, None, selected_year=2026)
    assert len(ev.get("evidence", [])) < 12

    # 4. Specific qualitative curriculum query abstaining must NEVER fall back to generic vague_clarify
    class MissingCurriculumLLM:
        def generate_json(self, prompt, *, schema, **kw):
            props = (schema or {}).get("properties", {}) if isinstance(schema, dict) else {}
            if "answer_vi" in props:
                return {
                    "status": "insufficient_evidence",
                    "answer_vi": "Kho nguồn tuyển sinh UET hiện công bố danh mục ngành và tổ hợp xét tuyển, nhưng chưa có dữ liệu đề cương chi tiết môn học hay tỷ trọng Toán - Lý của từng ngành.",
                    "cited_evidence_ids": [],
                    "missing_scope_note": "chưa có dữ liệu đề cương chi tiết từng môn học theo ngành",
                }
            return {
                "intent_mode": "admissions_lookup", "tone": "neutral", "language": "vi", "is_followup": False,
                "conversational_reply": "", "admissions_query": "UET có ngành nào học ít Toán và Lý nhất không?",
                "admissions_sub_queries": [], "explore_query": "", "visual_categories": [],
                "resolved_programmes": [], "resolved_years": [2026], "temporal_mode": "explicit_year",
            }
        def complete(self, prompt, **kw):
            return None

    res_qual = answer_uet(
        "UET có ngành nào học ít Toán và Lý nhất không?",
        bm25, None, MissingCurriculumLLM(), selected_year=2026, generation_mode="natural_grounded",
    )
    assert res_qual["status"] == "insufficient_evidence"
    assert res_qual.get("policy_reason") != "vague_clarify"
    assert "Mình sẵn sàng hỗ trợ nhưng chưa rõ" not in res_qual["answer"]
    assert "đề cương" in res_qual["answer"].lower() or "môn học" in res_qual["answer"].lower()


def test_issue6_postprocessing_and_ui_persistence():
    import subprocess
    from campusai.rag.uet_answer import _sanitize_output_text

    # Backend text sanitizer drops isolated cross-script artifacts while preserving units/operators
    assert _sanitize_output_text("Trường Đại học Côngχ nghệ") == "Trường Đại học Công nghệ"
    assert _sanitize_output_text("Diện tích 20 m², ≥ 25 điểm, 37°C.") == "Diện tích 20 m², ≥ 25 điểm, 37°C."

    html = (UI_DIR / "pages" / "admissions.html").read_text(encoding="utf-8")
    css = (UI_DIR / "styles" / "admissions.css").read_text(encoding="utf-8")
    js = (UI_DIR / "scripts" / "admissions.js").read_text(encoding="utf-8")

    assert 'id="session-history"' in html and 'id="session-list"' in html
    assert ".copy.copied" in css and ".session-history" in css
    assert "SESSIONS_STORAGE_KEY" in js and "Đã sao chép ✓" in js
    assert "học bổng (NĐ 179)" in js and "last_turn_meta" in js

    # Execute actual JS postProcessResponse function in Node.js vm cleanly
    m = re.search(r"function postProcessResponse\(rawText\)\s*\{[\s\S]*?\n\}", js)
    assert m, "postProcessResponse definition not found in admissions.js"
    node_script = (
        m.group(0)
        + "\nconst cases = ["
        + "postProcessResponse('Ngành CN1 lấy 27.86 và CN2 lấy 26,8 điểm [1] . Côngχ nghệ.'),"
        + "postProcessResponse('Liên hệ 024.3754.7461 trước ngày 15.08 hoặc 15.08.2026.'),"
        + "postProcessResponse('The cutoff score is 27.5 for Computer Science.'),"
        + "]; console.log(JSON.stringify(cases));"
    )
    proc = subprocess.run(["node", "-e", node_script], capture_output=True, text=True, check=True, encoding="utf-8")
    out = json.loads(proc.stdout.strip())
    assert out[0] == "Ngành CN1 lấy 27,86 và CN2 lấy 26,8 điểm [1]. Công nghệ."
    assert out[1] == "Liên hệ 024.3754.7461 trước ngày 15.08 hoặc 15.08.2026."
    assert out[2] == "The cutoff score is 27.5 for Computer Science."

    # Also verify buildCompactLastTurnMeta + buildBoundedQueryBody stay safely below 16KB backend cap
    m_compact = re.search(r"const MAX_QUERY_JSON_BYTES[\s\S]*?function extractLastTurnMeta", js)
    assert m_compact, "buildCompactLastTurnMeta / buildBoundedQueryBody not found in admissions.js"
    fn_block = m_compact.group(0).rsplit("function extractLastTurnMeta", 1)[0]
    node_budget_script = (
        fn_block
        + "\nconst bigCits = Array.from({length: 8}, (_, i) => ({title: 'Nguồn ' + i, url: 'https://uet.vnu.edu.vn/p' + i, excerpt: 'x'.repeat(2500), fragments: [{page: 1, content: 'y'.repeat(2500)}]}));"
        + "\nconst meta = buildCompactLastTurnMeta({status: 'answered', year: 2026, year_status: 'official', citations: bigCits});"
        + "\nconst bigHist = Array.from({length: 8}, (_, i) => ({role: i % 2 ? 'assistant' : 'user', content: 'Thông tin tuyển sinh '.repeat(80)}));"
        + "\nconst raw = buildBoundedQueryBody({question: 'tóm tắt 2 dòng', history: bigHist, admissionYear: 2026, lastTurnMeta: meta});"
        + "\nconst answer = 'x'.repeat(700) + 'Phương án thứ hai' + 'z'.repeat(600);"
        + "\nconst advice = assistantHistoryText({answer, policy_reason: 'career_advisory'});"
        + "\nconst lookup = assistantHistoryText({answer, policy_reason: 'budget_estimate'});"
        + "\nconsole.log(JSON.stringify({bytes: Buffer.byteLength(raw, 'utf8'), cits: meta.citations.length, hasFrags: Boolean(meta.citations[0].fragments), advice, lookup}));"
    )
    proc_b = subprocess.run(["node", "-e", node_budget_script], capture_output=True, text=True, check=True, encoding="utf-8")
    out_b = json.loads(proc_b.stdout.strip())
    assert out_b["bytes"] <= 14500
    assert out_b["cits"] == 6 and out_b["hasFrags"] is False
    assert len(out_b["advice"]) == 1200 and "Phương án thứ hai" in out_b["advice"]
    assert len(out_b["lookup"]) == 600


def test_last_turn_meta_trust_boundary_and_cache_isolation(active_bm25):
    from campusai.rag.uet_answer import sanitize_last_turn_meta

    bm25, manifest = active_bm25
    sanitized = sanitize_last_turn_meta({
        "year": 9999,
        "effective_years": [2025, 1800],
        "year_status": "injected_status",
        "topic": "unknown_topic",
        "citations": [
            {"title": "Phish", "url": "https://evil.example/steal"},
            {"title": "XSS", "url": "javascript:alert(1)"},
            {"title": "Valid UET", "url": "https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2025"},
        ],
    })
    assert sanitized is not None
    assert "year" not in sanitized
    assert sanitized["effective_years"] == [2025]
    assert "year_status" not in sanitized
    assert "topic" not in sanitized
    assert [c["url"] for c in sanitized["citations"]] == ["https://tuyensinh.uet.vnu.edu.vn/diem-chuan-2025"]

    class StyleLLM:
        def generate_json(self, prompt, *, schema, **kw):
            return {
                "intent_mode": "style_adjust", "tone": "neutral", "language": "vi", "is_followup": True,
                "conversational_reply": "Tóm tắt ngắn gọn [1].",
                "admissions_query": "", "admissions_sub_queries": [], "explore_query": "",
                "visual_categories": [], "resolved_programmes": [], "resolved_years": [], "temporal_mode": "unspecified",
            }
        def complete(self, prompt, **kw):
            return None

    app = make_uet_wsgi_app(bm25, None, StyleLLM(), manifest=manifest)

    def _call(meta):
        payload = json.dumps({
            "question": "tóm tắt 2 dòng giúp mình",
            "history": [{"role": "user", "content": "điểm chuẩn"}, {"role": "assistant", "content": "Chi tiết dài."}],
            "last_turn_meta": meta,
        }, ensure_ascii=False).encode("utf-8")
        env: dict = {}
        setup_testing_defaults(env)
        env.update({
            "REQUEST_METHOD": "POST", "PATH_INFO": "/api/query",
            "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(payload)),
            "HTTP_HOST": "127.0.0.1:8000", "wsgi.input": BytesIO(payload),
        })
        return json.loads(b"".join(app(env, lambda *a: None)).decode("utf-8"))

    r25 = _call({"year": 2025, "year_status": "historical", "citations": [{"title": "2025", "url": "https://tuyensinh.uet.vnu.edu.vn/2025"}]})
    r26 = _call({"year": 2026, "year_status": "official", "citations": [{"title": "2026", "url": "https://tuyensinh.uet.vnu.edu.vn/2026"}]})
    assert r25["year"] == 2025 and r25["citations"][0]["url"].endswith("/2025")
    assert r26["year"] == 2026 and r26["citations"][0]["url"].endswith("/2026")
    assert r26.get("cache_hit") is not True


def test_extrema_guards_absent_multiyear_and_partial(active_bm25):
    from campusai.rag.uet_direct import _try_format_metric_extrema, _try_format_filtered_programmes
    from campusai.rag.uet_evidence import _programme_subject

    bm25, _ = active_bm25
    # Absent year (single or partial absent in multi-year) returns None
    assert _try_format_metric_extrema("ngành điểm chuẩn thấp nhất năm 2027", bm25.items, target_years=[2027]) is None
    assert _try_format_metric_extrema("cao nhất 2026 so với 2027", bm25.items, target_years=[2026, 2027]) is None
    # Valid multi-year extrema comparison returns exact extrema for BOTH years
    multi = _try_format_metric_extrema("ngành điểm chuẩn cao nhất năm 2026 so với năm 2025", bm25.items, target_years=[2026, 2025])
    assert multi is not None and "CN11" in multi[0] and "27,78" in multi[0] and "CN1" in multi[0] and "28.19" in multi[0]
    r26 = _try_format_metric_extrema("ngành chỉ tiêu thấp nhất năm 2026", bm25.items, target_years=[2026])
    assert r26 is not None and "60" in r26[0]
    r24 = _try_format_metric_extrema("ngành điểm chuẩn cao nhất năm 2024", bm25.items, target_years=[2024])
    assert r24 is not None and "27,8" in r24[0]

    partial_rows = [
        {"content": "Mã xét tuyển: CN1 | Tên ngành: CNTT | Điểm trúng tuyển: 28,0", "metadata": {"topic": "cutoff", "admission_year": 2022}},
        {"content": "Mã xét tuyển: CN2 | Tên ngành: KTMT | Điểm trúng tuyển: 26,5", "metadata": {"topic": "cutoff", "admission_year": 2022}},
        {"content": "Mã xét tuyển: CN3 | Tên ngành: VLKT | Điểm trúng tuyển: 25,0", "metadata": {"topic": "cutoff", "admission_year": 2022}},
        {"content": "Mã xét tuyển: CN8 | Tên ngành: KHMT | THPT: 27,5 | SAT: 1450", "metadata": {"topic": "cutoff", "admission_year": 2022}},
    ]
    r_part = _try_format_metric_extrema("ngành điểm chuẩn cao nhất năm 2022", partial_rows, target_years=[2022])
    assert r_part is not None and "3/4" in r_part[0]

    # Generic catalog phrase must not become bogus programme_subject, uppercase IT maps cleanly, and "Y khoa" preserves "y"
    assert _programme_subject("Học phí các ngành đào tạo hệ đại học chính quy tại UET?", items=bm25.items) == ""
    assert "CN1" in _programme_subject("Compare IT and Data Science at UET", items=bm25.items)
    assert "CN20" in _programme_subject("Compare IT and Data Science at UET", items=bm25.items)
    fk = _try_format_filtered_programmes("trường có ngành Y khoa không", bm25.items, target_years=[2026])
    assert fk is not None and "y khoa" in fk[0].lower()

    # Multi-topic extrema ("ngành nào điểm chuẩn thấp nhất...") and plural follow-up ("hai ngành vừa rồi") both resolve directly
    from campusai.rag.uet_evidence import resolve_uet_question
    ext_low = answer_uet("ngành nào ở UET có điểm chuẩn thấp nhất năm 2026 so với năm 2025?", bm25, None, None, _skip_nlu=True)
    assert ext_low["status"] == "answered" and "2026" in ext_low["answer"] and "2025" in ext_low["answer"]
    hist_two = [{"role": "user", "content": "If I get 27.0 in 2026, should I look at IT or Artificial Intelligence at VNU-UET?"}]
    res_plural = answer_uet("thế học phí hai ngành vừa rồi hết bao nhiêu một năm?", bm25, None, None, history=hist_two, _skip_nlu=True)
    assert res_plural["status"] == "answered" and "44.000.000" in res_plural["answer"] and "38.000.000" in res_plural["answer"]
    hist_en2 = [{"role": "user", "content": "Between Computer Engineering and Aerospace Engineering at VNU-UET, what were their 2026 cutoffs?"}]
    res_plural2 = answer_uet("thế học phí hai ngành đó năm 2026 là bao nhiêu?", bm25, None, None, history=hist_en2, _skip_nlu=True)
    assert res_plural2["status"] == "answered" and "44.000.000" in res_plural2["answer"] and ("CN2" in res_plural2["answer"] or "Kỹ thuật máy tính" in res_plural2["answer"])
    from campusai.rag.uet_nlu import should_skip_nlu_fast_path
    assert should_skip_nlu_fast_path("thế học phí hai ngành đó năm 2026 là bao nhiêu?", history=hist_en2, is_direct_candidate=True) is False
    fk_media = _try_format_filtered_programmes("UET có tuyển ngành Truyền thông đa phương tiện không", bm25.items, target_years=[2026])
    assert fk_media is not None and "truyen thong" in fk_media[0].lower()

    # H1 regression: named major without explicit CN code must still resolve its quota in programmes (not crowd out via scholarships)
    q_bio = answer_uet("Chỉ tiêu tuyển sinh năm 2026 của ngành Công nghệ sinh học là bao nhiêu?", bm25, None, None, _skip_nlu=True)
    assert q_bio["status"] == "answered" and "CN21" in q_bio["answer"] and "60" in q_bio["answer"]

    # H4 regression: honest missing-evidence disclosure mentioning tuition waivers/loans alongside NĐ 179 passes validator cleanly
    from campusai.rag.uet_grounded import validate_grounded_response
    ev_nd179 = {"E1": {"content": "Chính sách học bổng Chính phủ theo Nghị định số 179/2026/NĐ-CP.", "metadata": {"admission_year": 2026}}}
    assert validate_grounded_response(
        {
            "status": "answered",
            "answer_vi": (
                "Trường áp dụng chính sách học bổng Chính phủ theo Nghị định số 179/2026/NĐ-CP [E1]. "
                "Đối với các chính sách miễn giảm học phí, vay vốn sinh viên hay học bổng khuyến khích học tập chưa được đề cập trong tài liệu tuyển sinh."
            ),
            "cited_evidence_ids": ["E1"],
            "missing_scope_note": "",
        },
        ev_nd179,
    ) is True

    # V4_2 regressions: (1) repeated degraded banners dedupe to once; (2) qualitative missing-policy queries do not dump tuition fallback on rate limit
    from campusai.rag.uet_answer import _dedupe_response_blocks
    from campusai.llm.client import LLMRateLimitError
    banner = "Hệ thống AI tạm thời chạm hạn mức hoặc quá tải; dưới đây là nội dung xác minh trực tiếp từ nguồn UET để bạn đối chiếu (bạn có thể thử lại sau nếu muốn tổng hợp chi tiết hơn):"
    deduped_fb = _dedupe_response_blocks(f"{banner}\n- Dòng A [1]\n\n{banner}\n- Dòng B [2]")
    assert deduped_fb.count("Hệ thống AI tạm thời chạm hạn mức") == 1 and "Dòng A [1]" in deduped_fb and "Dòng B [2]" in deduped_fb

    class _RateLimitLLM:
        def generate_json(self, prompt, *, schema):
            raise LLMRateLimitError("rpm_spacing")

    with pytest.raises(LLMRateLimitError):
        answer_uet(
            "Chính sách miễn giảm học phí năm 2026 tại UET",
            bm25, None, _RateLimitLLM(),
            generation_mode="natural_grounded",
            allow_provider_fallback=True,
            _skip_nlu=True,
        )
    sch_fb = answer_uet(
        "UET năm 2026 có học bổng và miễn giảm học phí nào không?",
        bm25, None, _RateLimitLLM(),
        generation_mode="natural_grounded",
        allow_provider_fallback=True,
        _skip_nlu=True,
    )
    assert sch_fb["status"] == "answered" and sch_fb.get("degraded_fallback") is True
    assert "179/2026" in sch_fb["answer"] and "44.000.000" not in sch_fb["answer"]


def test_style_adjust_validation_cache_scope_timeout_cancellation_and_tuition_units(active_bm25, monkeypatch):
    from campusai.rag.uet_answer import _execute_sub_queries_parallel, _inherit_style_adjust_grounding
    from campusai.rag.uet_direct import _try_format_metric_extrema
    from campusai.uet_web import _VersionedAnswerCache, _meta_cache_scope

    bm25, _ = active_bm25
    real_nd179 = {
        "title": "Học bổng Nghị định 179",
        "url": "https://tuyensinh.uet.vnu.edu.vn/ban-nen-biet/thong-tin-ve-cac-nganh-dao-tao-duoc-ap-dung-chinh-sach-hoc-bong-theo-nghi-dinh-so-179-2026-nd-cp/",
        "admission_year": 2026,
        "status": "official",
    }
    real_tuition_cn1 = {
        "title": "Thông tin tuyển sinh 2026",
        "attachment_url": "https://tuyensinh.uet.vnu.edu.vn/wp-content/images/Thong-tin-tuyen-sinh-DHCQ-nam-2026-dieu-chinh.pdf",
        "page": 10,
        "admission_year": 2026,
        "status": "official",
    }
    prior_meta = {
        "year": 2026,
        "effective_years": [2026],
        "year_status": "official",
        "citations": [real_nd179, real_tuition_cn1],
    }
    hist_prior = [
        {"role": "user", "content": "Học bổng và học phí CN1 năm 2026?"},
        {"role": "assistant", "content": "18/20 ngành thuộc Nghị định 179/2026/NĐ-CP [1]. Học phí CN1 là 44.000.000 đồng [2]."},
    ]

    # 1. Style-adjust dropping markers & fabricating ungrounded claims must NEVER blindly attach [1][2]
    bad_unmarked = _inherit_style_adjust_grounding(
        "Chính sách học bổng, miễn giảm học phí và vay vốn sinh viên năm 2026 tại UET.",
        prior_meta, hist_prior, items=bm25.items, llm=None, question="tóm tắt 2 ý",
    )
    assert bad_unmarked["citations"] == [] and "[1]" not in bad_unmarked["answer"] and bad_unmarked["status"] == "insufficient_evidence"

    # 2. Style-adjust altering a cited number (44.000.000 -> 55.000.000 [2]) must fail validation cleanly
    bad_number = _inherit_style_adjust_grounding(
        "Học phí CN1 năm 2026 là 55.000.000 đồng [2].",
        prior_meta, hist_prior, items=bm25.items, llm=None, question="rút gọn",
    )
    assert bad_number["citations"] == [] and "55.000.000" not in bad_number["answer"]

    # 3. Cache key distinguishes page, section_id, topic and excerpt even on the same PDF URL
    meta_p5 = {"year": 2026, "topic": "programmes", "citations": [{"attachment_url": real_tuition_cn1["attachment_url"], "page": 5, "section_id": "s1", "excerpt": "CN1 quota 460"}]}
    meta_p10 = {"year": 2026, "topic": "tuition", "citations": [{"attachment_url": real_tuition_cn1["attachment_url"], "page": 10, "section_id": "s2", "excerpt": "CN1 tuition 44000000"}]}
    cache = _VersionedAnswerCache("v1")
    k1 = cache.make_key("tóm tắt", None, hist_prior, "natural_grounded", resolved_scope=_meta_cache_scope(meta_p5))
    k2 = cache.make_key("tóm tắt", None, hist_prior, "natural_grounded", resolved_scope=_meta_cache_scope(meta_p10))
    assert k1 != k2

    # 4. Timeout & cancellation stops queued sub-queries from burning quota after deadline
    import time as _t
    calls = []
    class _SlowQuotaLLM:
        quota = object()
        def generate_json(self, prompt, *, schema, **kw):
            calls.append(1)
            _t.sleep(0.35)
            return {"status": "insufficient_evidence", "answer_vi": "Chưa có dữ liệu.", "cited_evidence_ids": [], "missing_scope_note": ""}
        def complete(self, prompt, **kw):
            return None

    orig_mono = _t.monotonic
    t0 = orig_mono()
    # Trigger deadline right after sub-query 0 completes so queued sub-queries 1 & 2 cancel without calling LLM
    monkeypatch.setattr("campusai.rag.uet_answer.time.monotonic", lambda: (orig_mono() - t0) * 300.0)
    try:
        res_timeout = _execute_sub_queries_parallel(
            ["Hỗ trợ học bổng KKHT 2026?", "Chính sách vay vốn sinh viên 2026?", "Miễn giảm học phí sinh viên 2026?"],
            bm25=bm25, dense=None, llm=_SlowQuotaLLM(), selected_year=2026, history=None,
            generation_mode="natural_grounded", allow_provider_fallback=False,
        )
    finally:
        monkeypatch.undo()
    assert res_timeout is not None and len(calls) == 1
    assert any(item["status"] == "provider_error" for item in res_timeout["sub_query_coverage"])

    # 5. Extrema tuition supports 'triệu' scaling and skips incompatible /tháng units
    tuition_rows = [
        {"content": "Mã xét tuyển: CN1 | Tên ngành: CNTT | Học phí năm học 2025-2026: 44.000.000 đồng", "metadata": {"topic": "tuition", "admission_year": 2025}},
        {"content": "Mã xét tuyển: CN12 | Tên ngành: Trí tuệ nhân tạo | Học phí năm học 2025-2026: 38 triệu đồng", "metadata": {"topic": "tuition", "admission_year": 2025}},
        {"content": "Mã xét tuyển: CN20 | Tên ngành: Khoa học dữ liệu | Học phí: 40 triệu đồng", "metadata": {"topic": "tuition", "admission_year": 2025}},
        {"content": "Mã xét tuyển: CN99 | Tên ngành: Học thử | Học phí: 3.500.000 đồng/tháng", "metadata": {"topic": "tuition", "admission_year": 2025}},
    ]
    res_t = _try_format_metric_extrema("ngành nào học phí thấp nhất năm 2025", tuition_rows, target_years=[2025])
    assert res_t is not None and "CN12" in res_t[0] and "CN99" not in res_t[0]

    # 6. Live Q2 regression: explicit summarize/condense follow-up NEVER returns banter fallback ("Mình vẫn đang nghe bạn nói nè!")
    assert classify_semantic_intent("tóm tắt lại thành 1 câu ngắn kèm nguồn giúp mình", has_history=True)["intent"] == "style_adjust"

    class _EmptyOrBanterStyleLLM:
        def generate_json(self, prompt, *, schema, **kw):
            props = (schema or {}).get("properties", {}) if isinstance(schema, dict) else {}
            if "intent_mode" in props:
                return {
                    "intent_mode": "banter", "tone": "neutral", "language": "vi", "is_followup": True,
                    "conversational_reply": "", "admissions_query": "", "admissions_sub_queries": [],
                    "explore_query": "", "visual_categories": [], "resolved_programmes": [],
                    "resolved_years": [], "temporal_mode": "unspecified",
                }
            return {
                "status": "answered",
                "answer_vi": "CN1 năm 2026 có học phí 44.000.000 đồng [E2].",
                "cited_evidence_ids": ["E2"],
                "missing_scope_note": "",
            }
        def complete(self, prompt, **kw):
            raise AssertionError("condense follow-up must never call banter complete()")

    res_condense = answer_uet(
        "tóm tắt lại thành 1 câu ngắn kèm nguồn giúp mình",
        bm25, None, _EmptyOrBanterStyleLLM(),
        history=hist_prior, last_turn_meta=prior_meta,
    )
    assert res_condense["status"] == "answered" and res_condense["policy_reason"] == "style_adjust"
    assert "44.000.000" in res_condense["answer"] and "[1]" in res_condense["answer"]
    assert "vẫn đang nghe bạn nói nè" not in res_condense["answer"]


def test_comprehensive_intelligence_career_advisory_and_general_knowledge_upgrade(active_bm25):
    from campusai.llm.client import LLMResponse
    from campusai.rag.uet_nlu import should_skip_nlu_fast_path

    bm25, _ = active_bm25

    # 1. Fast-path must never short-circuit career advisory, general knowledge, humor, or execution-vs-concept questions
    for non_fast in (
        "1+1= mấy",
        "con chó có mấy chân",
        "quicksort là gì",
        "code cho t bài quicksort đi",
        "học cntt ra làm gì",
        "t thích game nhưng ko giỏi toán thì học ngành gì",
        "AI với khoa học máy tính cái nào ngon hơn",
        "học IT có bị AI thay thế hết ko",
        "uet có tuyển người ngoài hành tinh ko",
    ):
        assert should_skip_nlu_fast_path(non_fast, is_direct_candidate=True) is False, non_fast

    # 2. Heuristic intent & general arithmetic fallback never collapse to outside_scope or vague_clarify
    assert classify_semantic_intent("1+1= mấy")["intent"] == "general_knowledge"
    assert classify_semantic_intent("con chó có mấy chân")["intent"] == "general_knowledge"
    assert classify_semantic_intent("học cntt ra làm gì")["intent"] == "career_advisory"
    assert classify_semantic_intent("AI với khoa học máy tính cái nào ngon hơn")["intent"] == "career_advisory"

    r_math = answer_uet("1+1= mấy", bm25, None, None, _skip_nlu=True)
    assert r_math["status"] == "answered" and r_math["policy_reason"] == "general_knowledge" and "2" in r_math["answer"]

    # 3. Career advisory NLU mode blends deep career guidance with verified UET data cleanly without fake [1] markers
    captured_payloads = []
    class _CareerAdvisorLLM:
        def generate_json(self, prompt, *, schema, **kw):
            return {
                "intent_mode": "career_advisory",
                "tone": "casual",
                "language": "vi",
                "is_followup": False,
                "conversational_reply": "",
                "career_query": "Thích làm game nhưng lo yếu Toán; cần tư vấn vị trí thực tế, lộ trình học tập và ngành UET phù hợp.",
                "admissions_query": "",
                "admissions_sub_queries": [],
                "explore_query": "",
                "visual_categories": [],
                "resolved_programmes": [],
                "resolved_years": [],
                "temporal_mode": "unspecified",
            }
        def complete(self, prompt, **kw):
            captured_payloads.append(prompt)
            return LLMResponse(
                "Làm game không chỉ có mỗi code engine hay toán 3D nặng đâu nha! Bạn có thể đi theo hướng Gameplay/UI, Game Design, Technical Art hoặc QA. "
                "Lộ trình hợp lý là bắt đầu làm game nhỏ với Unity/Godot để luyện tư duy logic thực tế, đồng thời củng cố dần đại số tuyến tính và vector qua dự án.",
                {},
                12.0,
            )

    r_career = answer_uet(
        "t thích game nhưng ko giỏi toán thì học ngành gì",
        bm25, None, _CareerAdvisorLLM(), selected_year=2026,
    )
    assert r_career["status"] == "answered" and r_career["policy_reason"] == "career_advisory"
    assert r_career["citations"] == []
    assert "Unity" in r_career["answer"] and "CN1" in captured_payloads[0]

    # 4. Rector-only explore strips Vice-Rectors and FIT faculty counts even from payload sent to llm.complete
    seen_explore_sources = []
    class _ExploreCheckLLM:
        def generate_json(self, prompt, *, schema, **kw):
            return {
                "intent_mode": "explore", "tone": "neutral", "language": "vi", "is_followup": False,
                "conversational_reply": "", "admissions_query": "", "admissions_sub_queries": [],
                "explore_query": "Hiệu trưởng Trường Đại học Công nghệ ĐHQGHN là ai?",
                "visual_categories": [], "resolved_programmes": [], "resolved_years": [],
                "temporal_mode": "unspecified",
            }
        def complete(self, prompt, **kw):
            seen_explore_sources.append(prompt)
            return LLMResponse("Hiệu trưởng Trường Đại học Công nghệ – ĐHQGHN (VNU-UET) là **GS. TS. Chử Đức Trình** [1].", {}, 8.0)

    r_rector = answer_uet("hiệu trưởng uet là ai", bm25, None, _ExploreCheckLLM(), selected_year=2026)
    assert r_rector["status"] == "answered" and "Chử Đức Trình" in r_rector["answer"]
    assert seen_explore_sources and "Phó Hiệu trưởng" not in seen_explore_sources[0] and "100 cán bộ" not in seen_explore_sources[0]

    # 5. Emotional sharing fallback stays empathetic without forced admissions redirect
    r_stress = answer_uet("dạo này t buồn với stress quá bro ơi", bm25, None, None, _skip_nlu=True)
    assert r_stress["status"] == "answered" and r_stress["policy_reason"] == "banter"
    assert "tuyển sinh" not in r_stress["answer"].lower()

    # 6. Multi-clause career advisory ("thích làm game nhưng ko giỏi toán, ra trường làm vị trí gì") never emits outside_scope banner
    r_game_fb = answer_uet(
        "t thích làm game nhưng ko giỏi toán lắm thì nên theo ngành nào, ra trường làm những vị trí gì thực tế?",
        bm25, None, None, _skip_nlu=True,
    )
    assert r_game_fb["policy_reason"] == "career_advisory"
    assert "ngoài phạm vi" not in r_game_fb["answer"].lower()

    # 7. Polite Vietnamese arithmetic & named-programme math anxiety / advice phrasing never collapse into acknowledgment or bare quota lookup
    r_polite_math = answer_uet("56 + 44 bằng bao nhiêu thế ạ?", bm25, None, None, _skip_nlu=True)
    assert r_polite_math["policy_reason"] == "general_knowledge"
    assert "100" in r_polite_math["answer"]

    r_ai_anxiety = answer_uet(
        "Mình muốn theo ngành Trí tuệ nhân tạo nhưng sợ toán rời rạc khó quá thì có lời khuyên gì không?",
        bm25, None, None, _skip_nlu=True,
    )
    assert r_ai_anxiety["policy_reason"] == "career_advisory"
    assert "chỉ tiêu tuyển sinh 320" not in r_ai_anxiety["answer"].lower()


@pytest.mark.parametrize(
    ("admissions_queries", "explore", "expected"),
    [
        (1, False, "admissions"),
        (2, False, "multiple"),
        (0, True, "explore"),
        (1, True, "admissions"),
    ],
)
def test_career_plan_executes_only_the_evidence_lookup_it_uses(
    active_bm25, monkeypatch, admissions_queries, explore, expected
):
    from campusai.llm.client import LLMResponse
    from campusai.rag import uet_answer

    bm25, manifest = active_bm25
    calls = []
    evidence = {"status": "answered", "answer": "Thông tin đã kiểm chứng.", "citations": []}
    queries = ["Học phí ngành CN14 ra sao?", "Chỉ tiêu ngành CN14 là bao nhiêu?"]

    def record_evidence(route):
        def lookup(*args, **kwargs):
            calls.append(route)
            return evidence

        return lookup

    class CareerPlanner:
        def generate_json(self, prompt, *, schema, **kwargs):
            return {
                "intent_mode": "career_advisory",
                "language": "vi",
                "admissions_query": queries[0] if admissions_queries == 1 else "",
                "admissions_sub_queries": queries if admissions_queries == 2 else [],
                "explore_query": "Có ảnh phòng lab không?" if explore else "",
            }

        def complete(self, prompt, **kwargs):
            assert json.loads(prompt)["verified_uet_facts"] == evidence["answer"]
            calls.append("career")
            return LLMResponse("Hãy bắt đầu với một dự án nhỏ để thử hướng này.", {}, 1.0)

    monkeypatch.setattr(uet_answer, "answer_uet", record_evidence("admissions"))
    monkeypatch.setattr(uet_answer, "_execute_sub_queries_parallel", record_evidence("multiple"))
    monkeypatch.setattr(uet_answer, "_campus_explore_reply", record_evidence("explore"))
    app = make_uet_wsgi_app(bm25, None, CareerPlanner(), manifest=manifest)
    result = _post_query(app, "Em mê đồ họa 3D mà còn yếu toán, nên theo hướng nào để làm phim?")

    assert result["policy_reason"] == "career_advisory"
    assert calls == [expected, "career"]


@pytest.mark.parametrize(
    ("draft", "supported"),
    [
        ("For 2026, the quota for CN14 is 60 [1]. Try a small prototype first.", True),
        ("Try a small prototype first.", True),
        ("For 2026, the quota for CN14 is 997 [1].", False),
        ("For 2026, the quota for CN14 is 997.", False),
    ],
)
def test_career_draft_cannot_reassign_an_existing_citation(draft, supported):
    from campusai.llm.client import LLMResponse
    from campusai.rag.uet_answer import _career_advisory_reply

    answer = "For 2026, the quota for CN14 is 60 [1]."
    source = "https://tuyensinh.uet.vnu.edu.vn/example"
    cited_result = {
        "status": "answered", "answer": answer, "year": 2026, "topic": "programmes",
        "citations": [{"url": source, "admission_year": 2026, "excerpt": "CN14 | Quota: 60"}],
    }
    items = [{"content": "CN14 | Quota: 60", "metadata": {
        "canonical_url": source, "admission_year": 2026, "topic": "programmes",
    }}]

    class Advisor:
        def complete(self, prompt, **kwargs):
            return LLMResponse(draft, {}, 1.0)

    result = _career_advisory_reply("How should I prepare for CN14?", llm=Advisor(),
                                   items=items, uet_res=cited_result, english=True)

    assert answer in result["answer"]
    assert "997" not in result["answer"]
    assert result["citations"] == cited_result["citations"]
    assert bool(result.get("conversational_llm")) is supported


def test_mixed_bridge_preserves_advice_without_asserting_a_payment_schedule():
    from campusai.rag.uet_answer import _merge_planned_response

    source = {"url": "https://tuyensinh.uet.vnu.edu.vn/example"}
    response = _merge_planned_response(
        bridge="Bạn có thể lập quỹ dự phòng riêng. Trường thu học phí theo từng học kỳ.",
        admissions_res={"status": "answered", "answer": "Mức công bố là 38 triệu đồng/năm [1].",
                        "citations": [source]},
        explore_res=None, visual_categories=[], question="Lập ngân sách thế nào?", history=None,
    )
    assert response["citations"] == [source]
    assert "38 triệu đồng/năm [1]" in response["answer"]
    assert "lập quỹ dự phòng riêng" in response["answer"]
    assert "thu học phí theo từng học kỳ" not in response["answer"]
    assert response["conversational_llm"] is True


def test_mixed_unverified_part_cannot_confirm_or_deny_a_school_policy():
    from campusai.rag.uet_answer import _merge_planned_response

    response = _merge_planned_response(
        bridge="Bạn có thể hỏi thư viện về phương án mượn thiết bị.",
        admissions_res={"status": "answered", "answer": "UET chưa có chính sách cho mượn máy tính.",
                        "citations": []},
        explore_res=None, visual_categories=[], question="Thông tin này đã xác minh chưa?", history=None,
    )
    assert "chưa có nguồn chính thức" in response["answer"]
    assert "chưa có chính sách" not in response["answer"]
    assert "hỏi thư viện" in response["answer"]


def test_career_followup_preserves_later_options_and_the_users_constraints():
    import json

    from campusai.llm.client import LLMResponse
    from campusai.rag.uet_answer import _career_advisory_reply

    request = "Mình chỉ có bút giấy. Cho hai hoạt động thử."
    second_activity = "Hai: Lập bảng phân loại dữ liệu."
    feedback = "Bài thứ hai hợp với mình hơn."
    history = [
        {"role": "assistant", "content": "x" * 1500},
        {"role": "user", "content": request},
        {"role": "assistant", "content": "Một: " + "Đo và ghi số liệu. " * 38 + second_activity},
    ]

    class Advisor:
        def complete(self, prompt, **options):
            payload = json.loads(prompt)
            assert payload["user_question"] == feedback
            assert len(payload["recent_dialogue"][0]["content"]) == 360
            assert payload["recent_dialogue"][1]["content"] == request
            assert payload["recent_dialogue"][2]["content"].endswith(second_activity)
            return LLMResponse("Thử vẽ thêm một cách phân nhóm dữ liệu trên giấy.", {}, 1.0)

    result = _career_advisory_reply(feedback, history=history, llm=Advisor())
    assert result["status"] == "answered"


@pytest.mark.parametrize("finish_reason", ["STOP", "MAX_TOKENS"])
def test_career_with_no_source_omits_institutional_claims_and_truncated_drafts(finish_reason):
    from campusai.llm.client import LLMResponse
    from campusai.rag.uet_answer import _career_advisory_reply

    class Advisor:
        def complete(self, prompt, **options):
            return LLMResponse(
                "UET cho phép sinh viên dùng phòng máy ngoài giờ. "
                "Hãy vẽ thử hai mẫu giao diện trên giấy.",
                {}, 1.0, finish_reason=finish_reason,
            )

    result = _career_advisory_reply("Em nên thử ngành thiết kế thế nào?", llm=Advisor())
    assert not result["citations"]
    assert "phòng máy ngoài giờ" not in result["answer"]
    assert ("mẫu giao diện trên giấy" in result["answer"]) is (finish_reason == "STOP")


def test_career_provider_overload_does_not_claim_rate_limit():
    from urllib.error import HTTPError

    from campusai.llm.client import LLMProviderError
    from campusai.rag.uet_answer import _career_advisory_reply

    class Advisor:
        def complete(self, *_args, **_kwargs):
            raise LLMProviderError("overloaded") from HTTPError("https://example.invalid", 503, "", {}, None)

    result = _career_advisory_reply("Tư vấn giúp mình chọn ngành", llm=Advisor())
    assert result["degraded_fallback"]
    assert result["degraded_reason"] == "provider_overloaded"
    assert "gián đoạn" in result["answer"] and "hạn mức" not in result["answer"]
