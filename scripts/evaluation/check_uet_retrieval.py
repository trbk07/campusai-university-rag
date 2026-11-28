"""Score the UET development diagnostic offline using the serving retrieval path."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path

from campusai.rag.uet_evidence import collect_uet_evidence
from campusai.retrieval.bm25_index import BM25Index
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.model_runtime import retrieval_runtime
from scripts.operations.encoder_assets import configure_encoder, verify_encoder


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("bank", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    env.setdefault("CAMPUSAI_MODEL_CACHE", str(root / "models"))
    configure_encoder(root, env)
    encoder = verify_encoder(env)
    model, revision = env["CAMPUSAI_DENSE_MODEL"], env["CAMPUSAI_DENSE_REVISION"]
    retrieval_runtime().register_encoder_snapshot(
        model, revision, encoder, env["CAMPUSAI_DENSE_MANIFEST_SHA256"]
    )
    dense = DenseIndex.load(args.index / "dense.json", expected_model_name=model,
                            expected_model_revision=revision)
    bm25 = BM25Index.load(args.index / "bm25.json")
    bank_raw = args.bank.read_bytes()
    items = {item["chunk_id"]: item for item in dense.items}
    results = []
    for case in json.loads(bank_raw):
        expected = case["required_evidence"]
        for requirement in expected:
            item = items[requirement["chunk_id"]]
            if requirement["span"] not in item["content"]:
                raise ValueError(f"Gold span is not present for {case['id']}")
            meta = item["metadata"]
            if (meta["topic"], meta["admission_year"]) != (case["topic"], case["year"]):
                raise ValueError(f"Gold scope mismatch for {case['id']}")
        result = collect_uet_evidence(case["question"], bm25, dense)
        retrieved = [item["chunk_id"] for item in result["evidence"][:5]]
        scope_matches = (result["topic"], result["year"]) == (case["topic"], case["year"])
        ok = (scope_matches and all(row["chunk_id"] in retrieved for row in expected)
              if expected else scope_matches and result["status"] == "insufficient_evidence")
        results.append({
            "id": case["id"], "answerable": bool(expected), "year": result["year"],
            "topic": result["topic"], "status": result["status"], "top_5": retrieved, "pass": ok,
        })
    answerable = [row for row in results if row["answerable"]]
    unavailable = [row for row in results if not row["answerable"]]
    receipt = {
        "kind": "uet_offline_development_diagnostic",
        "provider_attempts": 0,
        "bank_sha256": sha256(bank_raw).hexdigest(),
        "corpus_hash": dense.manifest["corpus_hash"],
        "model": model,
        "model_revision": revision,
        "strict_recall_at_5": {"passed": sum(row["pass"] for row in answerable), "total": len(answerable)},
        "insufficient_evidence": {"passed": sum(row["pass"] for row in unavailable), "total": len(unavailable)},
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(receipt["strict_recall_at_5"], receipt["insufficient_evidence"])


if __name__ == "__main__":
    main()
