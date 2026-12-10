"""Record a bounded fresh-question UET browser probe with real inference.

This collects functional probes or frozen development cohorts, never final test. Each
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
from contextlib import ExitStack

from campusai.deployment.local_server import make_local_server
from scripts.operations.local import load_local_env
from scripts.operations.local_state import configure_cpu_budget
from scripts.operations.serve_uet import build_application
from scripts.release.browser_question_locks import check_new_questions, persist_attempt_locks
from scripts.release.browser_video import BrowserVideo
from scripts.release.headless_local import HeadlessLocal
from scripts.release.native_journal import question_digest
from scripts.evaluation.uet_native_observation import observed_request, observe_pipeline, provider_preflight
from scripts.operations import serve_uet
from scripts.operations.uet_lite import load_lite_index


def load_cohort(root, cohort):
    from scripts.evaluation.assemble_bank import read_rows
    from scripts.evaluation.collect_browser_bank import validate_questions

    bank = root / 'benchmarks/uet'
    commitment = json.loads((bank / 'bank_commitment.json').read_text(encoding='utf-8'))
    for name, digest in commitment['files_sha256'].items():
        if sha256((bank / name).read_bytes()).hexdigest() != digest:
            raise ValueError('frozen_bank_changed')
    cohorts = json.loads((bank / 'native_cohorts.json').read_text(encoding='utf-8'))
    questions = {q['id']: q for q in read_rows(bank / 'development.questions.jsonl')}
    selected = [questions[identity] for identity in cohorts[cohort]]
    validate_questions(selected, selected[0]['selected_sources'])
    return {'kind': 'frozen_native_development_cohort', 'cohort': cohort,
            'bank_commitment_sha256': sha256((bank / 'bank_commitment.json').read_bytes()).hexdigest(),
            'turns': [{**q, 'reset': q['turn'] == 1} for q in selected]}


def remaining_cohort(root, case, result_path, journal_path):
    """Continue only the unsent suffix of the same production candidate."""
    previous = json.loads(result_path.read_text(encoding='utf-8'))
    if (previous.get('cohort') != case['cohort'] or previous.get('case_turns') != case['turns']
            or previous.get('bank_commitment_sha256') != case['bank_commitment_sha256']):
        raise ValueError('resume_cohort_changed')
    if previous.get('status') not in {'STOPPED_SERVICE_ERROR', 'FAILED'}:
        raise ValueError('resume_requires_incomplete_collection')
    # A harness continuation option may change; all serving source/config/index
    # and the observation wrappers themselves must remain byte-identical.
    collector_path = 'scripts/evaluation/check_uet_native_ui.py'
    for path, digest in previous['runtime_sha256'].items():
        if Path(path).as_posix() != collector_path and sha256((root / path).read_bytes()).hexdigest() != digest:
            raise ValueError('resume_production_candidate_changed')
    with sqlite3.connect(journal_path.resolve().as_uri() + '?mode=ro', uri=True) as db:
        attempts = db.execute('SELECT digest,turn FROM attempts ORDER BY turn').fetchall()
    prior = previous.get('prior_attempted_digests', [])
    if [turn for _, turn in attempts] != list(range(len(prior) + 1, len(prior) + len(attempts) + 1)):
        raise ValueError('resume_journal_sequence_invalid')
    digests = prior + [digest for digest, _ in attempts]
    if (not digests or digests != [question_digest(t['question']) for t in case['turns'][:len(digests)]]
            or len(digests) >= len(case['turns'])):
        raise ValueError('resume_journal_does_not_match_cohort_prefix')
    remaining = case['turns'][len(digests):]
    if not remaining[0]['reset']:
        raise ValueError('resume_cannot_reconstruct_interrupted_conversation')
    return remaining, digests, {
        'results_path': str(result_path.resolve().relative_to(root)),
        'results_sha256': sha256(result_path.read_bytes()).hexdigest(),
        'journal_path': str(journal_path.resolve().relative_to(root)),
        'journal_sha256': sha256(journal_path.read_bytes()).hexdigest(),
        'production_candidate_unchanged': True,
        'previous_collector_sha256': next(d for p, d in previous['runtime_sha256'].items()
                                          if Path(p).as_posix() == collector_path),
        'previous_lineage': previous.get('continuation'),
    }


def stop_for_service_error(record):
    """A saved validation failure consumes a turn but does not imply outage.

    Keep its non-PASS HTTP response. Only continue when the actual provider
    succeeded and the request failed specifically in the observed validator.
    """
    pipeline = record['pipeline']
    if pipeline.get('provider_accounting_complete') is False:
        return True
    if (record.get('response', {}).get('degraded_reason') in {
            'provider_rate_limited', 'provider_authentication_failed'} or any(
                attempt.get('error_type') in {'LLMRateLimitError', 'LLMAuthenticationError'}
                for attempt in pipeline['provider_attempts'])):
        return True
    validation_failure = (
        pipeline.get('validation', {}).get('error_type') == 'LLMResponseError'
        and 'result' in pipeline.get('generation', {})
        and pipeline['provider_attempts']
        and all('error_type' not in attempt for attempt in pipeline['provider_attempts']))
    return record['http_status'] != 200 and not validation_failure


def bind_runtime_index(root, index, profile, manifest_override=None):
    """Hash the index files used by the selected serving profile before collection."""
    index = index.resolve()
    files = [index / 'bm25.json', index / 'sources.json']
    manifest = None
    if profile == 'uet-lite-bm25':
        manifest_path = (Path(manifest_override) if manifest_override else root / 'configs/uet_lite_bm25.yaml').resolve()
        files.append(manifest_path)
        _, manifest = load_lite_index(index, config=manifest_path)
    elif profile == 'hybrid-bge-m3':
        files.append(index / 'dense.json')
    else:
        raise ValueError('unknown_uet_retrieval_profile')
    return {str(path.relative_to(root)): sha256(path.read_bytes()).hexdigest() for path in files}, manifest


def browser_history_matches(body, prior_questions):
    """The browser can trim a prefix, but must not borrow a different session."""
    history = body.get("history")
    if not isinstance(history, list) or any(
        not isinstance(message, dict) or message.get("role") not in {"user", "assistant"}
        or not isinstance(message.get("content"), str) for message in history
    ):
        return False
    if not prior_questions:
        return not history and not body.get("last_turn_meta")
    users = [message.get("content") for message in history if message.get("role") == "user"]
    return bool(users) and users == prior_questions[-len(users):]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--case", type=Path)
    source.add_argument("--cohort", choices=['baseline20', 'development_check40', 'buffer_max20'])
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--browser", type=Path, required=True)
    parser.add_argument("--existing-browser-profile", type=Path,
                        help="Attach to a dedicated Chrome already launched with unchanged security flags")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument('--lock-root', type=Path,
                        help='Canonical checkout containing question locks for a functional probe')
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument('--resume-from', type=Path)
    parser.add_argument('--resume-journal', type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    lock_root = args.lock_root.resolve() if args.lock_root else root
    if lock_root != root and args.cohort:
        raise ValueError('frozen_development_cohort_requires_its_original_lock_root')
    load_local_env(root / '.env', os.environ)
    profile = os.environ.get('CAMPUSAI_UET_RETRIEVAL_PROFILE', 'hybrid-bge-m3')
    if bool(args.resume_from) != bool(args.resume_journal) or args.resume_from and not args.cohort:
        raise ValueError('resume_requires_frozen_cohort_results_and_journal')
    case = load_cohort(root, args.cohort) if args.cohort else json.loads(args.case.read_text(encoding="utf-8"))
    turns = case["turns"]
    prior, continuation = [], None
    if args.resume_from:
        turns, prior, continuation = remaining_cohort(root, case, args.resume_from, args.resume_journal)
    if args.cohort:
        commitment = json.loads((root / 'benchmarks/uet/bank_commitment.json').read_text(encoding='utf-8'))
        for name, digest in commitment['index_files_sha256'].items():
            if sha256((args.index / name).read_bytes()).hexdigest() != digest:
                raise ValueError('cohort_index_commitment_mismatch')
    if not args.cohort and (case["kind"] != "functional_development_smoke_not_final_benchmark"
            or not 1 <= len(turns) <= 4 or any(set(t) != {"question", "reset"}
            or not isinstance(t["question"], str) or not 1 <= len(t["question"]) <= 1500
            or type(t["reset"]) is not bool for t in turns)):
        raise ValueError("bounded_functional_probe_required")
    out = args.output.resolve()
    journal_path = args.journal.resolve()
    if (not out.is_relative_to(root) or not journal_path.is_relative_to(lock_root / "evaluation")
            or journal_path.name != "attempts.sqlite3"):
        raise ValueError("workspace_artifact_and_retained_journal_required")
    index_hashes, lite_manifest = bind_runtime_index(root, args.index, profile, os.environ.get('CAMPUSAI_UET_LITE_MANIFEST'))
    locks = check_new_questions(lock_root, [t["question"] for t in turns])
    if args.preflight_only:
        print(json.dumps({"unasked_turns": len(turns),
                          "journals_checked": len(locks["retained_journals_sha256"]),
                          "deployment_profile": profile,
                          "verified_corpus": lite_manifest['corpus_id'] if lite_manifest else None,
                          "index_files_sha256": index_hashes}))
        return
    out.mkdir(parents=True, exist_ok=False)
    journal_path.parent.mkdir(parents=True, exist_ok=True)
    journal = sqlite3.connect(journal_path, isolation_level=None)
    journal.execute("PRAGMA synchronous=FULL")
    journal.execute("CREATE TABLE attempts(digest TEXT PRIMARY KEY,turn INTEGER,status TEXT,request TEXT,response TEXT)")
    receipt = {"kind": case["kind"], "independent_accuracy_score": False,
               "started_utc": datetime.now(timezone.utc).isoformat(),
               "expected_turns": len(case['turns']), "segment_expected_turns": len(turns),
               "prior_attempted_digests": prior, "continuation": continuation,
               "stop_policy": "Stop on service/transport failure; retain validator failures and continue unattempted turns only.",
               "journal_path": str(journal_path.relative_to(lock_root)),
               "question_lock_root": str(lock_root),
               "lock_preflight": locks, "responses": [],
               "model": "gemini-3.5-flash-lite", "provider": "gemini",
               "video_review": "pending", "real_provider": True,
               "browser_execution": "attached_dedicated_loopback" if args.existing_browser_profile else "collector_child",
               "deployment_profile": profile,
               "generation_mode": os.environ.get("CAMPUSAI_UET_GENERATION_MODE", "legacy_claims"),
               "real_encoder_and_provider": profile == "hybrid-bge-m3",
               "verified_lite_manifest": lite_manifest,
               "cohort": case.get('cohort'), "bank_commitment_sha256": case.get('bank_commitment_sha256'),
               "case_turns": case['turns'], "production_behavior_changed": False,
               "runtime_sha256": {str(p.relative_to(root)): sha256(p.read_bytes()).hexdigest()
                   for p in [*root.glob("src/campusai/**/*.py"), *root.glob("src/campusai/ui/**/*.*"),
                             root / "configs/free_llm.yaml", root / "configs/uet_lite_bm25.yaml", root / 'uv.lock',
                             root / 'scripts/evaluation/check_uet_native_ui.py',
                             root / 'scripts/evaluation/uet_native_observation.py',
                             root / 'scripts/release/headless_local.py',
                             root / 'scripts/release/browser_video.py',
                             root / 'scripts/operations/serve_uet.py',
                             root / 'scripts/operations/encoder_assets.py',
                             root / 'scripts/operations/uet_lite.py']}}
    receipt['runtime_sha256'].update(index_hashes)
    app = close = server = browser = video = None
    pending, trace = {}, []
    prior_questions = []
    guard = threading.Lock()
    thread = None
    observation = ExitStack()

    def save():
        (out / "results.json").write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    try:
        # The fixed-primary evaluation must not inherit optional other-provider
        # credentials from the workstation and silently activate SmartAIRouter.
        os.environ['CAMPUSAI_MULTI_PROVIDER'] = 'false'
        receipt['runtime_environment'] = {'CAMPUSAI_MULTI_PROVIDER': 'false',
            'HF_HUB_OFFLINE': '1', 'TRANSFORMERS_OFFLINE': '1',
            'CAMPUSAI_UET_RETRIEVAL_PROFILE': receipt['deployment_profile'],
            'CAMPUSAI_UET_GENERATION_MODE': receipt['generation_mode']}
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        configure_cpu_budget(os.environ)
        print("Loading verified frozen index for " + receipt['deployment_profile'] + "; existing provider path, no fallback.", flush=True)
        real_factory = serve_uet.create_llm

        def checked_factory(*a, **kw):
            llm = real_factory(*a, **kw)
            try:
                receipt['provider_preflight'] = provider_preflight(llm)
                owner_report = root / 'docs/evidence/uet-release-blockers-20261129/owner-entitlement.json'
                receipt['owner_entitlement_report_sha256'] = sha256(owner_report.read_bytes()).hexdigest()
                receipt['entitlement_basis'] = 'Existing owner-reported Free Tier; not independent dashboard verification. No billing/plan change.'
                save()
                return llm
            except BaseException:
                llm.close()
                raise

        from unittest.mock import patch
        observation.enter_context(patch.object(serve_uet, 'create_llm', checked_factory))
        observation.enter_context(observe_pipeline())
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
                history_matches = browser_history_matches(body, pending["prior_questions"])
            if not history_matches:
                start("409 Conflict", [("Content-Type", "application/json")])
                trace[-1]["diagnostic"] = "browser_history_missing_or_out_of_session"
                return [b'{"error":"browser_history_missing_or_out_of_session"}']
            started = time.perf_counter()
            with observed_request() as pipeline:
                response = b"".join(app(environ, start))
            record = {"question_digest": digest, "request": body, "http_status": status_holder[0],
                      "response": json.loads(response), "pipeline": pipeline,
                      "elapsed_seconds": time.perf_counter() - started}
            with guard:
                receipt["responses"].append(record)
                save()
            return [response]

        server = make_local_server("127.0.0.1", 0, observed)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        browser = HeadlessLocal(args.browser, out, existing_profile=args.existing_browser_profile)
        video = BrowserVideo(out, fps=10)
        browser.call("Page.navigate", {"url": f"http://127.0.0.1:{server.server_port}/"})
        browser.wait_for("document.querySelector('#year')?.options.length > 1", 15, "real readiness")
        # Never consume a question before the recording has produced a real frame.
        deadline = time.monotonic() + 20
        while not video.frames:
            if video.error or time.monotonic() > deadline:
                raise RuntimeError('video_not_ready_before_questions')
            time.sleep(.2)
        time.sleep(5)
        browser.screenshot("welcome.png")
        for number, turn in enumerate(turns, len(prior) + 1):
            for path, digest in receipt["runtime_sha256"].items():
                if sha256((root / path).read_bytes()).hexdigest() != digest:
                    raise ValueError("candidate_changed_before_request")
            if turn["reset"]:
                browser.evaluate("document.querySelector('#new-chat').click()")
                prior_questions.clear()
            digest = question_digest(turn["question"])
            journal.execute("INSERT INTO attempts VALUES(?,?,?,?,NULL)",
                            (digest, number, "reserved", json.dumps(turn, ensure_ascii=False)))
            with guard:
                pending.update(digest=digest, sent=False, prior_questions=prior_questions.copy())
            browser.evaluate("document.querySelector('#question').value=" + json.dumps(turn["question"]))
            time.sleep(3)
            browser.evaluate("document.querySelector('#send').click()")
            browser.wait_for("document.querySelector('#stop').hidden", 85, "actual inference")
            with guard:
                record = next((r for r in receipt["responses"] if r["question_digest"] == digest), None)
            if record is None:
                raise RuntimeError("native_request_unfinished_or_transport_failed")
            record['case_id'] = turn.get('id', str(number))
            result = record["response"]
            if (record["http_status"] == 200 and isinstance(result.get("answer"), str)
                    and isinstance(result.get("citations"), list)
                    and result.get("status") in {"answered", "clarification"}
                    and result.get("policy_reason") != "vague_clarify"):
                prior_questions.append(record["request"]["question"])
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
            if stop_for_service_error(record):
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
            observation.close()
            receipt["http_trace"] = trace
            receipt["ended_utc"] = datetime.now(timezone.utc).isoformat()
            save()
            journal.close()
            persist_attempt_locks(lock_root, journal_path, case_id=args.cohort or args.case.stem)
    print(json.dumps({"status": receipt["status"], "collected": len(receipt["responses"])}))


if __name__ == "__main__":
    main()
