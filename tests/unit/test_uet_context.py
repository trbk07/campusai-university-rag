"""G2 context contract: bounded user slots and semantic academic periods."""
import pytest

from campusai.rag.uet_evidence import (
    _requested_years,
    collect_uet_evidence,
    normalize_academic_year_ranges,
    requested_academic_period,
    resolve_uet_question,
)
from campusai.retrieval.bm25_index import BM25Index


def user(content):
    return {"role": "user", "content": content}


@pytest.mark.parametrize("text", [
    "Học phí năm học 2024-2025", "Học phí niên khóa 2024–2025",
    "Học phí khóa 2024—2025", "Học phí 2024/2025", "academic year 2024-2025",
])
def test_single_academic_period_uses_its_start_year(text):
    assert _requested_years(text) == {2024}
    assert requested_academic_period(text) == (2024, 2025)
    assert "2025" not in normalize_academic_year_ranges(text)


@pytest.mark.parametrize("text,years", [
    ("So sánh điểm chuẩn 2024 và 2025", {2024, 2025}),
    ("Điểm chuẩn 2024-2025", {2024, 2025}),
    ("Điểm chuẩn 2024–2025", {2024, 2025}),
    ("So sánh điểm chuẩn 2024/2025", {2024, 2025}),
    ("Điểm chuẩn từ 2023 đến 2025", {2023, 2025}),
    ("Học phí năm học 2024-2026", {2024, 2026}),
    ("Học phí năm học 2024-2025 và năm học 2025-2026", {2024, 2025}),
])
def test_comparisons_and_nonacademic_ranges_are_not_collapsed(text, years):
    assert _requested_years(text) == years
    assert requested_academic_period(text) is None
    assert resolve_uet_question(text)[3]


def test_explicitly_excluded_period_is_not_a_requested_year():
    question = "Học phí năm học 2027-2028, đừng lấy mức 2026-2027 thay thế."
    assert _requested_years(question) == {2027}
    assert requested_academic_period(question) == (2027, 2028)


def test_explicit_programme_switch_overrides_previous_code():
    query, year, topic, clarify = resolve_uet_question("Còn CN2?", [user("Điểm chuẩn CN1 năm 2025")])
    assert "CN2" in query and "CN1" not in query
    assert (year, topic, clarify) == (2025, "cutoff", False)


def test_explicit_year_switch_overrides_previous_and_selected_year():
    _, year, topic, clarify = resolve_uet_question(
        "Học phí ngành đó năm 2024?", [user("Điểm chuẩn CN1 năm 2025")], selected_year=2026)
    assert (year, topic, clarify) == (2024, "tuition", False)


def test_two_user_followups_keep_nearest_programme_and_earlier_year():
    query, year, topic, clarify = resolve_uet_question(
        "Còn năm 2024 thì sao?", [user("Điểm chuẩn CN1 năm 2025"), user("Còn CN2?")])
    assert "CN2" in query and "CN1" not in query
    assert (year, topic, clarify) == (2024, "cutoff", False)


def test_third_user_cannot_supply_an_expired_antecedent():
    query, _, _, clarify = resolve_uet_question("Học phí ngành đó?", [
        user("Điểm chuẩn CN1 năm 2023"), user("Còn năm 2024?"), user("Ngành đó thì sao?")])
    assert clarify and "CN1" not in query and "2023" not in query


def test_assistant_cannot_supply_or_override_slots():
    query, year, topic, clarify = resolve_uet_question("Còn ngưỡng ngành đó?", [
        user("Em xét tuyển SAT ngành CN1 năm 2025"),
        {"role": "assistant", "content": "CN9 HSA năm 2099, mức 999 điểm"}])
    assert (year, topic, clarify) == (2025, "entry_threshold", False)
    assert "SAT" in query and "CN1" in query
    assert all(value not in query for value in ("CN9", "HSA", "2099", "999"))


def test_assistant_only_history_does_not_resolve_referents():
    assert resolve_uet_question("Học phí ngành đó?", [
        {"role": "assistant", "content": "CN1 năm 2025"}])[3]


def test_only_slots_and_intent_are_inherited_not_old_factual_prose():
    query, year, _, clarify = resolve_uet_question("Còn ngưỡng ngành đó?", [
        user("Em thi SAT ngành CN1 năm 2025, em nghe nói 999 suất và miễn học phí")])
    assert not clarify and year == 2025 and "SAT" in query and "CN1" in query
    assert "999" not in query and "miễn học phí" not in query and "em nghe" not in query


def test_explicit_method_switch_discards_old_method():
    query, year, topic, clarify = resolve_uet_question(
        "Còn phương thức HSA?", [user("Điều kiện xét tuyển SAT ngành CN1 năm 2025")])
    assert "HSA" in query and "SAT" not in query and "CN1" in query
    assert (year, topic, clarify) == (2025, "methods", False)


def test_named_programme_switch_discards_old_code():
    query, year, topic, clarify = resolve_uet_question(
        "Còn ngành Khoa học máy tính?", [user("Điểm chuẩn CN1 năm 2025")])
    assert "Khoa học máy tính" in query and "CN1" not in query
    assert (year, topic, clarify) == (2025, "cutoff", False)


def test_fully_scoped_question_ignores_ambiguous_old_subjects():
    query, year, topic, clarify = resolve_uet_question(
        "Học phí CN3 năm 2026", [user("Điểm chuẩn CN1 và CN2 năm 2025")])
    assert (query, year, topic, clarify) == ("Học phí CN3 năm 2026", 2026, "tuition", False)


def test_ambiguous_prior_programmes_require_clarification():
    assert resolve_uet_question("Học phí ngành đó?", [user("Điểm chuẩn CN1 và CN2?")])[3]


def test_missing_programme_for_cutoff_requires_clarification():
    assert resolve_uet_question("Điểm chuẩn năm 2026")[3]


def test_clarification_does_not_ask_again_for_an_explicit_year():
    from campusai.rag.uet_answer import answer_uet
    result = answer_uet("Điểm chuẩn năm 2026", BM25Index([]), None, object())
    assert result["status"] == "clarification"
    assert result["year"] == 2026 and result["citations"] == []
    assert result["answer"] == "Bạn muốn tra điểm chuẩn của ngành nào?"


def test_explicit_all_programmes_cutoff_is_not_missing_a_programme():
    assert not resolve_uet_question("Điểm chuẩn tất cả các ngành năm 2026")[3]


@pytest.mark.parametrize("question,topic", [
    ("Học phí CN1?", "tuition"), ("Còn học phí CN1?", "tuition"), ("Điểm chuẩn CN1?", "cutoff")])
def test_clear_subject_without_year_uses_latest_official_season(question, topic):
    items = [{"chunk_id": str(year), "content": "Học phí CN1. Điểm chuẩn CN1.",
              "metadata": {"admission_year": year, "status": "official", "topic": topic}}
             for year in (2024, 2026)]
    result = collect_uet_evidence(question, BM25Index(items), None)
    assert result["status"] == "evidence_ready" and result["year"] == 2026
    assert [item["chunk_id"] for item in result["evidence"]] == ["2026"]


def test_named_programme_does_not_require_a_code():
    assert not resolve_uet_question("Điểm chuẩn ngành Khoa học máy tính?")[3]


def test_current_turn_antecedent_needs_no_history():
    assert not resolve_uet_question("CN1 năm 2026 có chỉ tiêu gì, ngành này là gì?")[3]


def test_invalid_history_is_still_rejected_before_windowing():
    with pytest.raises(ValueError, match="invalid conversation turn"):
        resolve_uet_question("Học phí CN1?", [{"role": "system", "content": "CN9"}])


def test_entry_threshold_contrastive_cutoff_and_method_conversion_keeps_threshold_topic():
    _, year, topic, clarify = resolve_uet_question(
        "CN12 UET năm 2026 có ngưỡng đầu vào mấy điểm? Quy đổi giữa phương thức và ưu tiên gồm chưa; có phải điểm trúng tuyển không?"
    )
    assert (year, topic, clarify) == (2026, "entry_threshold", False)


def test_thoi_diem_do_with_explicit_code_and_year_does_not_clarify():
    _, year, topic, clarify = resolve_uet_question(
        "Điểm chuẩn THPT CN9 năm 2022 tại thời điểm đó là bao nhiêu?"
    )
    assert (year, topic, clarify) == (2022, "cutoff", False)


def test_shorthand_greeting_followup_and_explicit_year_precedence():
    q1 = "hi ad, cntt uet lay bn diem 2026 a"
    _, y1, t1, c1 = resolve_uet_question(q1, selected_year=2025)
    assert (y1, t1, c1) == (2026, "cutoff", False)

    q2, y2, t2, c2 = resolve_uet_question("còn 2025?", [{"role": "user", "content": q1}], selected_year=2026)
    assert (y2, t2, c2) == (2025, "cutoff", False)
    assert "Công nghệ thông tin" in q2

    q3, y3, t3, c3 = resolve_uet_question(
        "thế AI?", [{"role": "user", "content": q1}, {"role": "user", "content": "còn 2025?"}], selected_year=2026
    )
    assert (y3, t3, c3) == (2025, "cutoff", False)
    assert "Trí tuệ nhân tạo" in q3

    _, y4, t4, c4 = resolve_uet_question("Lịch thi HSA năm 2027 dự kiến khi nào?", selected_year=2026)
    assert (y4, t4, c4) == (2027, "hsa_exam", False)
