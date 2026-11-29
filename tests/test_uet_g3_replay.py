"""Offline replay and grounded-control regressions; no provider access."""
from pathlib import Path
import json

import pytest

from campusai.llm.client import LLMResponseError
from campusai.rag.uet_grounded import validate_grounded_response
from scripts.evaluation.replay_uet_g3 import (
    GROUP_NAMES,
    ROOT,
    _historical_row,
    adapt_legacy_draft,
    build_report,
    run_adversarial_controls,
    validate_adapted,
    legacy_validation_result,
)


def evidence(content="Mã xét tuyển: CN1 | Chỉ tiêu: 100 | Ngưỡng đầu vào: 22 điểm | Năm tuyển sinh: 2026"):
    return {"E1": {"id": 1, "content": content,
                   "metadata": {"admission_year": 2026}}}


def saved_draft(text="Năm 2026, CN1 có 100 chỉ tiêu và ngưỡng đầu vào 22 điểm.", quote=None):
    return {
        "claims": [{"text": text, "support": [{"id": 1, "quote": quote or evidence()["E1"]["content"]}]}],
        "qualifications": [],
        "missing_information": False,
    }


def test_legacy_adapter_keeps_raw_text_and_quote_without_adding_facts():
    draft = saved_draft()
    adapted = adapt_legacy_draft(draft)

    assert adapted["legacy_draft"] == draft
    assert [item["text"] for item in adapted["lossless_statements"]] == [draft["claims"][0]["text"]]
    assert adapted["lossless_statements"][0]["support"] == draft["claims"][0]["support"]
    assert "Năm 2026, CN1 có 100 chỉ tiêu" in adapted["answer_vi"]
    assert adapted["answer_vi"].count("[E1]") == 2


def test_historical_valid_draft_replays_with_bound_year_and_metrics():
    adapted = adapt_legacy_draft(saved_draft())
    assert validate_adapted(adapted, {1: evidence()["E1"]})


@pytest.mark.parametrize("control_id", [
    "cross_row_value_swap",
    "same_row_slot_swap",
    "same_row_metric_swap",
    "negation_polarity_flip",
    "uncited_critical_clause",
    "scope_unit_and_injection",
])
def test_required_adversarial_controls_are_blocked(control_id):
    result = next(item for item in run_adversarial_controls() if item["id"] == control_id)
    assert result["accepted"] is False, result


def test_wrong_unit_is_blocked_even_when_the_number_exists():
    response = {"status": "answered", "answer_vi": "CN1 có chỉ tiêu 100 điểm [E1].",
                "cited_evidence_ids": ["E1"], "missing_scope_note": ""}
    with pytest.raises(LLMResponseError):
        validate_grounded_response(response, evidence())


def test_provider_failure_is_na_and_never_enters_validator_denominator(tmp_path: Path):
    group, row = _historical_row("baseline20", tmp_path / "results.json",
        {"case_id": "case-1", "http_status": 503, "pipeline": {"provider_attempts": [{"status": 503}]}},
        {"verdict": "FAIL", "reason": "provider failure"}, "a" * 64, "saved/results.json")

    assert group == "Provider failures"
    assert row["validator_result"] == "N/A"
    assert row["validator_denominator_included"] is False


def test_five_group_names_are_exact_and_provider_free():
    controls = run_adversarial_controls()
    assert len(controls) == 6
    assert all(item["provider_calls"] == 0 and item["added_facts"] == 0 for item in controls)


def test_retained_history_passes_the_five_group_replay_gate():
    # All retained drafts/records are committed in this audit artifact. CI must
    # not depend on workstation-only browser recordings and attempt directories.
    report = json.loads((ROOT / "docs/evidence/uet-quality-recovery-20261129/offline-replay.json").read_text(encoding="utf-8"))

    preserved = 0
    for group in ("Historical valid drafts", "Historical rejected drafts", "Historical incomplete drafts"):
        for row in report["groups"][group]:
            records = {int(key[1:]): value for key, value in row["packed_records_by_id"].items()}
            try:
                accepted = validate_adapted(row["adapted_response"], records)
            except LLMResponseError:
                accepted = False
            if group == "Historical valid drafts":
                assert accepted, row["case_id"]
                preserved += 1
    assert preserved == report["summary"]["historical_valid_drafts"]

    assert report["group_names_exact"] == list(GROUP_NAMES)
    assert set(report["groups"]) == set(GROUP_NAMES)
    assert report["gate"]["status"] == "PASS"
    assert report["summary"]["historical_valid_preservation_rate"] == 1.0
    assert report["summary"]["synthetic_adversarial_escapes"] == 0
    assert report["summary"]["provider_failures_validator_denominator"] == "N/A; excluded"
    assert report["provider_requests"] == report["new_retrieval_calls"] == report["heldout_queries"] == 0


def test_g3_acceptance_is_independent_of_legacy_single_record_restriction():
    rows = {1: evidence()["E1"], 2: {"id": 2, "content": "CN8 | Chỉ tiêu: 140", "metadata": {"admission_year": 2026}}}
    draft = saved_draft("CN1 có 100 chỉ tiêu và CN8 có 140 chỉ tiêu.")
    draft["claims"][0]["support"].append({"id": 2, "quote": rows[2]["content"]})
    adapted = adapt_legacy_draft(draft)
    # A natural response with one cited record per clause is valid G3 even
    # though the historical numeric statement bound two records and is rejected.
    adapted["answer_vi"] = "CN1 có 100 chỉ tiêu [E1] và CN8 có 140 chỉ tiêu [E2]."
    assert validate_adapted(adapted, rows)
    assert legacy_validation_result(draft, rows)["result"] == "rejected"


def test_g3_rejection_is_not_masked_by_a_legacy_acceptance():
    draft = saved_draft("CN1 có 22 chỉ tiêu.")
    assert legacy_validation_result(draft, {1: evidence()["E1"]})["result"] == "accepted"
    with pytest.raises(LLMResponseError):
        validate_adapted(adapt_legacy_draft(draft), {1: evidence()["E1"]})


def test_negation_control_fails_for_polarity_not_a_mismatched_id():
    row = next(x for x in run_adversarial_controls() if x["id"] == "negation_polarity_flip")
    assert row["reason"] == "UET answer reverses source negation"
