from campusai.retrieval.bm25_index import BM25Index
from campusai.rag.uet_evidence import collect_uet_evidence
from campusai.retrieval.dense_index import DenseIndex
from campusai.retrieval.uet import retrieve_uet


def test_season_boundaries_and_provisional_hsa_scope():
    items = [
        {
            "chunk_id": str(year),
            "content": content,
            "metadata": {"admission_year": year, "topic": topic, "status": status},
        }
        for year, topic, status, content in [
            (2025, "cutoff", "official", "Điểm trúng tuyển"),
            (2026, "cutoff", "official", "Điểm trúng tuyển"),
            (2027, "hsa_exam", "provisional", "Định hướng HSA"),
        ]
    ]
    bm25 = BM25Index(items, "vi")
    dense = DenseIndex()
    dense.build(items)
    assert retrieve_uet("Điểm trúng tuyển", bm25, dense) == [items[1]]
    assert retrieve_uet("Điểm trúng tuyển", bm25, dense, year=2025) == [items[0]]
    assert retrieve_uet("HSA", bm25, dense, year=2027) == []
    assert retrieve_uet("HSA", bm25, dense, year=2027, topic="hsa_exam") == [items[2]]

    selection = collect_uet_evidence("Điểm chuẩn các ngành năm 2025", bm25, dense, selected_year=2026)
    assert selection["evidence"] == [items[0]]
    assert collect_uet_evidence("Điểm chuẩn 2025 và 2026", bm25, dense)["status"] == "clarification"
    assert collect_uet_evidence("Học phí năm học 2026–2027", bm25, dense)["year"] == 2026
    assert collect_uet_evidence("Điểm HSA năm 2027", bm25, dense)["status"] == "insufficient_evidence"
    assert collect_uet_evidence("Định hướng kỳ thi HSA 2027", bm25, dense)["evidence"] == [items[2]]


def test_certificate_and_subject_combination_scope():
    from campusai.rag.uet_evidence import _scope

    assert _scope("Năm 2026 tổ hợp A02 áp dụng cho các ngành nào?", None) == (2026, "methods")
    assert _scope("UET quy đổi IELTS Academic 6.0 năm 2026?", None) == (2026, "methods")
    assert _scope("TOEFL iBT 88-95 được quy đổi thế nào năm 2026?", None) == (2026, "methods")
    assert _scope("IELTS 2026", None) == (2026, None)
    assert _scope("Quy đổi IELTS 2025 và 2026", None) == (None, None)


def test_unrecognized_paraphrase_reaches_authorized_retrieval():
    items = [{"chunk_id": "scholarship", "content": "Học bổng cho tân sinh viên",
              "metadata": {"admission_year": 2026, "topic": "scholarships", "status": "official"}}]
    dense = DenseIndex()
    dense.build(items)
    result = collect_uet_evidence("Em có thể nhận hỗ trợ tài chính gì?", BM25Index(items), dense)
    assert result["status"] == "evidence_ready"
    assert result["evidence"] == items


def test_scholarship_and_contact_hints_do_not_hide_joint_tuition_requests():
    from campusai.rag.uet_evidence import _scope

    assert _scope("Học bổng năm 2026", None) == (2026, "scholarships")
    assert _scope("Email liên hệ tuyển sinh", None) == (None, "contact")
    assert _scope("Học phí và học bổng năm học 2026–2027", None) == (2026, None)


def test_academic_year_is_one_period_and_excluded_years_do_not_override_target():
    from campusai.rag.uet_evidence import _scope, requested_academic_period

    question = "Học phí năm học 2027-2028, đừng lấy mức 2026-2027 thay thế."
    assert _scope(question, None) == (2027, "tuition")
    assert requested_academic_period(question) == (2027, 2028)
    assert _scope("Học phí năm học 2026–2027", None) == (2026, "tuition")
    assert _scope("Học phí so sánh năm học 2026–2027 và 2027–2028", None) == (None, None)


def test_followups_preserve_user_slots_and_explicit_switches():
    from campusai.rag.uet_evidence import resolve_uet_question

    history = [{"role": "user", "content": "Điểm chuẩn CN1 năm 2025"},
               {"role": "assistant", "content": "CN9 năm 2099"}]
    query, year, topic, clarify = resolve_uet_question("Còn CN2?", history, selected_year=2026)
    assert not clarify and year == 2025 and topic == "cutoff"
    assert "CN2" in query and "CN1" not in query and "CN9" not in query
    query, year, topic, clarify = resolve_uet_question("Học phí ngành đó năm 2026?", history)
    assert not clarify and year == 2026 and topic == "tuition" and "CN1" in query
    history.append({"role": "user", "content": "Còn CN2?"})
    query, year, topic, clarify = resolve_uet_question("Còn năm 2024 thì sao?", history)
    assert not clarify and year == 2024 and topic == "cutoff" and "CN2" in query and "CN1" not in query
    query, year, topic, clarify = resolve_uet_question("Còn ngành trí tuệ nhân tạo?", history)
    assert "CN2" not in query and "CN1" not in query and topic == "cutoff"
    assert resolve_uet_question("Ngành đó thì sao?")[3]
    assert resolve_uet_question("Học phí ngành đó?", [{"role": "user", "content": "Điểm chuẩn CN1 và CN2?"}])[3]
    assert not resolve_uet_question("Học phí CN3 năm 2026", history)[3]


def test_same_turn_antecedents_and_scoped_questions_do_not_require_history():
    from campusai.rag.uet_evidence import resolve_uet_question

    question = ("Trong danh sách UET tuyển năm 2026, CN10 ứng với ngành gì, mã ngành "
                "và chỉ tiêu thế nào? Dấu sao ở ngành này có ý nghĩa gì?")
    query, year, topic, clarify = resolve_uet_question(question)
    assert not clarify and year == 2026 and topic == "programmes"
    assert "CN10" in query

    scholarship = ("Thông tin học bổng UET 2026 nói là đương nhiên được nhận, "
                   "hay chỉ được xem xét và còn chờ trường thông báo?")
    query, year, topic, clarify = resolve_uet_question(scholarship)
    assert not clarify and year == 2026 and topic == "scholarships"


def test_contextual_continuations_keep_topic_and_inherit_year_without_false_clarification():
    from campusai.rag.uet_evidence import resolve_uet_question

    history = [{"role": "user", "content": "Em thi SAT để xét tuyển UET năm 2026."}]
    query, year, topic, clarify = resolve_uet_question("Còn yêu cầu ngưỡng gì?", history)
    assert not clarify and year == 2026 and topic == "entry_threshold"
    assert "SAT" in query

    full = "Em thi SAT để xét UET năm 2026, còn yêu cầu ngưỡng gì?"
    assert not resolve_uet_question(full)[3]
    assert resolve_uet_question("Ngành đó thì sao?")[3]
