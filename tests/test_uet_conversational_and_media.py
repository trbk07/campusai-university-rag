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
from campusai.rag.uet_evidence import resolve_uet_question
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
    def __init__(self) -> None:
        self.complete_calls = 0
        self.json_calls = 0
        self.prompts: list[str] = []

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
                "UET sở hữu khuôn viên hiện đại tại Xuân Thủy và Hòa Lạc với nhiều hoạt động CLB sôi nổi [1].",
                {},
                12.0,
            )
        return LLMResponse("Haha nghe hợp lý ghê! Có chuyện gì thú vị cứ kể tiếp nha.", {}, 10.0)

    def generate_json(self, prompt: str, *, schema=None):
        self.json_calls += 1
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


def test_conversational_and_campus_explore_end_to_end(active_bm25):
    bm25, manifest = active_bm25
    stub = _StubConversationLLM()
    app = make_uet_wsgi_app(bm25, None, stub, manifest=manifest)

    # Banter uses conversational LLM and returns rich natural reply + passes history
    r_joke = _post_query(app, "haha bot thông minh ghê, đùa tí thôi", year=2026)
    assert r_joke["status"] == "answered"
    assert r_joke["policy_reason"] == "banter"
    assert stub.complete_calls == 1
    # Cached hit skips redundant LLM call
    r_joke2 = _post_query(app, "haha bot thông minh ghê, đùa tí thôi", year=2026)
    assert r_joke2.get("cache_hit") is True
    assert stub.complete_calls == 1

    # Campus exploration synthesizes official overview + cites official URL + attaches verified media
    r_campus = _post_query(app, "Khuôn viên UET Hòa Lạc và các CLB sinh viên có gì vui? Cho xem ảnh nhé", year=2026)
    assert r_campus["status"] == "answered"
    assert r_campus["policy_reason"] == "campus_explore"
    assert r_campus.get("year") is None
    assert len(r_campus["citations"]) >= 1
    assert all(c["url"].startswith("https://") for c in r_campus["citations"])
    assert len(r_campus.get("media", [])) >= 1
    assert all(is_verified_media_url(m["image_url"]) for m in r_campus["media"])
    assert stub.complete_calls == 2


    # Broad informal image/campus asks always return diverse real photos + official overview
    for broad_q in ("thế h cho t xem ảnh của trường t được k", "khuôn viên hòa lạc"):
        rb = _post_query(app, broad_q, year=2026)
        assert rb["status"] == "answered", broad_q
        assert rb["policy_reason"] == "campus_explore", broad_q
        assert len(rb["citations"]) >= 1, broad_q
        assert len(rb.get("media", [])) >= 3, broad_q

    # Verify packaged fallback inside campusai.rag.data works cleanly when repo configs dir is unavailable
    from campusai.rag import uet_media
    assert (Path(uet_media.__file__).resolve().with_name("data") / "uet_media_catalog.json").exists()
    assert (Path(uet_media.__file__).resolve().with_name("data") / "uet_campus_overview.json").exists()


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
    assert ".media-gallery" in css and ".media-lightbox" in css
    assert "safeMediaUrl" in js and "renderMediaGallery" in js and "openLightbox" in js
    assert "2679558515.e.cdneverest.net" in build_mjs
    # Ensure ALLOWED_MEDIA_HOSTS in JS and Python match
    for host in ALLOWED_MEDIA_HOSTS:
        assert host in js
