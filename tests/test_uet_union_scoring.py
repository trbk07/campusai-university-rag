from copy import deepcopy
from hashlib import sha256
import json

import pytest

from scripts.evaluation.score_uet_ablation import score_mode
from scripts.evaluation.score_uet_union import merge_reviews, read_json


@pytest.fixture
def inputs():
    def item(key, content):
        return dict(chunk_id=key, content=content, metadata=dict(admission_year=2031))

    def judgment(grade, units, content):
        return dict(grade=grade, units=units, basis="Reviewed source evidence.",
                    content_sha256=sha256(content.encode()).hexdigest())

    items = {"original": item("original", "Programme X capacity 80; code 123."),
             "new": item("new", "Programme X code 123.")}
    original = dict(results=[dict(id="a", answerable=True, group="programmes",
        required_units=["whole_witness"], source_witnesses={"whole_witness": {"chunk_id": "original"}},
        judgments={"original": judgment(2, ["whole_witness"], items["original"]["content"])})])
    row = dict(id="a", conversation_id="a", turn=1, resolved_query="Programme X capacity/code?",
               year=2031, topic="programmes", clarification=False,
               modes={"serving_hybrid8": dict(ranked_ids=["new"], packed_ids=["new"], elapsed_seconds=.1)})
    variants = {"baseline": dict(turns=1, results=[row]), "candidate": dict(turns=1, results=[deepcopy(row)])}
    catalog = [dict(alias="r001", chunk_id="new", item=items["new"],
                    content_sha256=sha256(items["new"]["content"].encode()).hexdigest())]
    gold = {"a": dict(id="a", split="development", answerable=True, group="programmes", year=2031,
                      required_facts=["Capacity 80 and code 123."])}
    questions = {"a": dict(question="Programme X capacity/code?")}
    packet = [dict(id="a", question=questions["a"]["question"], year=2031, answerable=True,
                   required_facts=gold["a"]["required_facts"], required_units=["whole_witness"],
                   source_witnesses=original["results"][0]["source_witnesses"], new_candidates=["r001"])]
    decisions = dict(results=[dict(id="a", grade0=[], grade1=["r001"], grade2=[], basis="Code only; capacity absent.")])
    return dict(original=original, variants=variants, catalog=catalog, packet=packet,
                decisions=decisions, items=items, gold=gold, questions=questions)


def test_preserves_original_and_partial_does_not_complete_source_witness(inputs):
    before = deepcopy(inputs)
    reviews, supplement = merge_reviews(**inputs)
    assert inputs == before
    assert reviews[0]["judgments"]["original"] == inputs["original"]["results"][0]["judgments"]["original"]
    assert set(supplement[0]["judgments"]) == {"new"}
    score = score_mode(inputs["variants"]["candidate"]["results"], {"a": reviews[0]}, "serving_hybrid8")
    assert score["mrr_at_10"] == 1
    assert score["strict_recall_at_k"]["5"] == dict(passed=0, total=1)
    assert score["packed_complete"] == dict(passed=0, total=1)


@pytest.mark.parametrize("change,error", [
    (lambda i: i["decisions"]["results"][0]["grade1"].clear(), "unjudged_union_pair"),
    (lambda i: i["decisions"]["results"][0]["grade0"].append("r001"), "overlapping_decision"),
    (lambda i: i["decisions"]["results"][0]["grade0"].append("original"), "extra_or_original_decision"),
    (lambda i: i["packet"][0].update(required_facts=["A changed answer"]), "packet_question_or_witness_changed"),
    (lambda i: i["catalog"][0].update(content_sha256="bad"), "catalog_content_hash_changed"),
    (lambda i: i["items"]["original"].update(content="Changed source"), "reviewed_source_content_changed"),
    (lambda i: i["gold"]["a"].update(split="holdout"), "development_only"),
    (lambda i: i["variants"]["candidate"]["results"][0].update(year=2032), "rank_question_context_changed"),
    (lambda i: i["variants"]["candidate"]["results"][0]["modes"]["serving_hybrid8"].update(packed_ids=["original"]), "packed_record_not_ranked"),
])
def test_refuses_missing_overlapping_or_changed_evidence(inputs, change, error):
    change(inputs)
    with pytest.raises(ValueError, match=error):
        merge_reviews(**inputs)


def test_complete_unit_requires_units_and_exact_quote(inputs):
    decision = inputs["decisions"]["results"][0]
    decision["grade1"] = []
    decision["grade2"] = [dict(alias="r001", units=["whole_witness"], quotes=["Invented quotation"])]
    with pytest.raises(ValueError, match="complete_unit_quote_required"):
        merge_reviews(**inputs)
    decision["grade2"][0].update(quotes=["Programme X code 123."], units=["unknown_unit"])
    with pytest.raises(ValueError, match="invalid_source_witness_units"):
        merge_reviews(**inputs)


def test_source_witness_completion_is_explicit_not_inferred_from_relevance(inputs):
    decision = inputs["decisions"]["results"][0]
    decision["grade1"] = []
    inputs["items"]["new"]["content"] = "Programme X capacity 80; code 123."
    inputs["catalog"][0]["content_sha256"] = sha256(inputs["items"]["new"]["content"].encode()).hexdigest()
    decision["grade2"] = [dict(alias="r001", units=["whole_witness"], quotes=[inputs["items"]["new"]["content"]])]
    reviews, _ = merge_reviews(**inputs)
    score = score_mode(inputs["variants"]["candidate"]["results"], {"a": reviews[0]}, "serving_hybrid8")
    assert score["strict_recall_at_k"]["5"]["passed"] == 1
    assert score["packed_complete"]["passed"] == 1


def test_hash_and_duplicate_json_keys_fail_closed(tmp_path):
    path = tmp_path / "artifact.json"
    path.write_text(json.dumps({"results": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="input_hash_changed"):
        read_json(path, "0" * 64)
    path.write_text('{"grade":0,"grade":2}', encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate_json_key"):
        read_json(path)
