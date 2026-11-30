"""Freeze and execute the owner-authorized 40-turn independent post-T7 evaluation set."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import io
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import threading
import time
from unittest.mock import patch

from campusai.deployment.local_server import make_local_server
from scripts.evaluation.assemble_bank import read_rows
from scripts.evaluation.collect_browser_bank import validate_questions
from scripts.evaluation.check_uet_native_ui import stop_for_service_error
from scripts.evaluation.run_uet_holdout40 import _file_sha256, build_frozen_manifest, segment_holdout_turns
from scripts.evaluation.uet_native_observation import observed_request, observe_pipeline, provider_preflight
from scripts.operations import serve_uet
from scripts.operations.local import load_local_env
from scripts.operations.local_state import configure_cpu_budget
from scripts.release.browser_question_locks import check_new_questions, persist_attempt_locks
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal
from scripts.release.native_journal import question_digest


def run_segment(
    root: Path,
    manifest: dict,
    turns: list[dict],
    prior_count: int,
    *,
    segment_idx: int | str,
    index_dir: Path,
    browser_exe: Path,
    out_dir: Path,
    journal_path: Path,
    manifest_path: Path | None = None,
    case_prefix: str = "post-t7",
) -> dict:
    """Execute one contiguous segment in isolated HeadlessLocal Chrome without duplicate questions."""
    for rel, expected in manifest["serving_files_sha256"].items():
        if _file_sha256(root / rel) != expected:
            raise ValueError(f"frozen_serving_file_changed: {rel}")
    if out_dir.exists() or journal_path.exists():
        raise ValueError(f"output_already_exists: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=False)
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    journal = sqlite3.connect(journal_path, isolation_level=None)
    journal.execute("PRAGMA synchronous=FULL")
    journal.execute("CREATE TABLE attempts(digest TEXT PRIMARY KEY,turn INTEGER,status TEXT,request TEXT,response TEXT)")

    locks = check_new_questions(root, [t["question"] for t in turns])
    mpath = manifest_path or (root / "benchmarks/uet/results/post_t7_independent/frozen_manifest.json")
    receipt = {
        "kind": "uet_post_t7_independent_segment",
        "segment": segment_idx,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "expected_turns": len(turns),
        "prior_turns": prior_count,
        "deployment_profile": manifest["deployment_profile"],
        "generation_mode": manifest["generation_mode"],
        "frozen_manifest_sha256": _file_sha256(mpath),
        "lock_preflight": locks,
        "responses": [],
    }
    pending, trace = {}, []
    guard = threading.Lock()
    observation = ExitStack()
    close = server = browser = video = thread = None

    def save():
        (out_dir / "results.json").write_text(
            json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    try:
        load_local_env(root / ".env", os.environ)
        os.environ["CAMPUSAI_MULTI_PROVIDER"] = "false"
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["CAMPUSAI_UET_RETRIEVAL_PROFILE"] = manifest["deployment_profile"]
        os.environ["CAMPUSAI_UET_GENERATION_MODE"] = manifest["generation_mode"]
        configure_cpu_budget(os.environ)

        real_factory = serve_uet.create_llm

        def checked_factory(*a, **kw):
            llm = real_factory(*a, **kw)
            receipt["provider_preflight"] = provider_preflight(llm)
            save()
            return llm

        observation.enter_context(patch.object(serve_uet, "create_llm", checked_factory))
        observation.enter_context(observe_pipeline())
        app, close = serve_uet.build_application(index_dir.resolve())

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
            with observed_request() as pipeline:
                response = b"".join(app(environ, start))
            record = {
                "question_digest": digest,
                "request": body,
                "http_status": status_holder[0],
                "response": json.loads(response),
                "pipeline": pipeline,
                "elapsed_seconds": time.perf_counter() - started,
            }
            with guard:
                receipt["responses"].append(record)
                save()
            return [response]

        server = make_local_server("127.0.0.1", 0, observed)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = HeadlessLocal(browser_exe, out_dir)
        browser.call("Page.navigate", {"url": f"http://127.0.0.1:{server.server_port}/"})
        browser.wait_for("document.querySelector('#year')?.options.length > 1", 15, "real readiness")
        time.sleep(1.5)
        video = BrowserVideo(out_dir, fps=10)
        deadline = time.monotonic() + 20
        while not video.frames:
            if video.error or time.monotonic() > deadline:
                raise RuntimeError("video_not_ready_before_questions")
            time.sleep(0.2)
        time.sleep(1.5)
        browser.screenshot("welcome.png")

        for offset, turn in enumerate(turns, start=1):
            number = prior_count + offset
            if turn["reset"]:
                browser.evaluate("document.querySelector('#new-chat').click()")
            digest = question_digest(turn["question"])
            journal.execute(
                "INSERT INTO attempts VALUES(?,?,?,?,NULL)",
                (digest, number, "reserved", json.dumps(turn, ensure_ascii=False)),
            )
            with guard:
                pending.update(digest=digest, sent=False)
            browser.evaluate("document.querySelector('#question').value=" + json.dumps(turn["question"]))
            time.sleep(1.0)
            browser.evaluate("document.querySelector('#send').click()")
            browser.wait_for("document.querySelector('#stop').hidden", 90, "actual inference")
            with guard:
                record = next((r for r in receipt["responses"] if r["question_digest"] == digest), None)
            if record is None:
                raise RuntimeError("native_request_unfinished_or_transport_failed")
            record["case_id"] = turn["id"]
            journal.execute(
                "UPDATE attempts SET status=?,request=?,response=? WHERE digest=?",
                (
                    "completed" if record["http_status"] == 200 else "failed",
                    json.dumps(record["request"], ensure_ascii=False),
                    json.dumps(record, ensure_ascii=False),
                    digest,
                ),
            )
            browser.screenshot(f"turn-{number:02d}-answer.png")
            time.sleep(10)
            if record["response"].get("citations"):
                browser.evaluate("[...document.querySelectorAll('.answer')].at(-1).querySelector('.source summary').click()")
                browser.screenshot(f"turn-{number:02d}-source.png")
                time.sleep(2)
            print(
                f"Post-T7 turn {number:02d}/40 ({turn['id']}) HTTP {record['http_status']} -> "
                f"{record['response'].get('status', record['response'].get('error'))}",
                flush=True,
            )
            if stop_for_service_error(record):
                receipt["status"] = "STOPPED_SERVICE_ERROR"
                break
        else:
            receipt["status"] = "COLLECTED_NOT_SCORED"
    except BaseException as error:
        receipt.update(status="FAILED", failure_type=type(error).__name__, failure_detail=str(error))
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
            observation.close()
            receipt["http_trace"] = trace
            receipt["ended_utc"] = datetime.now(timezone.utc).isoformat()
            save()
            journal.close()
            persist_attempt_locks(root, journal_path, case_id=f"{case_prefix}-seg{segment_idx}")
    return receipt


def _segment_turns(questions_path: Path, segment_size: int) -> list[list[dict]]:
    rows = read_rows(questions_path)
    validate_questions(rows, rows[0]["selected_sources"])
    convs: list[list[dict]] = []
    cur_id = None
    for row in rows:
        item = {**row, "reset": row["turn"] == 1}
        if row["conversation_id"] != cur_id:
            convs.append([item])
            cur_id = row["conversation_id"]
        else:
            convs[-1].append(item)
    segments: list[list[dict]] = []
    buf: list[dict] = []
    for conv in convs:
        if buf and len(buf) + len(conv) > segment_size:
            segments.append(buf)
            buf = []
        buf.extend(conv)
    if buf:
        segments.append(buf)
    return segments


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--start-segment", type=int, default=1)
    parser.add_argument("--questions", type=Path, default=Path("benchmarks/uet/post_t7_independent/questions.jsonl"))
    parser.add_argument("--gold", type=Path, default=Path("benchmarks/uet/post_t7_independent/gold.jsonl"))
    parser.add_argument("--manifest", type=Path, default=Path("benchmarks/uet/results/post_t7_independent/frozen_manifest.json"))
    parser.add_argument("--prefix", default="uet-post-t7-20261130")
    parser.add_argument("--segment-size", type=int, default=10)
    parser.add_argument("--tag", default="uet-post-t7-eval")
    parser.add_argument("--index", type=Path, default=Path("data/uet/index-release-reviewed-final-20261129"))
    parser.add_argument("--browser", type=Path, default=Path("C:/Program Files/Google/Chrome/Application/chrome.exe"))
    args = parser.parse_args()

    root = Path.cwd().resolve()
    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    manifest_path = args.manifest if args.manifest.is_absolute() else root / args.manifest
    q_path = args.questions if args.questions.is_absolute() else root / args.questions
    g_path = args.gold if args.gold.is_absolute() else root / args.gold

    if args.freeze_only:
        manifest = build_frozen_manifest(root, root / args.index, git_sha)
        manifest["kind"] = "uet_post_t7_frozen_candidate_manifest"
        manifest["pre_heldout_tag"] = args.tag
        manifest["questions_sha256"] = _file_sha256(q_path)
        manifest["gold_sha256"] = _file_sha256(g_path)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "FROZEN", "manifest": str(manifest_path.relative_to(root)), "git_sha": git_sha}))
        return

    if not args.run:
        parser.error("Specify --freeze-only or --run")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    segments = _segment_turns(q_path, segment_size=args.segment_size)
    all_turns = [t for seg in segments for t in seg]
    if args.start_segment == 1:
        check_new_questions(root, [t["question"] for t in all_turns])

    prior = sum(len(segments[i]) for i in range(args.start_segment - 1))
    summary = []
    for idx in range(args.start_segment, len(segments) + 1):
        if idx > args.start_segment:
            time.sleep(3)
        seg_turns = segments[idx - 1]
        out_dir = root / f".local_artifacts/{args.prefix}-seg{idx}"
        journal_path = root / f"evaluation/{args.prefix}-seg{idx}/attempts.sqlite3"
        rec = run_segment(
            root,
            manifest,
            seg_turns,
            prior,
            segment_idx=idx,
            index_dir=root / args.index,
            browser_exe=args.browser,
            out_dir=out_dir,
            journal_path=journal_path,
            manifest_path=manifest_path,
            case_prefix=args.prefix,
        )
        prior += len(seg_turns)
        summary.append({
            "segment": idx,
            "status": rec["status"],
            "collected": len(rec["responses"]),
            "provider_calls": sum(len(r.get("pipeline", {}).get("provider_attempts", [])) for r in rec["responses"]),
        })
        if rec["status"] != "COLLECTED_NOT_SCORED":
            print(json.dumps({"status": "STOPPED", "segments": summary}, indent=2))
            raise SystemExit(2)
    print(json.dumps({"status": "POST_T7_COLLECTED_NOT_SCORED", "segments": summary}, indent=2))


if __name__ == "__main__":
    main()
