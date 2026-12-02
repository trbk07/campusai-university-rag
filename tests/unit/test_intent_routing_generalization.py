"""Regression coverage for intent routing without LLM NLU."""

import pytest

from campusai.rag.uet_answer import answer_uet
from campusai.rag.uet_evidence import resolve_uet_question
from campusai.rag.uet_intent import classify_semantic_intent


@pytest.mark.parametrize(
    ("question", "route_context"),
    [
        ("Học ngành công nghệ thì nên dùng laptop Windows hay MacBook hơn?", {}),
        ("Sinh viên IT nên mua laptop RAM bao nhiêu?", {}),
        ("mua laptop gì để học lập trình?", {}),
        ("Cấu hình máy để học Công nghệ thông tin năm 2025", {"has_programme": True, "has_year": True}),
        ("Nên dùng phần mềm nào để luyện lập trình?", {}),
        ("Học CNTT ở UET nên dùng laptop gì?", {"has_programme": True}),
    ],
)
def test_study_tool_questions_route_to_general_advice(question, route_context):
    result = classify_semantic_intent(question, **route_context)

    assert result["kind"] == "meta"
    assert result["intent"] in {"general_knowledge", "career_advisory"}


@pytest.mark.parametrize(
    ("question", "expected_topic"),
    [
        ("cho e hoi ma truong uet la gi", "applications"),
        ("diem chuan cn8 2025", "cutoff"),
        ("diem chuan cntt 2025", "cutoff"),
        ("Học phí đã bao gồm laptop chưa?", "tuition"),
        ("Nên dùng laptop nào để xét tuyển vào UET?", "methods"),
        ("Chỉ tiêu tuyển sinh ngành CN1", "programmes"),
    ],
)
def test_explicit_admissions_queries_keep_their_topic(question, expected_topic):
    result = classify_semantic_intent(question)

    assert result["kind"] == "admissions"
    assert result["intent"] == expected_topic


@pytest.mark.parametrize("question", ["CN12 học những môn gì?", "ngành CN1 học những gì?"])
def test_curriculum_questions_do_not_trigger_quota_lookup(question):
    result = classify_semantic_intent(question, has_programme=True)
    _, _, curriculum_topic, _ = resolve_uet_question(question)
    _, _, quota_topic, _ = resolve_uet_question("Chỉ tiêu CN12 là bao nhiêu?")

    assert result["kind"] == "admissions"
    assert result["intent"] is None
    assert curriculum_topic is None
    assert quota_topic == "programmes"


def test_device_question_uses_general_fallback_without_llm():
    result = answer_uet(
        "Học ngành công nghệ thì nên dùng laptop Windows hay MacBook hơn?",
        bm25=None,
        dense=None,
        llm=None,
    )

    assert result["policy_reason"] == "general_knowledge"
    assert result["topic"] is None
    assert result["citations"] == []
