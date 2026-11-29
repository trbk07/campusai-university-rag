"""Rescore frozen development ranks on explicitly adjudicated common qrels.

Reads JSON only: no retriever, encoder, generator, provider or held-out access.
Original ranks, gold and judgments are never rewritten.
"""
import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

from scripts.evaluation.score_uet_ablation import score_mode


def digest(value):
    return sha256(value).hexdigest()


def unique(rows, key):
    result = {row[key]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"duplicate_{key}")
    return result


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def read_json(path, expected=None):
    data = path.read_bytes()
    if expected is not None and digest(data) != expected:
        raise ValueError(f"input_hash_changed:{path.name}")
    return json.loads(data, object_pairs_hook=_object)


def read_jsonl(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError(f"input_hash_changed:{path.name}")
    return [json.loads(line, object_pairs_hook=_object)
            for line in data.decode("utf-8").splitlines() if line.strip()]


def validate_judgment(judgment, required, item):
    grade, units = judgment["grade"], judgment["units"]
    if type(grade) is not int or not 0 <= grade <= 2:
        raise ValueError("invalid_graded_relevance")
    if (not isinstance(units, list) or len(units) != len(set(units))
            or not set(units) <= set(required)
            or bool(units) != (grade == 2)):
        raise ValueError("invalid_source_witness_units")
    if judgment["content_sha256"] != digest(item["content"].encode("utf-8")):
        raise ValueError("reviewed_source_content_changed")
    if not judgment.get("basis", "").strip():
        raise ValueError("judgment_basis_required")


def merge_reviews(original, variants, catalog, packet, decisions, items, gold, questions):
    """Preserve original judgments and require an explicit decision for every new pair."""
    if not variants:
        raise ValueError("rank_variants_required")
    reviews = unique(deepcopy(original["results"]), "id")
    if set(reviews) != set(gold) or set(reviews) != set(questions):
        raise ValueError("development_ids_changed")
    modes = None
    missing = {identity: set() for identity in reviews}
    row_fields = ("conversation_id", "turn", "resolved_query", "year", "topic", "clarification")
    reference_rows = None
    for raw in variants.values():
        rows = unique(raw["results"], "id")
        if set(rows) != set(reviews) or raw["turns"] != len(rows):
            raise ValueError("rank_development_ids_changed")
        if reference_rows is None:
            reference_rows = rows
        for identity, row in rows.items():
            if any(row[k] != reference_rows[identity][k] for k in row_fields):
                raise ValueError("rank_question_context_changed")
            current_modes = set(row["modes"])
            if modes is None:
                modes = current_modes
            if current_modes != modes:
                raise ValueError("inconsistent_rank_modes")
            for values in row["modes"].values():
                ranked, packed = values["ranked_ids"], values.get("packed_ids", [])
                if len(ranked) != len(set(ranked)) or len(packed) != len(set(packed)):
                    raise ValueError("duplicate_rank_or_pack")
                if not set(packed) <= set(ranked):
                    raise ValueError("packed_record_not_ranked")
                if not set(ranked) <= set(items):
                    raise ValueError("unknown_ranked_source")
                missing[identity].update(set(ranked) - set(reviews[identity]["judgments"]))

    aliases = unique(catalog, "alias")
    by_chunk = unique(catalog, "chunk_id")
    if set(by_chunk) != set().union(*missing.values()):
        raise ValueError("catalog_union_mismatch")
    for entry in catalog:
        if entry["item"] != items[entry["chunk_id"]]:
            raise ValueError("catalog_source_changed")
        if entry["content_sha256"] != digest(entry["item"]["content"].encode("utf-8")):
            raise ValueError("catalog_content_hash_changed")
    packets = unique(packet, "id")
    manual = unique(decisions["results"], "id")
    expected_ids = {identity for identity, keys in missing.items() if keys}
    if set(packets) != expected_ids or set(manual) != expected_ids:
        raise ValueError("missing_or_extra_review_question")

    supplemental = []
    for identity, review in reviews.items():
        target = gold[identity]
        if target.get("split") != "development":
            raise ValueError("development_only")
        if (type(review["answerable"]) is not bool
                or review["answerable"] != target["answerable"]
                or review["group"] != target["group"]
                or bool(review["required_units"]) != review["answerable"]
                or set(review["source_witnesses"]) != set(review["required_units"])):
            raise ValueError("original_review_contract_changed")
        for key, judgment in review["judgments"].items():
            validate_judgment(judgment, review["required_units"], items[key])
        if not missing[identity]:
            continue
        note, decision = packets[identity], manual[identity]
        if set(decision) != {"id", "grade0", "grade1", "grade2", "basis"}:
            raise ValueError("unexpected_decision_fields")
        expected_aliases = {by_chunk[key]["alias"] for key in missing[identity]}
        if (len(note["new_candidates"]) != len(set(note["new_candidates"]))
                or set(note["new_candidates"]) != expected_aliases):
            raise ValueError("packet_union_mismatch")
        if (any(note[k] != target[k] for k in ("year", "answerable", "required_facts"))
                or note["question"] != questions[identity]["question"]
                or any(note[k] != review[k] for k in ("required_units", "source_witnesses"))):
            raise ValueError("packet_question_or_witness_changed")
        if not decision.get("basis", "").strip():
            raise ValueError("decision_basis_required")
        judged = {}
        for grade in (0, 1, 2):
            for value in decision[f"grade{grade}"]:
                alias = value["alias"] if grade == 2 else value
                if alias in judged:
                    raise ValueError("duplicate_or_overlapping_decision")
                if alias not in expected_aliases:
                    raise ValueError("extra_or_original_decision")
                entry = aliases[alias]
                units = value["units"] if grade == 2 else []
                judgment = dict(grade=grade, units=units, basis=decision["basis"],
                                content_sha256=entry["content_sha256"])
                if grade == 2:
                    quotes = value.get("quotes", [])
                    if (not quotes or any(not q.strip() or q not in entry["item"]["content"]
                                          for q in quotes)):
                        raise ValueError("complete_unit_quote_required")
                    judgment["quotes"] = quotes
                validate_judgment(judgment, review["required_units"], entry["item"])
                judged[alias] = judgment
        if set(judged) != expected_aliases:
            raise ValueError("unjudged_union_pair")
        added = {aliases[alias]["chunk_id"]: judgment for alias, judgment in judged.items()}
        review["judgments"].update(added)
        supplemental.append(dict(id=identity, judgments=added))
    return list(reviews.values()), supplemental


def evaluate(root, index):
    protocol = read_json(root / "protocol.json")
    parent, bank = root.parent, root.parent.parent
    commitment_path = bank / "bank_commitment.json"
    commitment = read_json(commitment_path)
    gold = unique(read_jsonl(bank / "development.gold.jsonl", protocol["development_gold_sha256"]), "id")
    questions = unique(read_jsonl(bank / "development.questions.jsonl",
                                 commitment["files_sha256"]["development.questions.jsonl"]), "id")
    original = read_json(parent / "ablation/qrels.json", protocol["original_qrels_sha256"])
    if (original["development_gold_sha256"] != protocol["development_gold_sha256"]
            or commitment["files_sha256"]["development.gold.jsonl"] != protocol["development_gold_sha256"]
            or original["raw_rankings_sha256"] != protocol["raw_rankings_sha256"]["ablation"]):
        raise ValueError("original_binding_changed")
    dense = read_json(index / "dense.json", commitment["index_files_sha256"]["dense.json"])
    if not protocol["corpus_hash"] == commitment["corpus_hash"] == dense["manifest"]["corpus_hash"]:
        raise ValueError("corpus_changed")
    variants = {}
    for name, expected in protocol["raw_rankings_sha256"].items():
        if Path(name).name != name or name in (".", "..") or "\\" in name or "/" in name:
            raise ValueError("invalid_variant_path")
        raw = read_json(parent / name / "raw-rankings.json", expected)
        if (raw["corpus_hash"] != protocol["corpus_hash"]
                or raw["bank_commitment_sha256"] != digest(commitment_path.read_bytes())
                or raw["model"] != dense["model_name"]
                or raw["model_revision"] != dense["model_revision"]
                or any(raw[k] != 0 for k in ("provider_requests", "generation_requests", "holdout_queries_executed"))):
            raise ValueError("variant_binding_changed")
        variants[name] = raw
    catalog = read_json(root / "source-catalog.json", protocol["packet_sha256"]["source-catalog.json"])
    packet = read_json(root / "review-packet.json", protocol["packet_sha256"]["review-packet.json"])
    decisions = read_json(root / "manual-decisions.json", protocol["manual_decisions_sha256"])
    reviews, supplemental = merge_reviews(original, variants, catalog, packet, decisions,
                                          unique(dense["items"], "chunk_id"), gold, questions)
    new_count = sum(len(row["judgments"]) for row in supplemental)
    if (new_count != protocol["new_pairs"] or len(supplemental) != protocol["questions_with_new_pairs"]
            or len(catalog) != protocol["unique_new_records"]):
        raise ValueError("protocol_union_count_changed")
    paths = [root / name for name in ("protocol.json", "source-catalog.json", "review-packet.json", "manual-decisions.json")]
    paths += [parent / "ablation/qrels.json", bank / "development.gold.jsonl",
              bank / "development.questions.jsonl", commitment_path, index / "dense.json"]
    paths += [parent / name / "raw-rankings.json" for name in variants]
    common = dict(provider_requests=0, generation_requests=0, retrieval_requests=0,
                  holdout_queries_executed=0, corpus_hash=protocol["corpus_hash"],
                  reviewer=protocol["reviewer"], inputs_sha256={str(p.as_posix()): digest(p.read_bytes()) for p in paths})
    merged = dict(kind="uet_development_existing_variants_common_qrels", **common, results=reviews)
    supplement = dict(kind="uet_development_explicit_supplemental_judgments", **common, results=supplemental)
    lookup = {r["id"]: r for r in reviews}
    scores = dict(kind="uet_development_existing_variants_common_pool_scores", **common,
                  original_judgments=sum(len(r["judgments"]) for r in original["results"]),
                  supplemental_judgments=new_count,
                  supplemental_grade_counts=dict(sorted(Counter(str(j["grade"]) for r in supplemental
                                                               for j in r["judgments"].values()).items())),
                  total_judgments=sum(len(r["judgments"]) for r in reviews),
                  interpretation="Development complete source-witness retrieval only; not atomic fact recall, answer accuracy, or final acceptance. Each variant is scored separately on identical common qrels. MRR counts partial/full relevance; strict recall requires all complete witness units. Expanded relevance changes nDCG's ideal denominator; historical scores remain immutable. Timings are reused original observations, not a new run. No candidate search/selection or prediction pooling.",
                  variants={name: dict(turns=raw["turns"], reranker=raw["protocol"]["reranker"],
                                       modes={mode: score_mode(raw["results"], lookup, mode)
                                              for mode in raw["results"][0]["modes"]})
                            for name, raw in variants.items()})
    return {"supplemental-qrels.json": supplement, "merged-qrels.json": merged, "scores.json": scores}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--output", type=Path, help="New output directory; defaults to review root")
    args = parser.parse_args()
    output = args.output or args.root
    names = ("supplemental-qrels.json", "merged-qrels.json", "scores.json")
    if any((output / name).exists() for name in names):
        raise FileExistsError("union_output_already_exists")
    results = evaluate(args.root, args.index)
    output.mkdir(parents=True, exist_ok=True)
    for name, value in results.items():
        with (output / name).open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")
    print(json.dumps({name: {mode: {key: score[key] for key in (
        "strict_recall_at_k", "mrr_at_10", "ndcg_at_5", "packed_complete")}
        for mode, score in variant["modes"].items()}
        for name, variant in results["scores.json"]["variants"].items()}))


if __name__ == "__main__":
    main()
