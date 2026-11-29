"""Run precommitted recovery segments through the existing native browser harness.

This adds budget/source binding only; the collector, application and real
provider path remain the existing implementation. No retry or model fallback.
"""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from scripts.release.browser_question_locks import check_new_questions


def attempted(root):
    values = set()
    for path in (root / "evaluation").glob("uet-recovery-*/attempts.sqlite3"):
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
            rows = [r[0] for r in db.execute("SELECT digest FROM attempts")]
            if len(set(rows)) != len(rows) or set(rows) & values:
                raise ValueError("repeated_recovery_attempt_not_hidden_by_unique_count")
            values.update(rows)
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cohort", required=True, choices=["G2", "G3", "R"])
    parser.add_argument("--start-segment", type=int, choices=[1, 2, 3], default=1)
    parser.add_argument("--index", type=Path, default=Path("data/uet/index-release-reviewed-final-20261129"))
    parser.add_argument("--browser", type=Path, default=Path("C:/Program Files/Google/Chrome/Application/chrome.exe"))
    parser.add_argument("--existing-browser-profile", type=Path)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    bank = root / "benchmarks/uet/recovery"
    commitment = json.loads((bank / "bank_commitment.json").read_text(encoding="utf-8"))
    ledger_path = bank / "ledger.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
    protocol_path = bank / "t6_remaining36.json"
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    if (protocol["max_total_questions"] != 60 or protocol["remaining_total_questions"] != 36
            or protocol["prior_total_questions"] != 24
            or protocol["max_total_provider_calls"] != 120
            or args.cohort not in protocol["cohorts"]
            or sha256(protocol_path.read_bytes()).hexdigest() != ledger["t6_schedule"]["sha256"]):
        raise ValueError("remaining36_protocol_or_binding_mismatch")
    if protocol["prerequisites_status"] != "PASS":
        raise ValueError("native_prerequisites_not_met_no_requests_permitted")
    if ledger["limits"]["native_development_turns"] != 60:
        raise ValueError("unexpected_recovery_budget")
    for name, expected in commitment["files_sha256"].items():
        if sha256((bank / name).read_bytes()).hexdigest() != expected:
            raise ValueError("frozen_recovery_bank_changed")
    original = json.loads((root / "benchmarks/uet/bank_commitment.json").read_text(encoding="utf-8"))
    for name, expected in original["index_files_sha256"].items():
        if sha256((args.index / name).read_bytes()).hexdigest() != expected:
            raise ValueError("recovery_index_changed")
    valid = set(commitment["question_digests"])
    before = attempted(root)
    if not before <= valid or len(before) >= 60:
        raise ValueError("recovery_budget_or_journal_mismatch")
    source = [*root.glob("src/campusai/**/*.py"), *root.glob("src/campusai/ui/**/*.*"), root / "configs/free_llm.yaml", root / "configs/uet_lite_bm25.yaml", root / "uv.lock"]
    binding = {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest() for p in source}
    control_path = root / f".local_artifacts/uet-recovery-v33-{args.cohort.lower()}-20261129/control.json"
    control_path.parent.mkdir(parents=True, exist_ok=True)
    control = dict(kind="uet_recovery_native_control", cohort=args.cohort,
                   recorded_utc=datetime.now(timezone.utc).isoformat(),
                   bank_sha256=sha256((bank / "bank_commitment.json").read_bytes()).hexdigest(),
                   runtime_sha256=binding, question_retries=0, provider_retries=0,
                   planned_cohort_turns=12, prior_recovery_attempts=len(before), segments=[])
    if control_path.exists():
        control = json.loads(control_path.read_text(encoding="utf-8"))
        if control["runtime_sha256"] != binding:
            raise ValueError("recovery_cohort_candidate_changed")
    else:
        control_path.write_text(json.dumps(control, indent=2) + "\n", encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8",
           "CAMPUSAI_UET_RETRIEVAL_PROFILE": protocol["deployment_profile"],
           "CAMPUSAI_UET_GENERATION_MODE": protocol["generation_mode"]}
    if args.cohort in protocol["readiness"]["cohorts"]:
        readiness_binding = root / ".local_artifacts/uet-v33-readiness/candidate.json"
        if readiness_binding.exists():
            if json.loads(readiness_binding.read_text(encoding="utf-8")) != binding:
                raise ValueError("readiness24_candidate_changed_between_parts")
        else:
            if args.cohort != protocol["readiness"]["cohorts"][0]:
                raise ValueError("readiness_part_one_must_run_first")
            readiness_binding.parent.mkdir(parents=True, exist_ok=True)
            readiness_binding.write_text(json.dumps(binding, indent=2)+"\n", encoding="utf-8")
    for segment in range(args.start_segment, 4):
        case_path = bank / f"cases/{args.cohort.lower()}-s{segment}.json"
        case = json.loads(case_path.read_text(encoding="utf-8"))
        check_new_questions(root, [t["question"] for t in case["turns"]])
        if len(attempted(root)) + len(case["turns"]) > 60:
            raise ValueError("recovery_native_budget_exceeded")
        if any(sha256((root / n).read_bytes()).hexdigest() != h for n, h in binding.items()):
            raise ValueError("recovery_candidate_changed_between_segments")
        name = f"uet-recovery-v33-{args.cohort.lower()}-20261129-s{segment}"
        out = root / ".local_artifacts" / name
        journal = root / "evaluation" / name / "attempts.sqlite3"
        # A browser startup failure before the first reserved turn consumes no
        # question. Keep that terminal artifact and use a suffixed evidence
        # directory for one environment-only retry; never overwrite evidence.
        if out.exists() or journal.exists():
            existing = out / "results.json"
            attempts = 0
            if journal.exists():
                with sqlite3.connect(journal) as db:
                    attempts = db.execute("SELECT COUNT(*) FROM attempts").fetchone()[0]
            if not (existing.exists() and attempts == 0
                    and json.loads(existing.read_text(encoding="utf-8")).get("status") == "FAILED"
                    and not json.loads(existing.read_text(encoding="utf-8")).get("responses")):
                raise ValueError("recovery_output_already_exists")
            suffix = 2
            while (root / ".local_artifacts" / f"{name}-retry{suffix}").exists():
                suffix += 1
            name = f"{name}-retry{suffix}"
            out = root / ".local_artifacts" / name
            journal = root / "evaluation" / name / "attempts.sqlite3"
        command = [sys.executable, "-m", "scripts.operations.with_gemini_key",
                   "scripts.evaluation.check_uet_native_ui", "--case", str(case_path),
                   "--index", str(args.index), "--browser", str(args.browser),
                   "--output", str(out), "--journal", str(journal)]
        if args.existing_browser_profile is not None:
            command.extend(["--existing-browser-profile", str(args.existing_browser_profile)])
        print(f"Starting {args.cohort} segment {segment}/3; unchanged candidate, four reserved fresh turns.", flush=True)
        result = subprocess.run(command, env=env, cwd=root)
        path = out / "results.json"
        observation = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        all_attempts = attempted(root)
        if not all_attempts <= valid or len(all_attempts) > 60:
            raise ValueError("recovery_journal_budget_violation")
        own = {x for x in all_attempts if x in valid}
        ledger = json.loads(ledger_path.read_text(encoding="utf-8"))
        ledger["consumed"]["native_development_turns"] = len(own)
        ledger["consumed"]["total_questions"] = len(own)
        # The observer records actual transport attempts, including failed
        # calls and validation repairs, independently of question reservations.
        provider_calls = 0
        for result_path in (root / ".local_artifacts").glob("uet-recovery-*/results.json"):
            result_data = json.loads(result_path.read_text(encoding="utf-8"))
            provider_calls += sum(len(row.get("pipeline", {}).get("provider_attempts", []))
                                  for row in result_data.get("responses", []))
        ledger["consumed"]["total_provider_calls"] = provider_calls
        if provider_calls > protocol["max_total_provider_calls"]:
            raise ValueError("recovery_provider_call_budget_exceeded")
        rows = [json.loads(x) for x in (bank / "development.questions.jsonl").read_text(encoding="utf-8").splitlines()]
        from scripts.release.native_journal import question_digest
        for cohort in ledger["native_cohorts"]:
            ledger["native_cohorts"][cohort]["attempted"] = sum(question_digest(x["question"]) in own for x in rows if x["cohort"] == cohort)
        ledger["last_updated_utc"] = datetime.now(timezone.utc).isoformat()
        ledger_path.write_text(json.dumps(ledger, indent=2) + "\n", encoding="utf-8")
        control["segments"].append(dict(segment=segment, exit_code=result.returncode,
            status=observation.get("status", "NO_RESULT"), collected=len(observation.get("responses", [])),
            output=out.relative_to(root).as_posix(), journal=journal.relative_to(root).as_posix()))
        control_path.write_text(json.dumps(control, indent=2) + "\n", encoding="utf-8")
        if result.returncode or observation.get("status") != "COLLECTED_NOT_SCORED":
            print("STOPPED: retain every attempted question; do not replay or replace failures.", flush=True)
            raise SystemExit(result.returncode or 2)
    print(json.dumps({"status": "COLLECTED_NOT_SCORED", "cohort": args.cohort, "attempted": ledger["native_cohorts"][args.cohort]["attempted"]}), flush=True)


if __name__ == "__main__":
    main()
