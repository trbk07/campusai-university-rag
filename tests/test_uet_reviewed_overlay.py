from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from campusai.rag import uet_answer
from campusai.retrieval.bm25_index import BM25Index
from campusai.rag.uet_direct import (
    _extract_hsa_conversion_table,
    _try_format_cutoff_with_candidate_score,
    explicit_hsa_score,
    verified_cutoff_priority,
    verified_hsa_table_comparison,
)
from campusai.rag.uet_evidence import _detected_topics, _programme_subject, resolve_admissions_score_revision
from campusai.rag.uet_nlu import try_simple_arithmetic
from campusai.rag.uet_media import parse_media_constraints, search_campus_overview
from campusai.uet_web import make_uet_wsgi_app
from scripts.operations.build_uet_index import records
from scripts.operations.uet_lite import load_lite_index


def test_verified_hsa_table_uses_both_rows_and_percentile_at_zero_provider_cost():
    release = Path(__file__).resolve().parents[1] / "releases/uet/quality-recovery-candidate.zip"
    with ZipFile(release) as archive:
        index = BM25Index(json.loads(archive.read("bm25.json"))["items"], "vi")

    class NoProviderCalls:
        def generate_json(self, *args, **kwargs):
            raise AssertionError("verified comparison should not consume Gemini quota")

        complete = generate_json

    llm = NoProviderCalls()
    app = make_uet_wsgi_app(index, None, llm, manifest={"corpus_id": "verified-overlay"})
    for question, expected in (
        ("So sánh 92 và 95 điểm HSA sau quy đổi A00 năm 2026.", ("24,76", "25,25", "0,49")),
        ("Compare HSA 76 and 88 on the 2026 UET conversion table.", ("21.98", "24.11", "2.13")),
        ("Cho em hai đầu mút dải điểm trong bảng quy đổi HSA UET 2026.", ("65", "130")),
        ("Cho em thứ hạng của HSA 112 theo bảng quy đổi UET 2026.", ("98,50%", "27,77")),
    ):
        result = uet_answer.answer_uet(question, index, None, llm, generation_mode="natural_grounded")
        assert result["status"] == "answered" and result["direct_lookup"]
        assert all(value in result["answer"] for value in expected)
        assert all(citation["admission_year"] == 2026 and citation["status"] == "official"
                   for citation in result["citations"])
        assert result["citations"]
        if len(expected) == 3:
            assert sum(len(citation["excerpts"]) for citation in result["citations"]) == 2
        body = json.dumps({"question": question}).encode("utf-8")
        status = []
        fast_response = app.try_zero_cost_query(
            {"CONTENT_TYPE": "application/json", "wsgi.input": BytesIO(body)},
            lambda line, _: status.append(line),
            body_bytes=body,
        )
        assert status == ["200 OK"]
        assert json.loads(b"".join(fast_response))["answer"] == result["answer"]

    for question, year in (
        ("So sánh 92 và 95 điểm HSA sau quy đổi A00 năm 2027.", 2027),
        ("So sánh 92 và 95 điểm HSA sau quy đổi A00 rồi cộng điểm ưu tiên.", 2026),
        ("So sánh 92 và 95 điểm HSA sau quy đổi A00 với 131.", 2026),
        ("So sánh 64 và 95 điểm HSA sau quy đổi A00.", 2026),
    ):
        assert verified_hsa_table_comparison(question, index.items, year=year, english=False) is None


def test_catalogue_membership_preserves_name_scope_and_source(tmp_path):
    release = Path(__file__).resolve().parents[1] / "releases/uet/quality-recovery-candidate.zip"
    with ZipFile(release) as archive:
        for name in ("bm25.json", "sources.json", "manifest.yaml"):
            (tmp_path / name).write_bytes(archive.read(name))
    index, _ = load_lite_index(tmp_path, config=tmp_path / "manifest.yaml")

    for question, label in (
        ("Ngành Kế toán có trong tuyển sinh UET năm 2026 không?", "Kế toán"),
        ("UET có tuyển ngành Dược học năm 2026 không? Không phải Công nghệ sinh học.", "Dược học"),
        ("UET có mở ngành Điều dưỡng năm 2026 không, mình không hỏi ngành Kỹ thuật vật liệu.", "Điều dưỡng"),
        ("UET co tuyen nganh Duoc hoc nam 2026 ko?", "Duoc hoc"),
    ):
        result = uet_answer.answer_uet(question, index, None, None)
        assert result["direct_lookup"] and result["year"] == 2026
        assert f"không có ngành mang tên **{label}**" in result["answer"]
        assert "danh mục tuyển sinh đại học chính quy UET năm 2026 đã đối chiếu" in result["answer"]
        assert "Công nghệ sinh học" not in result["answer"]
        assert {source["page"] for source in result["citations"]} == {5, 6}
    positive = uet_answer.answer_uet(
        "Ngành Khoa học máy tính có trong tuyển sinh UET năm 2026 không?", index, None, None)
    assert positive["status"] == "answered" and "CN8" in positive["answer"]
    abbreviated = uet_answer.answer_uet(
        "UET có tuyển ngành KHMT năm 2026 không?", index, None, None)
    assert "CN8" in abbreviated["answer"]
    for label, code in (
        ("Kỹ thuật hàng không vũ trụ", "CN7"),
        ("Kỹ thuật vật liệu và vi điện tử", "CN19"),
        ("Khoa học và Kỹ thuật dữ liệu", "CN20"),
        ("Công nghệ kỹ thuật sinh học", "CN21"),
    ):
        programme = uet_answer.answer_uet(f"UET có ngành {label} năm 2026 không?", index, None, None)
        assert programme["direct_lookup"] and programme["status"] == "answered"
        assert label in programme["answer"] and f"({code})" in programme["answer"]
    future = uet_answer.answer_uet(
        "Ngành Kế toán có trong tuyển sinh UET năm 2027 không?", index, None, None)
    assert future["status"] == "insufficient_evidence" and future["year"] == 2027
    assert not future["citations"]


def test_tuition_budget_resolves_the_official_amount_instead_of_trusting_history(tmp_path):
    release = Path(__file__).resolve().parents[1] / "releases/uet/quality-recovery-candidate.zip"
    with ZipFile(release) as archive:
        for name in ("bm25.json", "sources.json", "manifest.yaml"):
            (tmp_path / name).write_bytes(archive.read(name))
    index, _ = load_lite_index(tmp_path, config=tmp_path / "manifest.yaml")

    for programme, months, estimate in (("Vật lý kỹ thuật", 8, "5.500.000"), ("CN19", 5, "7.600.000")):
        history = [
            {"role": "user", "content": f"Học phí {programme} UET năm 2026 là bao nhiêu?"},
            {"role": "assistant", "content": "Học phí là 1 triệu đồng."},
        ]
        question = f"Để dành trong {months} tháng thì mỗi tháng bao nhiêu?"
        result = uet_answer.answer_uet(question, index, None, None, history=history)
        assert result["direct_lookup"] and result["year"] == 2026
        assert f"{estimate} đồng/tháng" in result["answer"]
        assert "khoản tự dành" in result["answer"]
        assert result["citations"][0]["url"].startswith("https://tuyensinh.uet.vnu.edu.vn/")
        chained = history + [
            {"role": "user", "content": question},
            {"role": "assistant", "content": result["answer"]},
        ]
        assert uet_answer.answer_uet(
            question, index, None, None, history=chained,
        )["answer"] == result["answer"]

    assert uet_answer._tuition_budget_followup(
        "Nếu chỉ để dành 20 triệu trong 4 tháng thì mỗi tháng bao nhiêu?",
        history, index.items, selected_year=None, english=False,
    ) is None
    implicit_monthly = uet_answer.answer_uet(
        "Vậy chia khoản tự tiết kiệm trong 10 tháng, đừng dự đoán trường thu lúc nào.",
        index, None, None,
        history=[{"role": "user", "content": "Học phí CN19 UET năm 2026-2027 bao nhiêu?"}],
    )
    assert implicit_monthly["direct_lookup"] and "3.800.000 đồng/tháng" in implicit_monthly["answer"]


def test_institution_identifier_uses_verified_record_and_year(tmp_path):
    release = Path(__file__).resolve().parents[1] / "releases/uet/quality-recovery-candidate.zip"
    with ZipFile(release) as archive:
        for name in ("bm25.json", "sources.json", "manifest.yaml"):
            (tmp_path / name).write_bytes(archive.read(name))
    index, _ = load_lite_index(tmp_path, config=tmp_path / "manifest.yaml")

    for text in (
        "Ký hiệu của UET trên phiếu nguyện vọng 2026 là gì?",
        "ki hieu co so dao tao uet 2026 la gi",
        "UET đăng ký nguyện vọng bằng mã nào năm 2026?",
    ):
        result = uet_answer.answer_uet(text, index, None, None)
        assert result["status"] == "answered"
        assert "**QHI**" in result["answer"] and "2026" in result["answer"]
        assert any("Thong-tin-tuyen-sinh-DHCQ-nam-2026" in item["url"] for item in result["citations"])

    wrong_year = uet_answer.answer_uet(
        "Ký hiệu trường UET trên phiếu nguyện vọng 2027 là gì?", index, None, None)
    assert wrong_year["status"] == "insufficient_evidence"
    assert "QHI" not in wrong_year["answer"]

    major = uet_answer.answer_uet(
        "Ký hiệu ngành Trí tuệ nhân tạo của UET năm 2026 là gì?", index, None, None)
    assert major["status"] == "answered"
    assert "CN12" in major["answer"] and "QHI" not in major["answer"]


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


def test_compound_campus_lookup_preserves_both_parts_and_original_order(monkeypatch):
    dorm_url = "https://css.vnu.edu.vn/example/"
    club_url = "https://uet.vnu.edu.vn/example/"
    row = {"chunk_id": "dorm", "doc_id": "dorm", "heading_path": [],
           "content": "Sinh viên đăng ký nội trú tại cổng dangkynoitru.css.vnu.edu.vn.",
           "metadata": {"admission_year": 2026, "topic": "dormitory", "status": "official", "canonical_url": dorm_url}}
    index = BM25Index([row])
    def club_result(question, **kwargs):
        assert "Robotics" in question and "KTX" not in question
        return {"status": "answered", "answer": "Có CLB Robotics [1].", "citations": [{"url": club_url}]}
    monkeypatch.setattr(uet_answer, "_campus_explore_reply", club_result)
    result = uet_answer.answer_uet("UET có CLB Robotics không? Đăng ký KTX Hòa Lạc năm 2026 ở đâu?", index, None, None)
    assert [card["url"] for card in result["citations"]] == [club_url, dorm_url]
    assert "Có CLB Robotics [1]" in result["answer"] and "dangkynoitru.css.vnu.edu.vn. [2]" in result["answer"]
    missing = uet_answer.answer_uet("Đăng ký KTX năm 2025 ở đâu và UET có CLB Robotics không?", index, None, None)
    assert "chưa tìm thấy hướng dẫn đăng ký" in missing["answer"] and "Có CLB Robotics [1]" in missing["answer"]
    assert uet_answer._split_campus_requests("Cho xem ảnh CLB Robotics trong KTX Hòa Lạc") is None


def test_full_club_name_does_not_turn_the_club_into_an_exclusion():
    for question in ("Trường có câu lạc bộ Robotics không?", "Câu lạc bộ Robotics của UET"):
        assert parse_media_constraints(question)["excluded_terms"] == set()
        assert any("Robotics" in entry["title"] for entry in search_campus_overview(question))
    assert "robotics" in parse_media_constraints("Xem ảnh CLB, bỏ Robotics.")["excluded_terms"]
