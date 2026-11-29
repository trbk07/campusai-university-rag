"""Metamorphic controls across synthetic rows; no gold, provider or new rules."""
from copy import deepcopy

import pytest

from campusai.llm.client import LLMResponseError
from campusai.rag.uet_grounded import validate_grounded_response


@pytest.fixture(params=[
    ("CN3", "CN17", 2023, 160, "23.25", "26.5", "E7", "E19"),
    ("CN22", "CN31", 2025, 240, "18.75", "29.25", "E12", "E87"),
    ("CN44", "CN56", 2026, 375, "21.5", "24.75", "E101", "E202"),
])
def sample(request):
    code, other, year, quota, threshold, other_threshold, key, other_key = request.param
    rows = {
        key: {"content": f"{code} | Chỉ tiêu: {quota} | Ngưỡng đầu vào: {threshold} điểm",
              "metadata": {"admission_year": year}},
        other_key: {"content": f"{other} | Ngưỡng đầu vào: {other_threshold} điểm",
                    "metadata": {"admission_year": year}},
    }
    return code, other, year, quota, threshold, other_threshold, key, other_key, rows


def response(answer, *ids):
    return {"status": "answered", "answer_vi": answer,
            "cited_evidence_ids": list(ids), "missing_scope_note": ""}


def test_valid_clauses_survive_programme_value_year_and_evidence_id_changes(sample):
    code, other, year, quota, threshold, value, key, other_key, rows = sample
    value = response(f"Năm {year}, {code} có {quota} chỉ tiêu [{key}]. "
                     f"Ngưỡng đầu vào {code} là {threshold.replace('.', ',')} điểm [{key}]. "
                     f"Ngưỡng đầu vào {other} là {value} điểm [{other_key}].", key, other_key)
    assert validate_grounded_response(value, rows)
    renamed = deepcopy(value)
    renamed["answer_vi"] = renamed["answer_vi"].replace(f"[{key}]", "[E801]").replace(f"[{other_key}]", "[E905]")
    renamed["cited_evidence_ids"] = ["E801", "E905"]
    assert validate_grounded_response(renamed, {"E801": rows[key], "E905": rows[other_key]})


@pytest.mark.parametrize("mutation", ["row", "slot", "metric", "unit", "year", "uncited"])
def test_critical_mutations_fail_across_unrelated_synthetic_values(sample, mutation):
    code, other, year, quota, threshold, other_threshold, key, other_key, rows = sample
    statements = {
        "row": f"Ngưỡng đầu vào {code} là {other_threshold} điểm [{key}].",
        "slot": f"{code} có {threshold} chỉ tiêu [{key}].",
        "metric": f"Điểm trúng tuyển {code} là {threshold} điểm [{key}].",
        "unit": f"Ngưỡng đầu vào {code} là {threshold} đồng [{key}].",
        "year": f"Năm {year + 1}, {code} có {quota} chỉ tiêu [{key}].",
        "uncited": f"{code} có {quota} chỉ tiêu [{key}] và {other} có ngưỡng đầu vào {other_threshold} điểm.",
    }
    with pytest.raises(LLMResponseError):
        validate_grounded_response(response(statements[mutation], key), rows)


@pytest.mark.parametrize("subject", ["IELTS thi online", "chứng chỉ chưa xác minh", "hồ sơ thiếu minh chứng"])
def test_polarity_control_requires_matching_record_and_preserves_the_negative(subject):
    rows = {"E73": {"content": f"Không chấp nhận {subject}.", "metadata": {"admission_year": 2026}}}
    assert validate_grounded_response(response(f"Không chấp nhận {subject} [E73].", "E73"), rows)
    with pytest.raises(LLMResponseError, match="reverses source negation"):
        validate_grounded_response(response(f"Chấp nhận {subject} [E73].", "E73"), rows)
