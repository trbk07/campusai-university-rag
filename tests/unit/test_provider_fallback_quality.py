"""Regression tests for readable, fully cited UET provider fallback excerpts."""

import re

import pytest

from campusai.rag.uet_direct import build_provider_fallback


def test_long_prose_breaks_between_sentences_without_losing_conditions():
    first_sentence = (
        "Thông báo tuyển sinh đại học chính quy của Trường Đại học Công nghệ, "
        "Đại học Quốc gia Hà Nội áp dụng cho thí sinh đăng ký xét tuyển theo kết quả thi."
    )
    second_sentence = (
        "Thí sinh cần đọc kỹ hướng dẫn đăng ký nguyện vọng trên cổng tuyển sinh "
        "và kiểm tra thông tin trong hồ sơ trước khi gửi để bảo đảm hồ sơ được tiếp nhận."
    )
    condition = (
        "Chỉ xét hồ sơ hợp lệ của thí sinh đã tốt nghiệp THPT và nộp đủ minh chứng "
        "theo yêu cầu của phương thức xét tuyển, kể cả trường hợp đã hoàn tất việc đăng ký."
    )
    content = f"{first_sentence} {second_sentence} {condition}"
    assert len(first_sentence + " " + second_sentence) < 360 < len(content)
    row = {"content": content}

    text, selected = build_provider_fallback(
        packed_rows=[row], english=False, prediction_framed=False
    )

    assert text.splitlines()[1:] == [
        f"- {first_sentence} {second_sentence} [E1]",
        f"- {condition} [E1]",
    ]
    assert selected[0] is row


def test_oversized_single_sentence_is_kept_whole():
    sentence = (
        "Để được xét tuyển vào ngành Công nghệ thông tin năm 2026, thí sinh cần "
        + ", ".join(
            [
                "hoàn thành đầy đủ các thủ tục đăng ký nguyện vọng theo hướng dẫn",
                "nộp toàn bộ hồ sơ minh chứng về kết quả học tập theo đúng mẫu quy định",
                "kiểm tra và xác nhận thông tin cá nhân trên hệ thống tuyển sinh chung",
                "theo dõi thông báo chính thức về việc tiếp nhận hồ sơ và điều chỉnh nguyện vọng",
                "đáp ứng tất cả các điều kiện riêng của phương thức đăng ký xét tuyển",
            ]
        )
        + "."
    )
    assert len(sentence) > 360

    text, _ = build_provider_fallback(
        packed_rows=[{"content": sentence}], english=False, prediction_framed=False
    )

    assert text.endswith(f"- {sentence} [E1]")


def test_structured_excerpts_preserve_exact_values_and_citation_order():
    first = {
        "content": (
            "### **Tuyển sinh đại học chính quy 2026**\n"
            "| **Ngành:** Công nghệ thông tin | **Mã ngành:** 7480201 | Mã xét tuyển: `CN1` |\n"
            "| **Lệ phí:** | :---: |\n"
            "| Học phí năm học 2026-2027: 44.000.000 đồng/năm | "
            "Điểm trúng tuyển: 26,86 điểm | Chứng chỉ: IELTS từ 5.5 | "
            "Hướng dẫn: Thí sinh đăng nhập vào hệ thống tuyển sinh chung, kiểm tra thông tin "
            "cá nhân, tải minh chứng theo phương thức xét tuyển và theo dõi thông báo tiếp nhận hồ sơ | "
            "Điều kiện: Hồ sơ phải hợp lệ và nộp trước 17:00 ngày 15/08/2026 | "
            "Tiêu chí phụ: NV<=3 |"
        )
    }
    second = {
        "content": "Năm 2025 | Mã xét tuyển: CN8 | Điểm trúng tuyển: 27.25 điểm"
    }
    rows = [first, {"content": "###\n| **Ghi chú:** | --- |"}, second]

    text, selected = build_provider_fallback(
        packed_rows=rows, english=False, prediction_framed=False
    )

    for fact in (
        "Tuyển sinh đại học chính quy 2026",
        "Mã ngành: 7480201",
        "Mã xét tuyển: CN1",
        "Học phí năm học 2026-2027: 44.000.000 đồng/năm",
        "Điểm trúng tuyển: 26,86 điểm",
        "Chứng chỉ: IELTS từ 5.5",
        "Điều kiện: Hồ sơ phải hợp lệ và nộp trước 17:00 ngày 15/08/2026",
        "Tiêu chí phụ: NV<=3",
        "Năm 2025",
        "Mã xét tuyển: CN8",
        "Điểm trúng tuyển: 27.25 điểm",
    ):
        assert fact in text

    assert not any(clutter in text for clutter in ("|", "**", "`", "###", "Lệ phí:", "Ghi chú:", ":---:"))
    evidence_lines = text.splitlines()[1:]
    assert evidence_lines[-1].endswith("27.25 điểm [E2]")
    assert all(line.endswith("[E1]") for line in evidence_lines[:-1])
    assert set(re.findall(r"\[E\d+\]", text)) == {"[E1]", "[E2]"}
    assert selected == [first, second]
    assert selected[0] is first and selected[1] is second


@pytest.mark.parametrize(
    ("english", "header", "caveat"),
    [
        (
            False,
            "Hệ thống AI tạm thời chạm hạn mức hoặc quá tải",
            "CampusAI không thể cam kết đỗ hay trượt",
        ),
        (
            True,
            "AI generation is temporarily rate-limited or overloaded",
            "CampusAI cannot guarantee admission",
        ),
    ],
)
@pytest.mark.parametrize("prediction_framed", [False, True])
def test_degraded_header_and_prediction_caveat(english, header, caveat, prediction_framed):
    text, _ = build_provider_fallback(
        packed_rows=[{"content": "CN1: 26,86 điểm"}],
        english=english,
        prediction_framed=prediction_framed,
    )

    if prediction_framed:
        caveat_text, body = text.split("\n\n", 1)
        assert caveat_text.startswith(caveat)
    else:
        body = text
        assert caveat not in text
    assert body.startswith(header)
    assert body.endswith("- CN1: 26,86 điểm [E1]")


@pytest.mark.parametrize("packed_rows", [[], [{"content": "| **Ghi chú:** | --- |"}]])
def test_no_usable_evidence_returns_none(packed_rows):
    assert build_provider_fallback(
        packed_rows=packed_rows, english=False, prediction_framed=False
    ) is None
