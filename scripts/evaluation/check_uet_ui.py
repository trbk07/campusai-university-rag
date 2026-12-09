"""Record actual UET UI behavior with controlled offline fixtures, never inference.

This checks presentation/transport states only. It cannot certify admissions
accuracy, real model availability, a deployed endpoint or final acceptance.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import threading
import time
from urllib.error import HTTPError, URLError

from campusai.deployment.local_server import make_local_server
from campusai.llm.client import LLMError, LLMProviderError, LLMRateLimitError, LLMResponseError
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.uet_web import make_uet_wsgi_app
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal


class FixtureSelector:
    def __init__(self):
        self.mode = "answer"
        self.release = threading.Event()
        self.entered = threading.Event()

    def generate_json(self, prompt, *, schema):
        if self.mode == "rate_limit":
            raise LLMRateLimitError("controlled UI fixture")
        if self.mode == "unavailable":
            raise LLMError("controlled UI fixture")
        if self.mode == "overloaded":
            raise LLMProviderError("controlled overload fixture") from HTTPError(
                "https://provider.invalid", 503, "controlled fixture", {"Retry-After": "37"}, None)
        if self.mode == "provider_timeout":
            raise LLMProviderError("controlled timeout fixture") from URLError(TimeoutError())
        if self.mode == "invalid_answer":
            raise LLMResponseError("controlled invalid-answer fixture")
        if self.mode == "pending":
            self.entered.set()
            if not self.release.wait(20):
                raise LLMError("fixture release timed out")
        content = json.loads(prompt.split("\n", 1)[1])["evidence"][0]["content"].split("\n\n", 1)[0]
        return {"claims": [{"text": content[-1100:], "support": [
            {"id": 1, "quote": content[-1100:]}]}], "qualifications": [], "missing_information": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=False)
    root = Path(__file__).resolve().parents[2]
    fixture = FixtureSelector()
    items = [{
        "chunk_id": "ui-fixture", "page": 1,
        "heading_path": ["UI fixture — not admissions evidence"],
        "content": ("Dữ liệu kiểm thử giao diện, không phải câu trả lời tuyển sinh. " * 24
                    + "Phép thử 4 * 6 * 2 = 48. Giữ *chữ nghiêng*, **chữ đậm** và `7 * 5`. "
                    + '<img src=x onerror="window.__fixture_xss=1">'),
        "metadata": {"admission_year": 2026, "status": "official", "topic": "tuition",
                     "published_at": "2026-05-20T00:00:00Z", "publication_status": "declared_by_source_metadata",
                     "canonical_url": "https://uet.vnu.edu.vn/"},
    }]
    items[0]["fragments"] = [
        {"page": 1, "content": items[0]["content"]},
        {"page": 2, "content": "Ghi chú kiểm thử: nguồn nhiều trang; không phải thông tin tuyển sinh."},
    ]
    items[0]["content"] = "\n\n".join(fragment["content"] for fragment in items[0]["fragments"])
    dense = DenseIndex()  # Hash fixture only; no real encoder/provider is loaded.
    dense.build(items, corpus_id="ui-fixture-not-admissions")
    app = make_uet_wsgi_app(BM25Index(items), dense, fixture)
    trace = []

    def recording_app(environ, start_response):
        def start(status, headers, exc_info=None):
            trace.append({"method": environ["REQUEST_METHOD"], "path": environ["PATH_INFO"],
                          "status": status, "fixture_mode": fixture.mode,
                          "retry_after": dict(headers).get("Retry-After"),
                          "at_utc": datetime.now(timezone.utc).isoformat()})
            return start_response(status, headers, exc_info)
        return app(environ, start)

    server = make_local_server("127.0.0.1", 0, recording_app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    browser = video = None
    steps = []
    receipt = {"kind": "uet_ui_controlled_fixture_browser_check", "provider_attempts": 0,
               "real_encoder_loaded": False, "admissions_accuracy_measured": False,
               "started_utc": datetime.now(timezone.utc).isoformat(), "checks": steps,
               "source_sha256": {name: sha256((root / name).read_bytes()).hexdigest() for name in [
                   "src/campusai/ui/pages/admissions.html", "src/campusai/ui/styles/admissions.css",
                   "src/campusai/ui/scripts/admissions.js", "src/campusai/uet_web.py",
                   "src/campusai/rag/uet_answer.py", "src/campusai/llm/failures.py"]}}

    def check(label, expression):
        result = browser.evaluate(expression)
        steps.append({"check": label, "pass": result is True})
        if result is not True:
            raise AssertionError(label + ": " + str(result))

    def viewport(width, height):
        browser.call("Emulation.setDeviceMetricsOverride", {
            "width": width, "height": height, "deviceScaleFactor": 1, "mobile": width < 900})

    def click(selector):
        browser.evaluate(f"document.querySelector({json.dumps(selector)}).click()")

    def submit(question):
        browser.evaluate("document.querySelector('#question').value=" + json.dumps(question))
        click("#send")

    def settled():
        browser.wait_for("document.querySelector('#stop').hidden", 10, "fixture_response")

    try:
        browser = HeadlessLocal(args.browser, args.output)
        video = BrowserVideo(args.output, fps=5)
        viewport(1440, 900)
        browser.call("Page.navigate", {"url": base})
        browser.wait_for("document.querySelector('#year')?.options.length === 2", 10, "readiness")
        check("desktop_no_horizontal_overflow", "document.documentElement.scrollWidth <= innerWidth")
        check("desktop_primary_token", "getComputedStyle(document.documentElement).getPropertyValue('--primary').trim() === '#164B91'")
        browser.screenshot("desktop-welcome.png")

        for width, height in [(800, 900), (390, 844), (360, 800)]:
            viewport(width, height)
            time.sleep(.1)
            check(f"welcome_{width}_no_horizontal_overflow", "document.documentElement.scrollWidth <= innerWidth")
            click("#menu")
            check(f"drawer_{width}_focus_and_backdrop", "document.activeElement.id === 'close-menu' && !document.querySelector('#backdrop').hidden && document.querySelector('main').inert")
            browser.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Escape", "code": "Escape"})
            check(f"drawer_{width}_escape_returns_focus", "document.activeElement.id === 'menu' && document.querySelector('#backdrop').hidden && !document.querySelector('main').inert")
            click("#menu")
            click("#backdrop")
            check(f"drawer_{width}_backdrop_closes", "document.querySelector('#menu').getAttribute('aria-expanded') === 'false'")
        browser.screenshot("mobile-welcome-360.png")

        submit("Học phí — kiểm thử giao diện, không phải đánh giá tuyển sinh")
        settled()
        check("source_metadata_and_pdf_anchor", "document.querySelector('.source a').hash === '#page=1' && document.querySelector('.source-meta').textContent.includes('2026')")
        check("physical_page_links_preserved", "[...document.querySelectorAll('.source-excerpt a')].map(a => a.hash).join(',') === '#page=1,#page=2'")
        check("physical_page_excerpts_escaped", "document.querySelector('.source-excerpt').textContent.includes('Trang 2') && document.querySelector('.source-excerpt').textContent.includes('nguồn nhiều trang') && !document.querySelector('.source-excerpt img')")
        check("source_date_label_is_distinct_from_index_date", "document.querySelector('.source-meta').textContent.includes('Nguồn ghi ngày')")
        check("untrusted_answer_is_text", "!document.querySelector('.conversation img') && !window.__fixture_xss && document.querySelector('.answer p').textContent.includes('<img')")
        check("arithmetic_operators_are_literal", "document.querySelector('.answer p').textContent.includes('4 * 6 * 2 = 48')")
        check("inline_markdown_still_renders", "document.querySelector('.answer em')?.textContent === 'chữ nghiêng' && document.querySelector('.answer strong')?.textContent === 'chữ đậm' && document.querySelector('.answer code')?.textContent === '7 * 5'")
        click(".source summary")
        check("source_excerpt_expands", "document.querySelector('.source details').open")
        check("long_answer_360_no_horizontal_overflow", "document.documentElement.scrollWidth <= innerWidth")
        viewport(390, 844)
        browser.screenshot("mobile-answer-fixture.png")
        viewport(1440, 900)
        browser.screenshot("desktop-answer-fixture.png")

        browser.call("Browser.grantPermissions", {"origin": base, "permissions": ["clipboardReadWrite", "clipboardSanitizedWrite"]})
        click(".copy")
        browser.wait_for("document.querySelector('#service-status').textContent.includes('Đã sao chép')", 5, "copy")
        check("copy_contains_source", "navigator.clipboard.readText().then(text => text.includes('https://uet.vnu.edu.vn/#page=1'))")
        check("copy_includes_all_physical_pages", "navigator.clipboard.readText().then(text => text.includes('https://uet.vnu.edu.vn/#page=2'))")
        check("copy_preserves_arithmetic_operators", "navigator.clipboard.readText().then(text => text.includes('4 * 6 * 2 = 48'))")

        click("#new-chat")
        check("reset_clears_turns", "!document.querySelector('#welcome').hidden && document.querySelector('#conversation').childElementCount === 0")
        submit("Học phí năm 2027 — kiểm thử thiếu nguồn")
        settled()
        check("insufficient_evidence_is_visible", "!!document.querySelector('.answer.notice') && !document.querySelector('.source')")
        submit("Học phí 2025 và 2026 — kiểm thử làm rõ năm")
        settled()
        check("clarification_is_visible", "document.querySelector('#service-status').textContent.includes('Cần làm rõ')")

        for mode, expected in [("rate_limit", "hạn mức"), ("unavailable", "chưa khả dụng")]:
            fixture.mode = mode
            submit("Học phí — controlled transport fixture")
            settled()
            check(mode + "_displayed_as_error", f"document.querySelector('.answer:last-child').classList.contains('error') && document.querySelector('.answer:last-child').textContent.includes({json.dumps(expected)})")
        browser.screenshot("provider-error-fixture.png")
        for mode, expected, retry in [("overloaded", "qu\u00e1 t\u1ea3i", "37"),
                                      ("provider_timeout", "qu\u00e1 th\u1eddi gian ch\u1edd", None)]:
            fixture.mode = mode
            click("#new-chat")
            before = len([row for row in trace if row["method"] == "POST"])
            submit("H\u1ecdc ph\u00ed - controlled provider-feedback UI fixture")
            settled()
            check(mode + "_distinct_reason_visible",
                  f"document.querySelector('.answer:last-child').classList.contains('error') && document.querySelector('.answer:last-child').textContent.includes({json.dumps(expected)})")
            check(mode + "_http_503", "true" if trace[-1]["status"].startswith("503 ") else "false")
            check(mode + "_retry_after_preserved", "true" if trace[-1]["retry_after"] == retry else "false")
            if retry:
                check("overload_retry_delay_readable", "document.querySelector('.answer:last-child').textContent.includes('37 gi\u00e2y')")
                check("overload_initial_status_matches_retry_button",
                      r"(() => { const button = document.querySelector('.answer:last-child .retry'); return button.disabled && document.querySelector('#service-status').textContent.includes(button.textContent.match(/\d+/)[0] + ' giây'); })()")
            browser.screenshot(mode + "-desktop-fixture.png")
            viewport(390, 844)
            browser.evaluate("document.querySelector('#chat').scrollTop = document.querySelector('#chat').scrollHeight")
            check(mode + "_mobile_no_horizontal_overflow", "document.documentElement.scrollWidth <= innerWidth")
            check(mode + "_mobile_message_fully_visible", "(() => { const panel = document.querySelector('.answer:last-child').getBoundingClientRect(); const chat = document.querySelector('#chat').getBoundingClientRect(); return panel.top >= chat.top - 1 && panel.bottom <= chat.bottom + 1; })()")
            browser.screenshot(mode + "-mobile-fixture.png")
            # Hold the actual browser state long enough for owner review.
            time.sleep(6)
            if retry:
                browser.wait_for("document.querySelector('.answer:last-child .retry')?.disabled === false",
                                 int(retry) + 2, "overload_retry_expired")
                check("overload_expiry_updates_message_and_button",
                      "(() => { const turn = document.querySelector('.answer:last-child'); return turn.querySelector('p').textContent.includes('ngay bây giờ') && turn.querySelector('.retry').textContent === 'Thử lại' && document.querySelector('#service-status').textContent.includes('Đã hết thời gian chờ'); })()")
            after = len([row for row in trace if row["method"] == "POST"])
            check(mode + "_no_automatic_resend", "true" if after == before + 1 else "false")
            viewport(1440, 900)
        fixture.mode = "invalid_answer"
        submit("Học phí — controlled validation fixture")
        settled()
        check("validation_failure_is_not_provider_unavailability",
              "document.querySelector('.answer:last-child').classList.contains('error') && document.querySelector('.answer:last-child').textContent.includes('kiểm tra nguồn') && !document.querySelector('.answer:last-child').textContent.includes('chưa khả dụng')")
        check("validation_failure_is_http_502",
              "true" if trace[-1]["status"].startswith("502 ") else "false")
        browser.screenshot("validation-error-fixture.png")

        fixture.mode = "pending"
        submit("Học phí — controlled abort fixture")
        if not fixture.entered.wait(5):
            raise TimeoutError("fixture_not_pending")
        check("pending_disables_duplicate_send", "document.querySelector('#send').disabled && !document.querySelector('#stop').hidden")
        click("#stop")
        settled()
        check("abort_discloses_server_work", "document.querySelector('.answer:last-child').textContent.includes('vẫn đang xử lý')")
        fixture.release.set()
        click("#new-chat")
        check("reset_after_abort_restores_composer", "!document.querySelector('#send').disabled && document.querySelector('#stop').hidden && document.activeElement.id === 'question'")
        check("no_browser_exceptions", "true" if not browser.events else "false")
        receipt["status"] = "PASS"
    except BaseException as error:
        receipt.update(status="FAIL", error={"type": type(error).__name__, "message": str(error)})
        raise
    finally:
        fixture.release.set()
        try:
            if video:
                video.close()
        finally:
            if browser:
                receipt["browser_exceptions"] = browser.events
                browser.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=5)
            receipt["http_trace"] = trace
            receipt["ended_utc"] = datetime.now(timezone.utc).isoformat()
            (args.output / "results.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": receipt["status"], "checks": len(steps), "provider_attempts": 0}))


if __name__ == "__main__":
    main()
