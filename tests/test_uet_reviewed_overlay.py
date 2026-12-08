from hashlib import sha256

from campusai.rag.uet_direct import (
    _extract_hsa_conversion_table,
    _try_format_cutoff_with_candidate_score,
    explicit_hsa_score,
    verified_cutoff_priority,
)
from campusai.rag.uet_evidence import _detected_topics, _programme_subject, resolve_admissions_score_revision
from campusai.rag.uet_nlu import try_simple_arithmetic
from scripts.operations.build_uet_index import records


def test_parallel_table_groups_emit_independent_provenanced_rows(tmp_path):
    html = ("<article><table><tr><th>HSA</th><th>A00</th><th>HSA</th><th>A00</th></tr>"
            "<tr><td>99</td><td>25,25</td><td>82</td><td>23,10</td></tr></table></article>").encode()
    digest = sha256(html).hexdigest()
    (tmp_path / digest).write_bytes(html)
    selection = {
        "year": 2024,
        "status": "official",
        "topic": "methods",
        "sha256": digest,
        "url": "https://tuyensinh.uet.vnu.edu.vn/example/",
        "blocks": [{"index": 0, "columns": ["HSA", "A00"], "column_groups": [[0, 1], [2, 3]]}],
    }
    items = records([selection], tmp_path)
    assert len({item["chunk_id"] for item in items}) == 2
    assert {item["metadata"]["column_group"] for item in items} == {0, 1}
    assert {item["metadata"]["source_sha256"] for item in items} == {digest}
    conversion = _extract_hsa_conversion_table(items, 2024)["entries"]
    assert {value: row[0] for value, row in conversion.items()} == {99: "25,25", 82: "23,10"}
    assert not _extract_hsa_conversion_table(items, 2025)["entries"]


def test_score_revision_preserves_decimal_and_preference_without_importing_money():
    history = [{"role": "user", "content": "CN17 năm 2025, điểm xét THPT 25,25/30 và NV2 có đỗ không?"}]
    result = resolve_admissions_score_revision("Nếu tăng lên 26,10, vẫn nguyện vọng như cũ thì sao?", history)
    assert all(token in result for token in ("CN17", "2025", "26,10/30", "THPT", "nguyện vọng 2"))
    assert resolve_admissions_score_revision("Còn 25 triệu thì sao?", history) is None
    assert resolve_admissions_score_revision("Còn điểm 25 của CN8 thì sao?", history) is None


def test_spoken_arithmetic_uses_the_existing_restricted_evaluator():
    assert try_simple_arithmetic("21 chia 7 ra mấy?") == "3"
    assert try_simple_arithmetic("8 nhân 4 cộng 2 bằng bao nhiêu?") == "34"
    assert try_simple_arithmetic("13 chia 0 ra mấy?") is None
    assert try_simple_arithmetic("UET cộng 2 điểm cho 21 chia 7 à?") is None


def test_hsa_number_can_follow_the_method_in_a_separate_clause():
    match = explicit_hsa_score("Tra bảng HSA 2025, em lấy 102 điểm gốc.")
    assert match is not None and match.group(1) == "102"
    assert explicit_hsa_score("Điểm SAT của em là 102 điểm gốc.") is None


def test_citation_request_after_unnamed_programme_is_not_a_new_programme():
    assert _programme_subject("Tóm tắt hai dòng, giữ tiền học đúng ngành kèm nguồn.") == ""


def test_cutoff_compound_rule_requests_only_the_missing_award_and_uses_matching_source():
    source = {"admission_year": 2025, "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/example/"}
    cutoff = {"metadata": {**source, "topic": "cutoff"}, "content": (
        "Mã xét tuyển: CN17 | Ngành đào tạo: Kỹ thuật Robot | Điểm trúng tuyển: 25,25 | Tiêu chí phụ: ĐC<=0,6 & NV<=4"
    )}
    note = {"metadata": {**source, "topic": "cutoff_tiebreak"}, "content": "Quy tắc ưu tiên trong cùng kỳ."}
    wrong_note = {"metadata": {**note["metadata"], "admission_year": 2024}}
    question = "CN17 năm 2025, điểm xét 25,25/30, NV2, có đỗ không?"
    def render(text):
        return _try_format_cutoff_with_candidate_score(
            question=text, effective_question=text, cutoff_row=cutoff, packed_rows=[cutoff],
            all_items=[wrong_note, cutoff, note], english=False,
        )
    reply, selected, _ = render(question)
    assert selected == [cutoff, note]
    assert "điểm cộng thấp hơn" in reply and "nguyện vọng cao hơn" in reply
    assert "bao nhiêu **điểm cộng" in reply and "đáp ứng mốc điểm" not in reply
    for bonus, expected in [("0,2", "thấp hơn"), ("0,6", "bằng"), ("0,9", "cao hơn")]:
        reply, _, _ = render(f"{question} Điểm cộng {bonus}.")
        assert f"**{bonus}**, {expected} mốc điểm cộng" in reply
        assert "bao nhiêu **điểm cộng" not in reply


def test_bonus_only_followup_reuses_prior_total_without_reinterpreting_bonus_as_a_score():
    history = [{"role": "user", "content": "CN17 năm 2025, điểm xét THPT 25,25/30 và NV2 có đỗ không?"}]
    reply = resolve_admissions_score_revision("Điểm cộng của em là 0,5.", history)
    assert all(field in reply for field in ("25,25/30", "điểm cộng 0,5", "nguyện vọng 2", "CN17", "2025"))
    assert resolve_admissions_score_revision("Điểm cộng 0,4 hoặc điểm cộng 0,6.", history) is None


def test_hsa_followup_can_ask_for_pre_bonus_score_without_assigning_a_bonus():
    history = [{"role": "user", "content": "Tra bảng HSA sang A00 của UET năm 2026 với 115 điểm."}]
    reply = resolve_admissions_score_revision("Nếu còn 98 thì quy đổi trước điểm cộng là mấy?", history)
    assert "HSA 98" in reply and "2026" in reply


def test_programme_with_blank_tie_break_field_is_not_exempt_from_general_note():
    meta = {"admission_year": 2024, "canonical_url": "https://tuyensinh.uet.vnu.edu.vn/a/"}
    rule = {"metadata": {**meta, "topic": "cutoff_tiebreak"}, "content": "Ghi chú đã kiểm chứng."}
    cutoff = {"metadata": {**meta, "topic": "cutoff"}, "content": (
        "Mã xét tuyển: CN17 | Ngành đào tạo: Kỹ thuật Robot | Điểm trúng tuyển: 25,50"
    )}
    question = "Tiêu chí phụ của CN17 là gì?"
    response, rows = verified_cutoff_priority(question, [rule, cutoff], year=2024, subject_hint="CN17", english=False)
    assert rows == [cutoff, rule] and "để trống" in response and "điểm cộng thấp hơn" in response
    assert verified_cutoff_priority(question, [rule, cutoff], year=2023, subject_hint="CN17", english=False) is None
    assert _detected_topics("Tiêu chí phụ và học phí của CN17?") == {"cutoff", "tuition"}
