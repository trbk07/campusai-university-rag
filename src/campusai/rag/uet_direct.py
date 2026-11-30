"""Direct verified answers from structured UET corpus rows without LLM calls."""
from __future__ import annotations

import re

from campusai.rag.uet_intent import fold_text


_CANONICAL_SUBJECT_LABELS = (
    "ngành đào tạo",
    "ngành/chương trình",
    "tên ngành xét tuyển",
    "tên ngành/chương trình đào tạo",
    "tên ngành",
    "ngành/nhóm ngành",
)
_COMPARISON_OR_NUANCE_RE = re.compile(
    r"\b(?:so sanh|khac nhau|phan biet|tai sao|vi sao|nhung dieu kien|"
    r"can luu y|khuyen khich|uu tien|tieu chi phu|compare|why|difference)\b"
)


def _parse_pipe_fields(content: str) -> dict[str, str]:
    """Parse 'Key: Value | Key2: Value2' structured rows cleanly."""
    cleaned = content.replace("\xa0", " ")
    fields: dict[str, str] = {}
    for segment in cleaned.split("|"):
        part = segment.strip()
        if ":" not in part:
            continue
        key, value = part.split(":", 1)
        k = " ".join(key.strip().casefold().split())
        v = " ".join(value.strip().split())
        if k and v:
            fields[k] = v
    return fields


def _has_canonical_subject(fields: dict[str, str]) -> bool:
    return any(label in fields for label in _CANONICAL_SUBJECT_LABELS)


def _extract_code_and_name(fields: dict[str, str]) -> tuple[str, str]:
    code = (
        fields.get("mã xét tuyển")
        or fields.get("mã tuyển sinh")
        or fields.get("mã ngành")
        or ""
    ).strip()
    # In 2022/2023 tables, "Mã ngành" held CN1 while newer 2026 tables use 7-digit 7480201 + CN1.
    if code and not code.upper().startswith("CN"):
        alt = fields.get("mã xét tuyển") or fields.get("mã tuyển sinh") or ""
        if alt:
            code = alt
    name = ""
    for label in _CANONICAL_SUBJECT_LABELS:
        if fields.get(label):
            name = fields[label]
            break
    return code, name


def _format_cutoff_row(row: dict, *, english: bool) -> str | None:
    fields = _parse_pipe_fields(row.get("content", ""))
    if not _has_canonical_subject(fields):
        return None
    code, name = _extract_code_and_name(fields)
    year = row.get("metadata", {}).get("admission_year")
    if not name or year is None:
        return None
    label = f"{name} ({code})" if code else name

    # Single unified score field (2020, 2023, 2024, 2025, 2026)
    score = (
        fields.get("điểm trúng tuyển")
        or fields.get("điểm chuẩn")
        or fields.get("điểm chuẩn thpt")
        or fields.get("thpt")
    )
    if not score:
        return None
    multi_methods = [
        (k.upper(), fields[k])
        for k in ("thpt", "đgnl", "sat", "ielts")
        if k in fields
    ]
    sub_criterion = fields.get("tiêu chí phụ")

    if len(multi_methods) > 1:
        parts = ", ".join(f"{m}: {v}" for m, v in multi_methods)
        if english:
            return f"For {year}, cutoff scores for {label} were {parts} [1]."
        return f"Năm {year}, điểm chuẩn ngành {label} theo các phương thức là {parts} [1]."

    if english:
        extra = f" (tie-breaker: {sub_criterion})" if sub_criterion else ""
        return f"For {year}, the admission cutoff score for {label} at VNU-UET was {score}{extra} [1]."
    extra = f" (tiêu chí phụ: {sub_criterion})" if sub_criterion else ""
    return f"Năm {year}, ngành {label} có điểm trúng tuyển là {score}{extra} [1]."


def _format_tuition_row(row: dict, *, english: bool) -> str | None:
    fields = _parse_pipe_fields(row.get("content", ""))
    if not _has_canonical_subject(fields):
        return None
    code, name = _extract_code_and_name(fields)
    if not name:
        return None
    fee_key = next((k for k in fields if k.startswith("học phí")), None)
    if not fee_key:
        return None
    fee = fields[fee_key]
    year = row.get("metadata", {}).get("admission_year")
    period_match = re.search(r"(\d{4}\s*[-–—]\s*\d{4})", fee_key)
    period = period_match.group(1).replace(" ", "") if period_match else str(year or "")
    label = f"{name} ({code})" if code else name
    if english:
        return f"The tuition fee for {label} at VNU-UET for academic year {period} is {fee} [1]."
    return f"Học phí năm học {period} của ngành {label} là {fee} [1]."


def _format_threshold_row(row: dict, *, english: bool) -> str | None:
    fields = _parse_pipe_fields(row.get("content", ""))
    if not _has_canonical_subject(fields):
        return None
    code, name = _extract_code_and_name(fields)
    threshold = fields.get("ngưỡng đầu vào")
    year = row.get("metadata", {}).get("admission_year")
    if not name or not threshold or year is None:
        return None
    label = f"{name} ({code})" if code else name
    if english:
        return f"For {year}, the minimum entry threshold for {label} is {threshold} [1]."
    return f"Năm {year}, ngưỡng bảo đảm chất lượng đầu vào của ngành {label} là {threshold} [1]."


def _format_contact_row(row: dict, *, english: bool) -> str | None:
    content = row.get("content", "").strip()
    if "Thông tin liên hệ:" not in content:
        return None
    if english:
        return (
            "VNU-UET Admissions Office contact information: "
            + content.replace("Thông tin liên hệ:", "").strip()
            + " [1]."
        )
    return content.rstrip(".") + " [1]."


def _format_programmes_catalogue(rows: list[dict], *, english: bool) -> tuple[str, list[dict]] | None:
    official_rows = [
        r for r in rows
        if r.get("metadata", {}).get("topic") == "programmes"
        and _has_canonical_subject(_parse_pipe_fields(r.get("content", "")))
    ]
    if len(official_rows) < 5:
        return None
    # Keep consistent order while citing verified chunks cleanly via caller's _merge_citations.
    lines = []
    used = []
    for idx, row in enumerate(official_rows, 1):
        fields = _parse_pipe_fields(row.get("content", ""))
        code, name = _extract_code_and_name(fields)
        quota = fields.get("số lượng tuyển sinh")
        major_code = fields.get("mã ngành")
        if not name:
            continue
        meta_parts = []
        if major_code and major_code != code:
            meta_parts.append(f"mã ngành {major_code}" if not english else f"major code {major_code}")
        if quota:
            meta_parts.append(f"chỉ tiêu {quota}" if not english else f"quota {quota}")
        detail = f" ({', '.join(meta_parts)})" if meta_parts else ""
        lines.append(f"- {code + ' — ' if code else ''}{name}{detail} [E{idx}]")
        used.append(row)
    if len(lines) < 5:
        return None
    year = used[0].get("metadata", {}).get("admission_year")
    header = (
        f"For {year}, VNU-UET offers {len(lines)} undergraduate admissions programmes:"
        if english else
        f"Năm {year}, Trường Đại học Công nghệ (ĐHQGHN) đào tạo {len(lines)} ngành/chương trình tuyển sinh đại học chính quy:"
    )
    return header + "\n" + "\n".join(lines), used


def _format_provisional_hsa_2027(rows: list[dict], *, english: bool) -> tuple[str, list[dict]] | None:
    hsa_rows = [
        r for r in rows
        if r.get("metadata", {}).get("topic") == "hsa_exam"
        and r.get("metadata", {}).get("status") == "provisional"
    ]
    if not hsa_rows:
        return None
    primary = next(
        (r for r in hsa_rows if "chưa phải phương án chính thức" in r.get("content", "").lower() and len(r.get("content", "")) >= 120),
        None,
    )
    if primary is None:
        return None
    if english:
        body = (
            "Provisional information (not an official confirmed UET admissions announcement yet):\n\n"
            "Regarding the 2027 HSA exam, the current proposals are still in the research, discussion, "
            "and expert consultation stage and are not yet an official plan [1]. Specific exam dates "
            "and schedules have not been finalized yet [1]."
        )
    else:
        body = (
            "Thông tin dự kiến, chưa phải thông báo tuyển sinh UET đã xác nhận chính thức:\n\n"
            "Đối với kỳ thi HSA năm 2027, các nội dung hiện mới ở giai đoạn nghiên cứu, thảo luận và "
            "lấy ý kiến chuyên gia, chưa phải phương án chính thức [1]. Đề án tổ chức kỳ thi năm 2027 "
            "sẽ tiếp tục được hoàn thiện để trình Giám đốc ĐHQGHN phê duyệt, nên lịch thi cụ thể chưa được ấn định [1]."
        )
    return body, [primary]


def try_direct_verified_answer(
    *,
    question: str,
    effective_question: str,
    topic: str | None,
    requested_codes: set[str],
    subject_hint: str,
    packed_rows: list[dict],
    english: bool,
    prediction_framed: bool,
    detected_topics: set[str],
) -> tuple[str, list[dict], bool] | None:
    """Return (formatted_answer, selected_rows, used_e_markers) when verified structured rows suffice directly.

    Returns None when multi-part synthesis, nuanced comparison, prediction framing,
    or unstructured fixtures require the full LLM grounded generation path.
    """
    if not packed_rows or not topic:
        return None
    if prediction_framed:
        if topic != "cutoff":
            return None
        cutoff_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "cutoff"]
        matched = []
        for row in cutoff_rows:
            fields = _parse_pipe_fields(row.get("content", ""))
            if not _has_canonical_subject(fields):
                continue
            code, name = _extract_code_and_name(fields)
            if requested_codes and code.upper() in requested_codes:
                matched.append(row)
            elif subject_hint:
                target = fold_text(re.sub(r"^ngành\s+", "", subject_hint, flags=re.I))
                if name and (target == fold_text(name) or target in fold_text(name)):
                    matched.append(row)
        if len(matched) != 1:
            return None
        cutoff_row = matched[0]
        cutoff_fields = _parse_pipe_fields(cutoff_row.get("content", ""))
        code, name = _extract_code_and_name(cutoff_fields)
        cutoff_text = _format_cutoff_row(cutoff_row, english=english)
        if not cutoff_text:
            return None
        cutoff_text = re.sub(r"\s*\[1\]\.$", " [E1].", cutoff_text)
        selected = [cutoff_row]
        thresh_rows = [
            r for r in packed_rows
            if r.get("metadata", {}).get("topic") == "entry_threshold"
            and _extract_code_and_name(_parse_pipe_fields(r.get("content", "")))[0].upper() == code.upper()
        ]
        parts = [cutoff_text]
        if thresh_rows:
            t_text = _format_threshold_row(thresh_rows[0], english=english)
            if t_text:
                parts.append(re.sub(r"\s*\[1\]\.$", " [E2].", t_text))
                selected.append(thresh_rows[0])
        caveat = (
            "CampusAI cannot guarantee admission; below are published official reference benchmarks and conditions to verify (you must also check subject combination eligibility, score conversion, and priority rules for your target year):"
            if english else
            "CampusAI không thể cam kết đỗ hay trượt; dưới đây là mốc tham khảo và điều kiện đã công bố để bạn đối chiếu (cần kiểm tra thêm tổ hợp xét tuyển, quy tắc quy đổi/điểm ưu tiên và ngưỡng áp dụng của năm dự tuyển):"
        )
        return caveat + "\n\n" + " ".join(parts), selected, True
    # Keep multi-part or nuanced comparison queries on LLM reasoning.
    if len(detected_topics - {"hsa_exam"}) > 1 and topic != "programmes":
        return None
    folded = fold_text(effective_question)
    if _COMPARISON_OR_NUANCE_RE.search(folded):
        return None

    if topic == "contact":
        for row in packed_rows:
            if row.get("metadata", {}).get("topic") == "contact":
                text = _format_contact_row(row, english=english)
                if text:
                    return text, [row], False
        return None

    if topic == "hsa_exam":
        res = _format_provisional_hsa_2027(packed_rows, english=english)
        if res:
            return res[0], res[1], False
        return None

    if topic == "programmes" and not requested_codes and not subject_hint:
        res = _format_programmes_catalogue(packed_rows, english=english)
        if res:
            return res[0], res[1], True
        return None

    if topic not in {"cutoff", "tuition", "entry_threshold"}:
        return None

    # Require unambiguous programme match on topic rows
    topic_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == topic]
    if not topic_rows:
        return None

    candidates = topic_rows
    if requested_codes:
        matched = []
        for row in topic_rows:
            fields = _parse_pipe_fields(row.get("content", ""))
            code, _ = _extract_code_and_name(fields)
            if code.upper() in requested_codes:
                matched.append(row)
        candidates = matched
    elif subject_hint:
        target = fold_text(re.sub(r"^ngành\s+", "", subject_hint, flags=re.I))
        matched = []
        for row in topic_rows:
            fields = _parse_pipe_fields(row.get("content", ""))
            _, name = _extract_code_and_name(fields)
            if name and (target == fold_text(name) or target in fold_text(name)):
                matched.append(row)
        if matched:
            candidates = matched

    if len(candidates) != 1:
        # Ensure we don't guess between CN1 and CN8 when the row isn't uniquely identified.
        distinct_codes = set()
        for row in candidates:
            code, _ = _extract_code_and_name(_parse_pipe_fields(row.get("content", "")))
            if code:
                distinct_codes.add(code.upper())
        if len(distinct_codes) != 1:
            return None

    chosen = candidates[0]
    formatter = {
        "cutoff": _format_cutoff_row,
        "tuition": _format_tuition_row,
        "entry_threshold": _format_threshold_row,
    }[topic]
    text = formatter(chosen, english=english)
    if not text:
        return None
    return text, [chosen], False


def build_provider_fallback(
    *,
    packed_rows: list[dict],
    english: bool,
    prediction_framed: bool,
) -> tuple[str, list[dict]] | None:
    """Build a safe verbatim fallback from verified retrieved records when AI provider fails."""
    if not packed_rows:
        return None
    selected = packed_rows[:3]
    lines = []
    for idx, row in enumerate(selected, 1):
        snippet = " ".join(str(row.get("content", "")).split())
        if len(snippet) > 360:
            snippet = snippet[:357].rstrip() + "..."
        lines.append(f"- {snippet} [E{idx}]")
    header = (
        "AI generation is temporarily rate-limited or overloaded; below are verified excerpts directly from VNU-UET official sources (you may retry shortly for a synthesized reply):"
        if english else
        "Hệ thống AI tạm thời chạm hạn mức hoặc quá tải; dưới đây là nội dung xác minh trực tiếp từ nguồn UET để bạn đối chiếu (bạn có thể thử lại sau nếu muốn tổng hợp chi tiết hơn):"
    )
    if prediction_framed:
        caveat = (
            "CampusAI cannot guarantee admission; compare carefully against published benchmarks and conditions.\n\n"
            if english else
            "CampusAI không thể cam kết đỗ hay trượt; hãy đối chiếu với mốc tham khảo và điều kiện đã công bố:\n\n"
        )
        header = caveat + header
    return header + "\n" + "\n".join(lines), selected
