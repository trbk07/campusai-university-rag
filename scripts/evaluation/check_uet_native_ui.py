"""Record a bounded fresh-question UET browser probe with real inference.

This is functional development evidence, not the 80/40 final benchmark. Each
question is reserved durably before browser submission, including failed turns.
No retries, question reuse, paid fallback, or fixture provider is supported.
"""

import argparse
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sqlite3
import threading
import time

from campusai.deployment.local_server import make_local_server
from scripts.operations.local import load_local_env
from scripts.operations.local_state import configure_cpu_budget
from scripts.operations.serve_uet import build_application
from scripts.release.browser_question_locks import check_new_questions, persist_attempt_locks
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal
from scripts.release.native_journal import question_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--preflight-only", action="store_true")
    args = parser.parse_args()
    root = Path.cwd().resolve()
    case = json.loads(args.case.read_text(encoding="utf-8"))
    turns = case["turns"]
    if (case["kind"] != "functional_development_smoke_not_final_benchmark"
            or not 1 <= len(turns) <= 4 or any(set(t) != {"question", "reset"}
            or not isinstance(t["question"], str) or not 1 <= len(t["question"]) <= 1500
            or type(t["reset"]) is not bool for t in turns)):
        raise ValueError("bounded_functional_probe_required")
    out = args.output.resolve()
    journal_path = args.journal.resolve()
    if (not out.is_relative_to(root) or not journal_path.is_relative_to(root / "evaluation")
            or journal_path.name != "attempts.sqlite3"):
        raise ValueError("workspace_artifact_and_retained_journal_required")
    locks = check_new_questions(root, [t["question"] for t in turns])
    if args.preflight_only:
        print(json.dumps({"unasked_turns": len(turns),
                          "journals_checked": len(locks["retained_journals_sha256"])}))
        return
    out.mkdir(parents=True, exist_ok=False)
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    journal = sqlite3.connect(journal_path, isolation_level=None)
    journal.execute("PRAGMA synchronous=FULL")
    journal.execute("CREATE TABLE attempts(digest TEXT PRIMARY KEY,turn INTEGER,status TEXT,request TEXT,response TEXT)")
    receipt = {"kind": case["kind"], "independent_accuracy_score": False,
               "started_utc": datetime.now(timezone.utc).isoformat(),
               "expected_turns": len(turns), "lock_preflight": locks, "responses": [],
               "model": "gemini-3.5-flash-lite", "provider": "gemini",
               "video_review": "pending", "real_encoder_and_provider": True,
               "runtime_sha256": {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
                   for p in [*root.glob("src/campusai/rag/uet*.py"),
                             root / "src/campusai/uet_web.py", root / "src/campusai/rag/context.py",
                             root / "src/campusai/retrieval/uet.py", root / "configs/free_llm.yaml",
                             root / "src/campusai/ui/scripts/admissions.js",
                             args.index.resolve() / "dense.json", args.index.resolve() / "bm25.json"]}}
    app = close = server = browser = video = None
    pending, trace = {}, []
    guard = threading.Lock()
    thread = None

    def save():
        (out / "results.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    try:
        load_local_env(root / ".env", os.environ)
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        configure_cpu_budget(os.environ)
        print("Loading verified index and pinned BGE-M3; existing provider/quota profile unchanged.", flush=True)
        app, close = build_application(args.index.resolve())

        def observed(environ, start_response):
            status_holder = []

            def start(status, headers, exc_info=None):
                status_holder.append(int(status.split()[0]))
                trace.append({"method": environ["REQUEST_METHOD"], "path": environ["PATH_INFO"],
                              "status": status, "utc": datetime.now(timezone.utc).isoformat()})
                return start_response(status, headers, exc_info)

            if (environ["REQUEST_METHOD"], environ["PATH_INFO"]) != ("POST", "/api/query"):
                return app(environ, start)
            raw = environ["wsgi.input"].read(int(environ.get("CONTENT_LENGTH") or 0))
            body = json.loads(raw)
            digest = question_digest(body["question"])
            environ["wsgi.input"] = io.BytesIO(raw)
            with guard:
                if pending.get("digest") != digest or pending.get("sent"):
                    start("409 Conflict", [("Content-Type", "application/json")])
                    return [b'{"error":"unreserved_or_repeated_question"}']
                pending["sent"] = True
            started = time.perf_counter()
            response = b"".join(app(environ, start))
            record = {"question_digest": digest, "request": body, "http_status": status_holder[0],
                      "response": json.loads(response), "elapsed_seconds": time.perf_counter() - started}
            with guard:
                receipt["responses"].append(record)
                save()
            return [response]

        server = make_local_server("127.0.0.1", 0, observed)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = HeadlessLocal(args.browser, out)
        video = BrowserVideo(out, fps=10)
        browser.call("Page.navigate", {"url": f"http://127.0.0.1:{server.server_port}/"})
        browser.wait_for("document.querySelector('#year')?.options.length > 1", 15, "real readiness")
        time.sleep(5)
        browser.screenshot("welcome.png")
        for number, turn in enumerate(turns, 1):
            for path, digest in receipt["runtime_sha256"].items():
                if sha256((root / path).read_bytes()).hexdigest() != digest:
                    raise ValueError("candidate_changed_before_request")
            if turn["reset"]:
                browser.evaluate("document.querySelector('#new-chat').click()")
            digest = question_digest(turn["question"])
            journal.execute("INSERT INTO attempts VALUES(?,?,?,?,NULL)",
                            (digest, number, "reserved", json.dumps(turn, ensure_ascii=False)))
            with guard:
                pending.update(digest=digest, sent=False)
            browser.evaluate("document.querySelector('#question').value=" + json.dumps(turn["question"]))
            time.sleep(3)
            browser.evaluate("document.querySelector('#send').click()")
            browser.wait_for("document.querySelector('#stop').hidden", 85, "actual inference")
            with guard:
                record = next((r for r in receipt["responses"] if r["question_digest"] == digest), None)
            if record is None:
                raise RuntimeError("native_request_unfinished_or_transport_failed")
            journal.execute("UPDATE attempts SET status=?,request=?,response=? WHERE digest=?",
                            ("completed" if record["http_status"] == 200 else "failed",
                             json.dumps(record["request"], ensure_ascii=False),
                             json.dumps(record, ensure_ascii=False), digest))
            browser.screenshot(f"turn-{number}-answer.png")
            time.sleep(12)
            if record["response"].get("citations"):
                browser.evaluate("[...document.querySelectorAll('.answer')].at(-1).querySelector('.source summary').click()")
                browser.screenshot(f"turn-{number}-source.png")
                time.sleep(8)
            print("Recorded native turn", number, "HTTP", record["http_status"],
                  record["response"].get("status", record["response"].get("error")), flush=True)
            if record["http_status"] != 200:
                receipt["status"] = "STOPPED_SERVICE_ERROR"
                break
        else:
            receipt["status"] = "COLLECTED_NOT_SCORED"
    except BaseException as error:
        receipt.update(status="FAILED", failure_type=type(error).__name__)
        raise
    finally:
        try:
            if video:
                video.close()
        finally:
            if browser:
                receipt["browser_exceptions"] = browser.events
                browser.close()
            if server:
                server.shutdown()
                server.server_close()
            if thread:
                thread.join(timeout=5)
            if close:
                close()
            receipt["http_trace"] = trace
            receipt["ended_utc"] = datetime.now(timezone.utc).isoformat()
            save()
            journal.close()
            persist_attempt_locks(root, journal_path, case_id=args.case.stem)
    print(json.dumps({"status": receipt["status"], "collected": len(receipt["responses"])}))


if __name__ == "__main__":
    main()
