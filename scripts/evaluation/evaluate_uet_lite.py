"""Measure frozen dev80 lexical serving ranks; never generate or open held-out."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import time

from campusai.rag.uet_evidence import resolve_uet_question
from campusai.retrieval.uet import retrieve_uet
from scripts.operations.uet_lite import load_lite_index
from scripts.evaluation.score_uet_ablation import score_mode


def evaluate(root, index):
    bank = root / "benchmarks/uet"
    commitment = json.loads((bank / "bank_commitment.json").read_text(encoding="utf-8"))
    paths = [bank / "development.questions.jsonl", bank / "development.gold.jsonl"]
    for path in paths:
        if sha256(path.read_bytes()).hexdigest() != commitment["files_sha256"][path.name]:
            raise ValueError("development_bank_changed")
    bm25, manifest = load_lite_index(index)
    questions = [json.loads(line) for line in paths[0].read_text(encoding="utf-8").splitlines()]
    qrels_path = bank / "results/union-adjudication-20261129/merged-qrels.json"
    reviews = {row["id"]: row for row in json.loads(qrels_path.read_text(encoding="utf-8"))["results"]}
    histories, rows = {}, []
    for case in questions:
        history = histories.setdefault(case["conversation_id"], [])
        query, year, topic, clarify = resolve_uet_question(case["question"], history)
        start = time.perf_counter()
        ranked = [] if clarify else retrieve_uet(query, bm25, None, year=year, topic=topic, top_k=8)
        elapsed = time.perf_counter() - start
        packed, size = [], 0
        for item in ranked:
            if size + len(item["content"]) <= 8000:
                packed.append(item["chunk_id"])
                size += len(item["content"])
        rows.append({"id": case["id"], "modes": {"uet-lite-bm25": {
            "ranked_ids": [item["chunk_id"] for item in ranked], "packed_ids": packed,
            "elapsed_seconds": elapsed}}})
        history.append({"role": "user", "content": case["question"]})
    scores = score_mode(rows, reviews, "uet-lite-bm25")
    at5 = scores["strict_recall_at_k"]["5"]
    return {"kind": "uet_lite_frozen_dev80", "recorded_utc": datetime.now(timezone.utc).isoformat(),
            "deployment_profile": "uet-lite-bm25", "turns": len(rows), "corpus_hash": manifest["corpus_hash"],
            "provider_requests": 0, "total_provider_calls": 0, "native_questions": 0, "heldout_queries": 0,
            "gate": "PASS" if at5["total"] == 70 and at5["passed"] >= 63 else "NOT_MET",
            "scores": scores, "raw_rankings": rows,
            "inputs_sha256": {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
                              for p in [*paths, qrels_path, bank / "bank_commitment.json",
                                        root / "configs/uet_lite_bm25.yaml"]},
            "limitations": "Offline source-witness retrieval only; no answer accuracy, native inference, or container/host qualification."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError("lite_retrieval_receipt_already_exists")
    report = evaluate(Path.cwd(), args.index)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"gate": report["gate"], "strict_recall_at_5": report["scores"]["strict_recall_at_k"]["5"]}))


if __name__ == "__main__":
    main()
