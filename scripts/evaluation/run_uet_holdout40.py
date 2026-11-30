"""Freeze T7.1 manifest and run held-out40 once cleanly on the frozen Lite candidate."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import sqlite3
import threading
import time
from unittest.mock import patch

from campusai.deployment.local_server import make_local_server
from scripts.evaluation.assemble_bank import read_rows
from scripts.evaluation.collect_browser_bank import validate_questions
from scripts.evaluation.check_uet_native_ui import stop_for_service_error
from scripts.evaluation.uet_native_observation import observed_request, observe_pipeline, provider_preflight
from scripts.operations import serve_uet
from scripts.operations.local import load_local_env
from scripts.operations.local_state import configure_cpu_budget
from scripts.release.browser_question_locks import check_new_questions, persist_attempt_locks
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal
from scripts.release.native_journal import question_digest

DOCKER_IMAGE_DIGEST_PIN = "sha256:ed1bc98731e9020440c0b06e31bc08ecc666b5e43ed693e0504e9c8f4861d62f"
DOCKERFILE_LITE_EXPECTED_SHA256 = None


def _file_sha256(path: Path) -> str:
    return sha256(path.read_bytes()).hexdigest()


def _tree_sha256(paths: list[Path], root: Path) -> tuple[str, dict[str, str]]:
    mapping = {p.relative_to(root).as_posix(): _file_sha256(p) for p in sorted(paths)}
    combined = sha256(json.dumps(mapping, sort_keys=True).encode("utf-8")).hexdigest()
    return combined, mapping


def build_frozen_manifest(root: Path, index_dir: Path, git_sha: str) -> dict:
    """Build T7.1 frozen_manifest.json without inspecting held-out question text or gold."""
    import yaml

    free_llm = yaml.safe_load((root / "configs/free_llm.yaml").read_text(encoding="utf-8"))["llm"]
    lite_cfg = yaml.safe_load((root / "configs/uet_lite_bm25.yaml").read_text(encoding="utf-8"))
    bank_commit = json.loads((root / "benchmarks/uet/bank_commitment.json").read_text(encoding="utf-8"))
    release_man = json.loads((root / "releases/uet/reviewed-index-20261129.manifest.json").read_text(encoding="utf-8"))

    for name in ("bm25.json", "sources.json"):
        assert _file_sha256(index_dir / name) == bank_commit["index_files_sha256"][name], f"index mismatch: {name}"

    prompt_hash, prompt_files = _tree_sha256(
        [root / "src/campusai/rag/uet_answer.py", root / "src/campusai/rag/uet_grounded.py"],
        root,
    )
    guard_hash, guard_files = _tree_sha256(
        [root / "src/campusai/rag/uet_grounded.py", root / "src/campusai/rag/uet_evidence.py"],
        root,
    )
    runtime_cfg_hash, runtime_cfg_files = _tree_sha256(
        [
            root / "configs/free_llm.yaml",
            root / "configs/uet_lite_bm25.yaml",
            root / "Dockerfile.lite",
            root / "render.yaml",
            root / "vercel.json",
        ],
        root,
    )
    rubric_hash, rubric_files = _tree_sha256(
        [
            root / "scripts/evaluation/score_uet_ablation.py",
            root / "scripts/evaluation/score_uet_recovery.py",
            root / "plan.md",
        ],
        root,
    )
    serving_hash, serving_files = _tree_sha256(
        [
            *root.glob("src/campusai/**/*.py"),
            *root.glob("src/campusai/ui/**/*.*"),
            root / "scripts/operations/serve_uet.py",
            root / "scripts/operations/uet_lite.py",
            root / "scripts/operations/serve_uet_public.py",
            root / "scripts/operations/uet_public.py",
        ],
        root,
    )

    return {
        "kind": "uet_t7_frozen_candidate_manifest",
        "frozen_utc": datetime.now(timezone.utc).isoformat(),
        "base_code_git_sha": git_sha,
        "pre_heldout_tag": "uet-pre-heldout",
        "uv_lock_sha256": _file_sha256(root / "uv.lock"),
        "deployment_profile": lite_cfg["deployment_profile"],
        "corpus_id": lite_cfg["corpus_id"],
        "corpus_hash": bank_commit["corpus_hash"],
        "index_hash": {
            "archive_sha256": release_man["archive_sha256"],
            "bm25_sha256": bank_commit["index_files_sha256"]["bm25.json"],
            "sources_sha256": bank_commit["index_files_sha256"]["sources.json"],
        },
        "model_profile": "configs/free_llm.yaml",
        "model_options": {
            "provider": free_llm["provider"],
            "model": free_llm["model"],
            "max_retries": free_llm["max_retries"],
            "requests_per_minute": free_llm["requests_per_minute"],
            "json_mode": free_llm["json_mode"],
            "generation_config": free_llm["generation_config"],
            "quota": free_llm["quota"],
        },
        "generation_mode": "natural_grounded",
        "prompt_hash": prompt_hash,
        "prompt_files_sha256": prompt_files,
        "guard_version": guard_hash,
        "guard_files_sha256": guard_files,
        "runtime_config_hash": runtime_cfg_hash,
        "runtime_config_files_sha256": runtime_cfg_files,
        "serving_code_hash": serving_hash,
        "serving_files_sha256": serving_files,
        "docker_image_digest": DOCKER_IMAGE_DIGEST_PIN,
        "docker_lite_runtime_run_id": 46355348459,
        "rubric_hash": rubric_hash,
        "rubric_files_sha256": rubric_files,
        "bank_commitment_sha256": _file_sha256(root / "benchmarks/uet/bank_commitment.json"),
        "holdout_questions_sha256": bank_commit["files_sha256"]["holdout.questions.jsonl"],
        "holdout_gold_sha256": bank_commit["files_sha256"]["holdout.gold.jsonl"],
        "live_staging_parity": {
            "render_service_id": "srv-dc6in35g1s2s73cn58tg",
            "render_url": "https://campusai-uet-admissions-api.onrender.com",
            "vercel_url": "https://uet-admissions.vercel.app",
            "upstash_endpoint": "https://hardy-teal-229374.upstash.io",
            "h3_receipt": "docs/evidence/uet-staging-security/h3-live-receipt.json",
        },
    }


def segment_holdout_turns(questions_path: Path, segment_size: int = 10) -> list[list[dict]]:
    """Load holdout.questions.jsonl and group into bounded segments without splitting follow-up conversations."""
    rows = read_rows(questions_path)
    if len(rows) != 40:
        raise ValueError(f"expected 40 holdout turns, got {len(rows)}")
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
    assert sum(len(s) for s in segments) == 40
    return segments


def run_segment(
    root: Path,
    manifest: dict,
    turns: list[dict],
    prior_count: int,
    *,
    segment_idx: int,
    index_dir: Path,
    browser_exe: Path,
    out_dir: Path,
    journal_path: Path,
) -> dict:
    """Execute one contiguous segment of held-out40 in isolated HeadlessLocal Chrome."""
    # Verify frozen serving candidate invariance before launching
    for rel, expected in manifest["serving_files_sha256"].items():
        if _file_sha256(root / rel) != expected:
            raise ValueError(f"frozen_serving_file_changed: {rel}")

    if out_dir.exists() or journal_path.exists():
        raise ValueError(f"holdout_output_already_exists: {out_dir}")
    out_dir.mkdir(parents=True, exist_ok=False)
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    journal = sqlite3.connect(journal_path, isolation_level=None)
    journal.execute("PRAGMA synchronous=FULL")
    journal.execute("CREATE TABLE attempts(digest TEXT PRIMARY KEY,turn INTEGER,status TEXT,request TEXT,response TEXT)")

    locks = check_new_questions(root, [t["question"] for t in turns])
    receipt = {
        "kind": "uet_held_out40_segment",
        "segment": segment_idx,
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "expected_turns": len(turns),
        "prior_turns": prior_count,
        "deployment_profile": manifest["deployment_profile"],
        "generation_mode": manifest["generation_mode"],
        "frozen_manifest_sha256": _file_sha256(root / "benchmarks/uet/results/final/frozen_manifest.json"),
        "lock_preflight": locks,
        "responses": [],
    }
    pending, trace = {}, []
    guard = threading.Lock()
    observation = ExitStack()
    app = close = server = browser = video = None
    thread = None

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
        video = BrowserVideo(out_dir, fps=10)
        browser.call("Page.navigate", {"url": f"http://127.0.0.1:{server.server_port}/"})
        browser.wait_for("document.querySelector('#year')?.options.length > 1", 15, "real readiness")
        deadline = time.monotonic() + 20
        while not video.frames:
            if video.error or time.monotonic() > deadline:
                raise RuntimeError("video_not_ready_before_questions")
            time.sleep(0.2)
        time.sleep(2)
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
            time.sleep(1.5)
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
            # Respect 15 RPM Free Tier pacing conservatively (>= 10s between requests).
            time.sleep(10)
            if record["response"].get("citations"):
                browser.evaluate("[...document.querySelectorAll('.answer')].at(-1).querySelector('.source summary').click()")
                browser.screenshot(f"turn-{number:02d}-source.png")
                time.sleep(2)
            print(
                f"Holdout turn {number:02d}/40 ({turn['id']}) HTTP {record['http_status']} -> "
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
            persist_attempt_locks(root, journal_path, case_id=f"holdout40-seg{segment_idx}")
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--freeze-only", action="store_true")
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--start-segment", type=int, default=1)
    parser.add_argument("--index", type=Path, default=Path("data/uet/index-release-reviewed-final-20261129"))
    parser.add_argument("--browser", type=Path, default=Path("C:/Program Files/Google/Chrome/Application/chrome.exe"))
    args = parser.parse_args()

    root = Path.cwd().resolve()
    import subprocess
    git_sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    manifest_path = root / "benchmarks/uet/results/final/frozen_manifest.json"

    if args.freeze_only:
        manifest = build_frozen_manifest(root, root / args.index, git_sha)
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "FROZEN", "manifest": str(manifest_path.relative_to(root)), "git_sha": git_sha}))
        return

    if not args.run:
        parser.error("Specify --freeze-only or --run")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    # Enforce Convergence Gate + pre-heldout git tag before opening holdout.questions.jsonl
    ledger = json.loads((root / "benchmarks/uet/recovery/ledger.json").read_text(encoding="utf-8"))
    if ledger["readiness_r"]["status"] != "PASS_6_OF_6" or ledger["stream_b_live_staging_h1_h3"]["status"] != "PASS":
        raise ValueError("convergence_gate_not_met")
    tag_sha = subprocess.check_output(["git", "rev-parse", "uet-pre-heldout"], cwd=root, text=True).strip()
    if tag_sha != git_sha:
        raise ValueError("uet_pre_heldout_tag_must_match_head")
    base_sha = manifest["base_code_git_sha"]
    diff_code = subprocess.check_output(
        ["git", "diff", "--name-only", base_sha, tag_sha], cwd=root, text=True
    ).splitlines()
    if any(name != "benchmarks/uet/results/final/frozen_manifest.json" for name in diff_code):
        raise ValueError(f"unexpected_changes_between_base_and_tag: {diff_code}")

    segments = segment_holdout_turns(root / "benchmarks/uet/holdout.questions.jsonl", segment_size=10)
    all_turns = [t for seg in segments for t in seg]
    if args.start_segment == 1:
        check_new_questions(root, [t["question"] for t in all_turns])

    prior = sum(len(segments[i]) for i in range(args.start_segment - 1))
    summary = []
    for idx in range(args.start_segment, len(segments) + 1):
        seg_turns = segments[idx - 1]
        out_dir = root / f".local_artifacts/uet-holdout40-20261130-seg{idx}"
        journal_path = root / f"evaluation/uet-holdout40-20261130-seg{idx}/attempts.sqlite3"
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
    print(json.dumps({"status": "HELDOUT40_COLLECTED_NOT_SCORED", "segments": summary}, indent=2))


if __name__ == "__main__":
    main()
