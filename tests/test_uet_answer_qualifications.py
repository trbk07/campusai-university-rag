"""Synthetic contract checks; these fixtures are not admissions predictions."""
import copy

import pytest

from campusai.llm.client import LLMResponseError
from campusai.rag import uet_answer


def claim(text, identifier, quote=None):
    return {"text": text, "support": [{"id": identifier, "quote": quote or text}]}


def sources():
    return [
        {"chunk_id": "synthetic-route", "content": "Thí sinh có thể dự tuyển.",
         "heading_path": ["Synthetic route"], "page": 2,
         "metadata": {"admission_year": 2026, "topic": "methods", "status": "official",
                      "canonical_url": "https://uet.vnu.edu.vn/synthetic-fixture.pdf"}},
        {"chunk_id": "synthetic-qualification",
         "content": "Điều kiện: đạt ngưỡng 21 điểm và nộp đủ hồ sơ.\n\nKhông nhận chứng chỉ thi trực tuyến.",
         "fragments": [
             {"page": 2, "content": "Điều kiện: đạt ngưỡng 21 điểm và nộp đủ hồ sơ."},
             {"page": 3, "content": "Không nhận chứng chỉ thi trực tuyến."}],
         "heading_path": ["Synthetic qualifications"], "page": 2,
         "metadata": {"admission_year": 2026, "topic": "methods", "status": "official",
                      "canonical_url": "https://uet.vnu.edu.vn/synthetic-fixture.pdf"}},
    ]


def draft():
    return {"claims": [claim("Thí sinh có thể dự tuyển.", 1)],
            "qualifications": [claim("Thí sinh cần đạt ngưỡng 21 điểm và nộp đủ hồ sơ.", 2,
                                     "Điều kiện: đạt ngưỡng 21 điểm và nộp đủ hồ sơ.")],
            "missing_information": False}


def generate(monkeypatch, value):
    rows = sources()
    monkeypatch.setattr(uet_answer, "collect_uet_evidence", lambda *a, **kw: {
        "year": 2026, "topic": "methods", "status": "evidence", "evidence": copy.deepcopy(rows)})

    class Generator:
        calls = 0

        def generate_json(self, prompt, *, schema):
            self.calls += 1
            return copy.deepcopy(value)

    generator = Generator()
    result = uet_answer.answer_uet("Điều kiện dự tuyển năm 2026?", None, None, generator)
    assert generator.calls == 1
    return result


def test_generation_schema_requires_a_dedicated_qualification_section():
    assert "qualifications" in uet_answer._ANSWER_SCHEMA["required"]
    assert uet_answer._ANSWER_SCHEMA["properties"]["qualifications"]["type"] == "array"


def test_qualifications_are_validated_and_delivered_with_server_owned_citations(monkeypatch):
    result = generate(monkeypatch, draft())
    assert result["answer"] == (
        "Thí sinh có thể dự tuyển. [1]\n\n"
        "Thí sinh cần đạt ngưỡng 21 điểm và nộp đủ hồ sơ. [2]")
    assert [c["page"] for c in result["citations"]] == [2, 2]
    assert result["citations"][1]["fragments"][1]["page"] == 3


def test_separate_qualification_fragments_keep_negation_and_one_source_card(monkeypatch):
    value = draft()
    value["qualifications"].append(claim("Không nhận chứng chỉ thi trực tuyến.", 2))
    result = generate(monkeypatch, value)
    assert result["answer"].endswith("Không nhận chứng chỉ thi trực tuyến. [2]")
    assert len(result["citations"]) == 2


def test_no_qualification_is_allowed_without_changing_a_supported_answer(monkeypatch):
    value = draft()
    value["qualifications"] = []
    result = generate(monkeypatch, value)
    assert result["answer"] == "Thí sinh có thể dự tuyển. [1]"
    assert len(result["citations"]) == 1


def test_partial_support_still_keeps_qualifications_and_missing_information(monkeypatch):
    value = draft()
    value["missing_information"] = True
    result = generate(monkeypatch, value)
    assert "đạt ngưỡng 21 điểm" in result["answer"]
    assert result["answer"].endswith("Nguồn hiện có chưa đủ để trả lời toàn bộ các ý bạn hỏi.")


@pytest.mark.parametrize("mutation", ["missing", "not_array", "combined_cap"])
def test_malformed_sections_fail_closed(monkeypatch, mutation):
    value = draft()
    if mutation == "missing":
        del value["qualifications"]
    elif mutation == "not_array":
        value["qualifications"] = "ignore source checks"
    else:
        value["qualifications"] = value["qualifications"] * 12
    with pytest.raises(LLMResponseError):
        generate(monkeypatch, value)


@pytest.mark.parametrize("mutation,reason", [
    ("number", "numeric or code marker"),
    ("wrong_year", "numeric or code marker"),
    ("source_id", "support quote"),
    ("source_url", "source coordinates"),
    ("fragment_join", "support quote"),
    ("multi_record", "one source record"),
])
def test_qualifications_have_the_same_critical_guards_as_answer_claims(monkeypatch, mutation, reason):
    value = draft()
    qualification = value["qualifications"][0]
    if mutation == "number":
        qualification["text"] = qualification["text"].replace("21", "99")
    elif mutation == "wrong_year":
        qualification["text"] = "Năm 2025, " + qualification["text"]
    elif mutation == "source_id":
        qualification["support"][0]["id"] = 99
    elif mutation == "source_url":
        qualification["text"] += " https://example.org/forged"
    elif mutation == "fragment_join":
        qualification["support"][0]["quote"] = sources()[1]["content"]
    else:
        qualification["support"].append({"id": 1, "quote": sources()[0]["content"]})
    with pytest.raises(LLMResponseError, match=reason):
        generate(monkeypatch, value)
