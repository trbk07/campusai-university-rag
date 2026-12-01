"""Live >=20-turn continuous real-AI + Chrome browser evaluation for upgraded CampusAI VNU-UET."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import threading
import time
import yaml

from campusai.deployment.local_server import make_local_server
from campusai.llm.client import GeminiClient
from campusai.uet_web import make_uet_wsgi_app
from scripts.operations.uet_lite import load_lite_index
from scripts.release.browser_question_locks import check_new_questions
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal

ROOT = Path(__file__).resolve().parents[2]
INDEX_DIR = ROOT / "data" / "uet" / "index-release-reviewed-final-20261129"
FREE_LLM_CFG = ROOT / "configs" / "free_llm.yaml"

# 22 fresh conversational, humorous, emotional, bilingual, multi-turn, and visual turns
CONVERSATION_TURNS = [
    {"id": "T01", "kind": "greeting_slang", "q": "hé lô bro ơi, nay rảnh hônggg 😎", "expect_media": False},
    {"id": "T02", "kind": "capability_humor", "q": "bạn giúp đc gì cho sĩ tử đang run cầm cập trước mùa thi đây?", "expect_media": False},
    {"id": "T03", "kind": "typo_unaccented_adm", "q": "cho tui hoi nganh khmt uet nam 2026 lay bao nhiu diem z?", "expect_media": False, "expect_substrings": ["26"]},
    {"id": "T04", "kind": "emotion_tease", "q": "ối dồi ôi điểm cao thế chắc trượt vỏ chuối rùi 😭 bot có an ủi đc câu nào k", "expect_media": False},
    {"id": "T05", "kind": "followup_after_joke", "q": "thui nói chứ quay lại ngành vừa nãy thì học phí năm học 2026-2027 bn z bạn?", "expect_media": False},
    {"id": "T06", "kind": "praise_banter", "q": "ủa trả lời mượt dữ z trời, AI hay người thật đang gõ phím đó 😂", "expect_media": False},
    {"id": "T07", "kind": "multi_intent_adm", "q": "so sánh giúp mình điểm chuẩn 2026 giữa CN1 với CN8, tiện cho hỏi trường có xét IELTS 6.5 quy đổi điểm tiếng Anh k?", "expect_media": False},
    {"id": "T08", "kind": "followup_threshold", "q": "vậy còn ngưỡng bảo đảm chất lượng đầu vào 2026 của CN1 là mấy điểm?", "expect_media": False},
    {"id": "T09", "kind": "campus_visual", "q": "nghe đồn UET học ở Xuân Thủy với cả Hòa Lạc, khuôn viên trường trông thế nào cho mình xem ảnh với", "expect_media": True, "test_lightbox": True},
    {"id": "T10", "kind": "clubs_visual", "q": "ở trường có các câu lạc bộ nào vui không, sinh viên UET hoạt động thế nào?", "expect_media": True},
    {"id": "T11", "kind": "faculty_lab_visual", "q": "kể mình nghe về Khoa Điện tử Viễn thông với các phòng thí nghiệm, nghiên cứu của sinh viên UET đi", "expect_media": True},
    {"id": "T12", "kind": "english_switch", "q": "Awesome! By the way, does VNU-UET consider SAT scores for 2026 admission?", "expect_media": False},
    {"id": "T13", "kind": "sarcasm_oos", "q": "bạn giỏi thế chắc biết đề thi toán năm sau ra gì đúng k 😏", "expect_media": False},
    {"id": "T14", "kind": "casual_food", "q": "nay trời mưa buồn ngủ quá, ăn gì cho tỉnh táo cày đề đây bot?", "expect_media": False},
    {"id": "T15", "kind": "factual_oos_boundary", "q": "tiền phòng ký túc xá UET một tháng bao nhiêu thế?", "expect_media": False},
    {"id": "T16", "kind": "dorm_overview_explore", "q": "vậy ký túc xá Mỹ Đình giới thiệu sơ qua ra sao bạn?", "expect_media": False},
    {"id": "T17", "kind": "scholarship_paraphrase", "q": "nếu học giỏi hoặc hoàn cảnh khó khăn thì vào UET có hỗ trợ tài chính hay học bổng gì k?", "expect_media": False},
    {"id": "T18", "kind": "contact_portal", "q": "cho mình xin số điện thoại tư vấn tuyển sinh với trang web nộp hồ sơ online UET nha", "expect_media": False},
    {"id": "T19", "kind": "author_identity", "q": "ai là người code ra con bot thông minh thế này vậy?", "expect_media": False, "expect_substrings": ["Trương Bảo Kiên"]},
    {"id": "T20", "kind": "jobfair_visual", "q": "sinh viên UET ra trường có dễ tìm việc làm không, trường có ngày hội việc làm chứ?", "expect_media": True},
    {"id": "T21", "kind": "robotics_followup", "q": "oke chốt lại nếu mình nhắm CN17 Kỹ thuật Robot năm 2026 thì điểm chuẩn 2026 và học phí thế nào?", "expect_media": False},
    {"id": "T22", "kind": "warm_goodbye", "q": "oke quá chi tiết luôn, cảm ơn bro nhiều nha, tối ngủ ngon! 👋", "expect_media": False},
]


def _make_live_gemini(output_dir: Path, api_key: str) -> GeminiClient:
    cfg = yaml.safe_load(FREE_LLM_CFG.read_text(encoding="utf-8"))["llm"]
    return GeminiClient(
        api_key=api_key,
        model=cfg["model"],
        generation_config=cfg.get("generation_config"),
        overload_circuit_path=str(output_dir / "circuit.sqlite3"),
        max_retries=0,
        json_mode=cfg.get("json_mode", "native"),
        timeout=45,
    )


def main() -> None:
    import os
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Run with scripts.operations.with_gemini_key so GEMINI_API_KEY is set")

    # Enforce question_lock_registry non-overlap preflight
    questions = [t["q"] for t in CONVERSATION_TURNS]
    lock_check = check_new_questions(ROOT, questions)
    assert lock_check["all_genuinely_unasked"] is True

    out_dir = args.output.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    os.environ["CAMPUSAI_UET_GENERATION_MODE"] = "natural_grounded"
    bm25, manifest = load_lite_index(INDEX_DIR)
    llm = _make_live_gemini(out_dir, api_key)

    call_log = []
    orig_complete = llm.complete
    orig_gen_json = llm.generate_json

    def tracked_complete(prompt, **kwargs):
        t0 = time.perf_counter()
        resp = orig_complete(prompt, **kwargs)
        call_log.append({"kind": "complete", "ms": round((time.perf_counter() - t0) * 1000, 1)})
        return resp

    def tracked_gen_json(prompt, *, schema=None, **kwargs):
        t0 = time.perf_counter()
        resp = orig_gen_json(prompt, schema=schema, **kwargs)
        call_log.append({"kind": "generate_json", "ms": round((time.perf_counter() - t0) * 1000, 1)})
        return resp

    llm.complete = tracked_complete
    llm.generate_json = tracked_gen_json

    app = make_uet_wsgi_app(bm25, None, llm, manifest=manifest)
    http_trace = []

    def traced_app(environ, start_response):
        t0 = time.perf_counter()
        status_holder = []

        def start(status, headers, exc_info=None):
            status_holder.append(status)
            return start_response(status, headers, exc_info)

        res = app(environ, start)
        if environ.get("PATH_INFO") == "/api/query":
            http_trace.append({
                "status": status_holder[0] if status_holder else "",
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            })
        return res

    server = make_local_server("127.0.0.1", 0, traced_app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"

    browser = video = None
    turn_results = []
    try:
        browser = HeadlessLocal(args.browser, out_dir)
        video = BrowserVideo(out_dir, fps=5)
        browser.call("Emulation.setDeviceMetricsOverride", {
            "width": 1440, "height": 900, "deviceScaleFactor": 1, "mobile": False,
        })
        browser.call("Page.navigate", {"url": base})
        browser.wait_for("document.querySelector('#year')?.options.length > 1", 10, "readiness")

        for idx, turn in enumerate(CONVERSATION_TURNS, 1):
            before_calls = len(call_log)
            before_turns = browser.evaluate("document.querySelectorAll('#conversation .answer').length")
            t0 = time.perf_counter()
            browser.evaluate("document.querySelector('#question').value=" + json.dumps(turn["q"]))
            browser.evaluate("document.querySelector('#send').click()")
            browser.wait_for(
                f"document.querySelector('#stop').hidden && document.querySelectorAll('#conversation .answer').length > {before_turns}",
                50,
                f"turn_{turn['id']}",
            )
            wall_ms = round((time.perf_counter() - t0) * 1000, 1)
            # Allow lazy images to start/complete loading if visual
            if turn["expect_media"]:
                time.sleep(2.2)
                browser.evaluate("document.querySelector('#chat').scrollTop = document.querySelector('#chat').scrollHeight")
                time.sleep(0.8)

            dom_info = browser.evaluate("""(() => {
                const ans = document.querySelector('#conversation .answer:last-child');
                const body = ans.querySelector('.answer-body');
                const imgs = [...ans.querySelectorAll('.media-gallery img')];
                const drawer = ans.querySelector('.sources-drawer');
                return {
                    cls: ans.className,
                    text: body ? body.innerText : ans.innerText,
                    hasTable: !!ans.querySelector('.answer-table'),
                    hasList: !!ans.querySelector('.answer-list'),
                    sourceCount: ans.querySelectorAll('.source').length,
                    drawerClosedByDefault: drawer ? !drawer.open : null,
                    mediaCount: imgs.length,
                    loadedMediaCount: imgs.filter(im => im.complete && im.naturalWidth > 0).length,
                    overflow: document.documentElement.scrollWidth > innerWidth
                };
            })()""")

            lightbox_ok = None
            if turn.get("test_lightbox") and dom_info["mediaCount"] > 0:
                browser.evaluate("document.querySelector('#conversation .answer:last-child .media-thumb-btn').click()")
                time.sleep(0.5)
                lb_open = browser.evaluate("!document.querySelector('#media-lightbox').hidden && document.querySelector('main').inert")
                browser.screenshot("live-lightbox-desktop.png")
                browser.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape"})
                time.sleep(0.2)
                lb_closed = browser.evaluate("document.querySelector('#media-lightbox').hidden && !document.querySelector('main').inert")
                lightbox_ok = bool(lb_open and lb_closed)

            if idx in (7, 9, 10, 20):
                browser.screenshot(f"live-turn-{turn['id']}-desktop.png")

            # Respect Gemini 15 RPM pace cleanly when real provider calls happened
            llm_calls_used = len(call_log) - before_calls
            if llm_calls_used > 0:
                time.sleep(4.2)

            substrings_ok = all(s in dom_info["text"] for s in turn.get("expect_substrings", []))
            media_ok = (dom_info["mediaCount"] > 0 and dom_info["loadedMediaCount"] > 0) if turn["expect_media"] else True

            turn_results.append({
                "id": turn["id"],
                "kind": turn["kind"],
                "question": turn["q"],
                "wall_ms": wall_ms,
                "llm_calls": llm_calls_used,
                "media_count": dom_info["mediaCount"],
                "loaded_media_count": dom_info["loadedMediaCount"],
                "source_count": dom_info["sourceCount"],
                "drawer_collapsed": dom_info["drawerClosedByDefault"],
                "overflow_desktop": dom_info["overflow"],
                "lightbox_ok": lightbox_ok,
                "substrings_ok": substrings_ok,
                "media_ok": media_ok,
                "answer_preview": dom_info["text"][:320],
            })
            print(f"[{turn['id']}] {wall_ms}ms | llm={llm_calls_used} | media={dom_info['loadedMediaCount']}/{dom_info['mediaCount']} | src={dom_info['sourceCount']} | {dom_info['text'][:85]!r}")

        # Mobile 390x844 responsive check at end of continuous 22-turn conversation
        browser.call("Emulation.setDeviceMetricsOverride", {
            "width": 390, "height": 844, "deviceScaleFactor": 1, "mobile": True,
        })
        time.sleep(0.4)
        browser.evaluate("document.querySelector('#chat').scrollTop = document.querySelector('#chat').scrollHeight")
        mobile_overflow = browser.evaluate("document.documentElement.scrollWidth > innerWidth")
        browser.screenshot("live-22turns-mobile-390.png")

        summary = {
            "started_utc": datetime.now(timezone.utc).isoformat(),
            "model": llm.model,
            "total_turns": len(turn_results),
            "total_llm_calls": len(call_log),
            "zero_llm_turns": sum(1 for r in turn_results if r["llm_calls"] == 0),
            "visual_turns_verified": sum(1 for r in turn_results if r["media_count"] > 0 and r["loaded_media_count"] > 0),
            "all_overflow_free_desktop": all(not r["overflow_desktop"] for r in turn_results),
            "mobile_overflow": mobile_overflow,
            "all_passed": all(r["substrings_ok"] and r["media_ok"] and not r["overflow_desktop"] and (r["lightbox_ok"] in (None, True)) for r in turn_results) and not mobile_overflow,
            "turns": turn_results,
            "browser_exceptions": browser.events,
        }
        (out_dir / "live_22turn_report.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({
            "all_passed": summary["all_passed"],
            "total_turns": summary["total_turns"],
            "total_llm_calls": summary["total_llm_calls"],
            "zero_llm_turns": summary["zero_llm_turns"],
            "visual_turns_verified": summary["visual_turns_verified"],
            "mobile_overflow": summary["mobile_overflow"],
            "browser_exceptions": len(browser.events),
        }))
    finally:
        if video:
            video.close()
        if browser:
            browser.close()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


if __name__ == "__main__":
    main()
