"""Aggregate saved recovery cohort evidence without semantic model judging.

This is intentionally a mechanical collection summary. It reports transport,
validation, retrieval witness and packed-evidence signals; delivered answer
completeness still requires frozen-source semantic review.
"""
from collections import Counter
from hashlib import sha256
import argparse
import json
from pathlib import Path
import math

from scripts.release.native_journal import question_digest


def contains(evidence, spans):
    return all(any(row.get("chunk_id") == item["chunk_id"] and item["span"] in row.get("content", "")
                   for row in evidence) for item in spans)


def latency_summary(values):
    values = sorted(value for value in values if isinstance(value, (int, float))
                    and not isinstance(value, bool) and math.isfinite(value) and value >= 0)
    def percentile(fraction):
        if not values:
            return None
        position = (len(values) - 1) * fraction
        lower, upper = math.floor(position), math.ceil(position)
        return values[lower] + (values[upper] - values[lower]) * (position - lower)
    return {'n': len(values), 'p50_seconds': percentile(.5), 'p95_seconds': percentile(.95),
            'maximum_seconds': max(values, default=None), 'method': 'linear interpolation; observed sample only'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cohort", required=True, choices=["B0", "G1", "G2", "G3", "R"])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path.cwd().resolve()
    bank = root / "benchmarks/uet/recovery"
    questions = {row["id"]: row for row in
                 map(json.loads, (bank / "development.questions.jsonl").read_text(encoding="utf-8").splitlines())
                 if row["cohort"] == args.cohort}
    gold = {}
    for row in map(json.loads, (bank / "development.gold.jsonl").read_text(encoding="utf-8").splitlines()):
        question = questions.get(row["id"])
        if question:
            gold[question["question"]] = {**row, **question}
    results = []
    series = 'v33-' if args.cohort in {'G2', 'G3', 'R'} else ''
    for path in sorted((root / ".local_artifacts").glob(f"uet-recovery-{series}{args.cohort.lower()}-20261129-s*/results.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("status") != "COLLECTED_NOT_SCORED":
            continue
        for record in data.get("responses", []):
            question = record["request"]["question"]
            reference = gold.get(question)
            if reference is None:
                raise ValueError("recovery_question_not_in_frozen_bank")
            pipeline = record.get("pipeline", {})
            routing = pipeline.get("routing_and_retrieval", {}).get("result", {})
            retrieved = routing.get("evidence", [])
            packed = pipeline.get("generation", {}).get("packed_input", {}).get("evidence", [])
            packed_records = [row for row in retrieved if any(row.get("content") == item.get("content") for item in packed)]
            response = record.get("response", {})
            answer_payload = response.get("answer")
            delivered_answer = (answer_payload.get("answer") if isinstance(answer_payload, dict)
                                else answer_payload)
            results.append({
                "question_digest": question_digest(question), "question": question,
                "source_path": str(path.relative_to(root)), "source_development_id": reference["source_development_id"],
                "answerable": reference["answerable"], "group": reference["group"],
                "http_status": record.get("http_status"), "response_status": response.get("status"),
                "response_error": response.get("error"), "answer": delivered_answer,
                "provider_attempts": len(pipeline.get("provider_attempts", [])),
                "generation_calls": len(pipeline.get("generation_attempts", [])),
                "repair_used": len(pipeline.get("generation_attempts", [])) > 1,
                "provider_failures": sum("error_type" in row for row in pipeline.get("provider_attempts", [])),
                "validation_failure": pipeline.get("validation", {}).get("error_type"),
                "retrieval_recall_at_5": contains(retrieved[:5], reference["evidence"]) if reference["answerable"] else None,
                "packed_evidence_complete": contains(packed_records, reference["evidence"]) if reference["answerable"] else None,
                "elapsed_seconds": record.get("elapsed_seconds"), "timings": pipeline.get("timings"),
                "retrieval_service_seconds": pipeline.get("routing_and_retrieval", {}).get("elapsed_seconds"),
            })
    if len(results) != 12 or len({row["question_digest"] for row in results}) != 12:
        raise ValueError("recovery_cohort_incomplete_or_repeated")
    answerable = [row for row in results if row["answerable"]]
    receipt = {
        "kind": "uet_recovery_mechanical_summary", "cohort": args.cohort,
        "semantic_accuracy_scored": False, "provider_requests": sum(row["provider_attempts"] for row in results),
        "total_questions": len(results),
        "total_provider_calls": sum(row["provider_attempts"] for row in results),
        "repair_rate": {'repaired_questions': sum(row['repair_used'] for row in results),
                        'total_questions': len(results)},
        "server_end_to_end_latency": latency_summary(row['elapsed_seconds'] for row in results),
        "retrieval_service_latency": latency_summary(row['retrieval_service_seconds'] for row in results),
        "completeness_and_false_abstention": 'Require separate frozen-source semantic review; not inferred from HTTP status.',
        "http_status_counts": dict(Counter(str(row["http_status"]) for row in results)),
        "response_status_counts": dict(Counter(str(row["response_status"]) for row in results)),
        "validation_failures": sum(bool(row["validation_failure"]) for row in results),
        "provider_failures": sum(row["provider_failures"] for row in results),
        "answerable_turns": len(answerable),
        "retrieval_recall_at_5": {"passed": sum(row["retrieval_recall_at_5"] is True for row in answerable), "total": len(answerable)},
        "packed_evidence_complete": {"passed": sum(row["packed_evidence_complete"] is True for row in answerable), "total": len(answerable)},
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: receipt[k] for k in ('cohort','provider_requests','http_status_counts','response_status_counts','validation_failures','provider_failures','retrieval_recall_at_5','packed_evidence_complete')}))


if __name__ == "__main__":
    main()
