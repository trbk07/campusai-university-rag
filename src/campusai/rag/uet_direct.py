"""Direct verified answers from structured UET corpus rows without LLM calls."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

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
_COMP_CUE_RE = re.compile(r"\b(?:so sanh|chenh|chenh lech|tang|giam|cao hon|thap hon|compare|difference)\b")


def _to_decimal(raw: str | None) -> Decimal | None:
    if not raw:
        return None
    m = re.search(r"\d+(?:[.,]\d+)?", str(raw).strip())
    if not m:
        return None
    try:
        return Decimal(m.group(0).replace(",", "."))
    except InvalidOperation:
        return None


def _fmt_vi_num(val: Decimal) -> str:
    txt = f"{val.normalize()}"
    if "." in txt:
        txt = txt.rstrip("0").rstrip(".")
    return txt.replace(".", ",")


def _cutoff_scalar(row: dict) -> tuple[str, str, Decimal | None, str]:
    """Return (code, name, scalar_score_if_single_unified, raw_label_text) for a cutoff row."""
    fields = _parse_pipe_fields(row.get("content", ""))
    if not _has_canonical_subject(fields):
        return "", "", None, ""
    code, name = _extract_code_and_name(fields)
    if not name:
        return "", "", None, ""
    multi_methods = [
        (k.upper(), fields[k])
        for k in ("thpt", "đgnl", "sat", "ielts")
        if k in fields
    ]
    if len(multi_methods) > 1:
        parts = ", ".join(f"{m}: {v}" for m, v in multi_methods)
        return code, name, None, parts
    score = (
        fields.get("điểm trúng tuyển")
        or fields.get("điểm chuẩn")
        or fields.get("điểm chuẩn thpt")
        or fields.get("thpt")
    )
    if not score:
        return "", "", None, ""
    dec = _to_decimal(score)
    sub = fields.get("tiêu chí phụ")
    return code, name, dec, (f"{score} (tiêu chí phụ: {sub})" if sub else score)


def _match_row_to_programme(row: dict, code_filter: set[str], subject_hint: str) -> bool:
    fields = _parse_pipe_fields(row.get("content", ""))
    if not _has_canonical_subject(fields):
        return False
    code, name = _extract_code_and_name(fields)
    if code_filter:
        return code.upper() in code_filter
    if subject_hint:
        target = fold_text(re.sub(r"^ngành\s+", "", subject_hint, flags=re.I))
        return bool(name and (target == fold_text(name) or target in fold_text(name)))
    return False


def _try_format_comparison(
    *,
    effective_question: str,
    topic: str,
    requested_codes: set[str],
    subject_hint: str,
    packed_rows: list[dict],
    target_years: list[int],
    missing_years: list[int],
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    if topic not in {"cutoff", "tuition", "entry_threshold"}:
        return None
    topic_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == topic]
    if not topic_rows:
        return None

    # Case 1: Multi-year comparison or partial future+past years for one programme
    if len(target_years) > 1 or missing_years:
        year_rows: list[tuple[int, dict]] = []
        seen_years = set()
        for yr in target_years:
            for row in topic_rows:
                if row.get("metadata", {}).get("admission_year") == yr and _match_row_to_programme(
                    row, requested_codes, subject_hint
                ):
                    if yr not in seen_years:
                        seen_years.add(yr)
                        year_rows.append((yr, row))
                    break
        if not year_rows:
            return None

        formatter = {
            "cutoff": _format_cutoff_row,
            "tuition": _format_tuition_row,
            "entry_threshold": _format_threshold_row,
        }[topic]
        parts, used = [], []
        scalar_by_year: dict[int, tuple[Decimal, str]] = {}
        for idx, (yr, row) in enumerate(year_rows, 1):
            text = formatter(row, english=english)
            if not text:
                continue
            text = re.sub(r"\s*\[1\]\.$", f" [E{idx}].", text)
            parts.append(text)
            used.append(row)
            if topic == "cutoff":
                code, name, dec, _ = _cutoff_scalar(row)
                if dec is not None:
                    scalar_by_year[yr] = (dec, f"{name} ({code})" if code else name)
        if not parts:
            return None

        # Compute exact verified difference when 2 comparable years are present
        if len(scalar_by_year) == 2 and len(year_rows) == 2:
            y_recent, y_prev = sorted(scalar_by_year.keys(), reverse=True)
            v_recent, label = scalar_by_year[y_recent]
            v_prev, _ = scalar_by_year[y_prev]
            diff = abs(v_recent - v_prev)
            markers = "".join(f"[E{i}]" for i in range(1, len(used) + 1))
            if english:
                direction = "higher" if v_recent > v_prev else ("lower" if v_recent < v_prev else "the same")
                comp = (
                    f"Comparing {y_recent} vs {y_prev} for {label}: {y_recent} is {direction} by {_fmt_vi_num(diff).replace(',', '.')} points {markers}."
                    if diff != 0
                    else f"The cutoff score for {label} was unchanged between {y_recent} and {y_prev} {markers}."
                )
            else:
                if v_recent > v_prev:
                    comp = f"Chênh lệch giữa năm {y_recent} và {y_prev} của ngành {label}: {_fmt_vi_num(diff)} điểm (năm {y_recent} cao hơn năm {y_prev} là {_fmt_vi_num(diff)} điểm) {markers}."
                elif v_recent < v_prev:
                    comp = f"Chênh lệch giữa năm {y_recent} và {y_prev} của ngành {label}: {_fmt_vi_num(diff)} điểm (năm {y_recent} thấp hơn năm {y_prev} là {_fmt_vi_num(diff)} điểm) {markers}."
                else:
                    comp = f"Điểm trúng tuyển năm {y_recent} và năm {y_prev} của ngành {label} bằng nhau (chênh 0 điểm) {markers}."
            parts.append(comp)

        if missing_years:
            miss_str = ", ".join(str(y) for y in sorted(missing_years))
            if english:
                parts.append(
                    f"Verified UET sources do not yet contain official {topic} data for {miss_str}; "
                    f"no figures from other years are substituted."
                )
            else:
                parts.append(
                    f"Năm {miss_str} hiện chưa có dữ liệu chính thức trong kho nguồn UET đã kiểm chứng "
                    f"(không lấy số liệu năm khác thay thế)."
                )
        return "\n\n".join(parts), used, True

    # Case 2: Multi-programme comparison in the same year
    if len(requested_codes) >= 2:
        prog_rows: list[tuple[str, dict]] = []
        seen_codes = set()
        for row in topic_rows:
            code, _ = _extract_code_and_name(_parse_pipe_fields(row.get("content", "")))
            if code.upper() in requested_codes and code.upper() not in seen_codes:
                seen_codes.add(code.upper())
                prog_rows.append((code.upper(), row))
        if len(prog_rows) < 2:
            return None
        formatter = {
            "cutoff": _format_cutoff_row,
            "tuition": _format_tuition_row,
            "entry_threshold": _format_threshold_row,
        }[topic]
        parts, used = [], []
        scalars: list[tuple[str, Decimal]] = []
        for idx, (_code, row) in enumerate(prog_rows, 1):
            text = formatter(row, english=english)
            if not text:
                continue
            text = re.sub(r"\s*\[1\]\.$", f" [E{idx}].", text)
            parts.append(text)
            used.append(row)
            if topic == "cutoff":
                c, n, dec, _ = _cutoff_scalar(row)
                if dec is not None:
                    scalars.append((f"{n} ({c})" if c else n, dec))
        if len(parts) < 2:
            return None
        if len(scalars) == 2:
            (l1, d1), (l2, d2) = scalars
            diff = abs(d1 - d2)
            markers = "".join(f"[E{i}]" for i in range(1, len(used) + 1))
            if d1 != d2:
                higher, lower = (l1, l2) if d1 > d2 else (l2, l1)
                if english:
                    parts.append(f"Difference: {higher} is {str(diff)} points higher than {lower} {markers}.")
                else:
                    parts.append(f"Chênh lệch giữa hai ngành là {_fmt_vi_num(diff)} điểm ({higher} cao hơn {lower} là {_fmt_vi_num(diff)} điểm) {markers}.")
            else:
                parts.append(
                    f"Both {l1} and {l2} have the same cutoff score {markers}."
                    if english else f"Hai ngành {l1} và {l2} có điểm trúng tuyển bằng nhau {markers}."
                )
        return "\n\n".join(parts), used, True

    return None


def _try_format_composite_enrolment(packed_rows: list[dict], *, english: bool) -> tuple[str, list[dict], bool] | None:
    """Synthesize verified Studenthub proof, application portal, and hotline info cleanly."""
    enrol_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "enrolment"]
    app_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "applications"]
    contact_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "contact"]
    studenthub_row = next((r for r in enrol_rows if "studenthub" in r.get("content", "").lower()), None)
    doc_rows = [r for r in enrol_rows if "minh chứng theo hồ sơ" in r.get("content", "").lower()]
    if not studenthub_row and not doc_rows:
        return None
    if not (contact_rows or app_rows or len(doc_rows) >= 2):
        return None

    used: list[dict] = []
    sections: list[str] = []

    def add_row(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    if doc_rows:
        # Order method rows cleanly by table row number (TT: 1, 2, 3, 4).
        def _tt_order(r: dict) -> int:
            tt = _parse_pipe_fields(r.get("content", "")).get("tt", "")
            m = re.search(r"\d+", tt)
            return int(m.group(0)) if m else 99

        items_text = []
        for row in sorted(doc_rows, key=_tt_order):
            ref = add_row(row)
            fields = _parse_pipe_fields(row.get("content", ""))
            method_label = fields.get("phương thức trúng tuyển", "").strip()
            proofs = fields.get("minh chứng theo hồ sơ đăng ký xét tuyển trực tuyến", "").strip()
            if method_label and proofs:
                items_text.append(f"- **{method_label}:** {proofs} {ref}")
            else:
                cleaned = " ".join(row.get("content", "").split())
                items_text.append(f"- {cleaned} {ref}")
        intro = (
            "Verified 2026 VNU-UET sources currently publish the list of **online admissions proof documents** (required after admission per method):"
            if english else
            "**Minh chứng theo hồ sơ đăng ký xét tuyển trực tuyến (nộp sau khi trúng tuyển)** theo từng phương thức năm 2026:"
        )
        sections.append(intro + "\n" + "\n".join(items_text))
        note = (
            "Note: For any separate hard-copy enrolment forms to bring on campus, verify the official post-admission notice or contact UET Training Office."
            if english else
            "Lưu ý phân biệt: đây là minh chứng nộp trực tuyến sau trúng tuyển; đối với bộ hồ sơ bản cứng nhập học trực tiếp (nếu trường yêu cầu bổ sung), bạn xem thông báo nhập học chính thức hoặc liên hệ Phòng Đào tạo để xác nhận."
        )
        sections.append(note)

    where_lines: list[str] = []
    if studenthub_row:
        ref = add_row(studenthub_row)
        if english:
            where_lines.append(f"- **Online proof submission:** {studenthub_row['content'].strip()} {ref}")
        else:
            where_lines.append(f"- **Nơi và hạn nộp minh chứng:** {studenthub_row['content'].strip()} {ref}")
    portal_row = next((r for r in app_rows if "địa chỉ đăng ký" in r.get("content", "").lower()), None)
    if portal_row:
        ref = add_row(portal_row)
        if english:
            where_lines.append(f"- **Online admissions registration portal:** {portal_row['content'].strip()} {ref}")
        else:
            where_lines.append(f"- **Cổng đăng ký xét tuyển trực tuyến:** {portal_row['content'].strip()} {ref}")
    if where_lines:
        sections.append("\n".join(where_lines))

    if contact_rows:
        c_row = contact_rows[0]
        ref = add_row(c_row)
        c_fmt = _format_contact_row(c_row, english=english)
        if c_fmt:
            sections.append(re.sub(r"\s*\[1\]\.?$", f" {ref}", c_fmt))
        else:
            sections.append(f"{c_row.get('content', '').strip().rstrip('.')} {ref}.")

    if not sections:
        return None
    return "\n\n".join(sections), used, True


def _try_format_methods_with_scores(
    question: str,
    packed_rows: list[dict],
    *,
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Answer 2026 admission methods combined with user-provided IELTS / HSA scores from verified corpus tables."""
    folded = fold_text(question)
    ielts_m = re.search(r"\bielts\s*(\d+(?:[.,]\d+)?)\b", folded)
    hsa_m = re.search(r"\bhsa\s*(\d+(?:[.,]\d+)?)\b", folded)
    if not (ielts_m or hsa_m):
        return None
    methods_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "methods"]
    if not methods_rows:
        return None

    overview_row = next((r for r in methods_rows if "2.2. phương thức tuyển sinh" in r.get("content", "").lower()), None)
    hsa_rule_row = next((r for r in methods_rows if "2.2.2." in r.get("content", "").lower()), None)
    if not overview_row and not hsa_rule_row:
        return None

    used: list[dict] = []
    sections: list[str] = []

    def ref(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    if overview_row:
        r_ref = ref(overview_row)
        if english:
            sections.append(
                f"In 2026, VNU-UET admits undergraduate students via 4 methods: (a) direct & priority admission (MOET / VNU regulations); "
                f"(b) 2026 national high-school exam (THPT); (c) VNU HSA aptitude test; and (d) international SAT scores {r_ref}."
            )
        else:
            sections.append(
                f"Năm 2026, UET tuyển sinh đại học theo 4 phương thức: (a) xét tuyển thẳng và ưu tiên xét tuyển theo quy chế Bộ GD&ĐT và ĐHQGHN; "
                f"(b) kết quả thi tốt nghiệp THPT năm 2026 đạt ngưỡng đầu vào; (c) kết quả thi Đánh giá năng lực (HSA) do ĐHQGHN tổ chức; và (d) kết quả thi chuẩn hóa SAT {r_ref}."
            )

    if ielts_m:
        u_ielts = _to_decimal(ielts_m.group(1))
        conv_row = None
        bonus_row = None
        for r in methods_rows:
            c = r.get("content", "")
            fields = _parse_pipe_fields(c)
            band = fields.get("ielts academic", "")
            if not band or u_ielts is None:
                continue
            nums = [Decimal(x) for x in re.findall(r"\d+(?:\.\d+)?", band)]
            in_band = (
                (len(nums) == 1 and u_ielts == nums[0])
                or (len(nums) == 2 and nums[0] <= u_ielts <= nums[1])
            )
            if in_band and "điểm quy đổi" in fields:
                conv_row = (r, fields)
            elif in_band and "điểm cộng khuyến khích (thang 30)" in fields:
                bonus_row = (r, fields)
        if conv_row:
            cr, cf = conv_row
            c_ref = ref(cr)
            conv_score = cf["điểm quy đổi (thang 10)"] if "điểm quy đổi (thang 10)" in cf else cf.get("điểm quy đổi", "")
            if english:
                sections.append(
                    f"For IELTS Academic {cf['ielts academic']}: UET allows converting it to **{conv_score}/10** for English in subject combinations containing English, "
                    f"or using bonus points for combinations/HSA exams without English (must be 4 skills, non-online, valid within 2 years) {c_ref}."
                )
            else:
                sections.append(
                    f"Với chứng chỉ IELTS Academic {cf['ielts academic']}: bạn có thể dùng để **quy đổi thành {conv_score} điểm** (thang 10) môn Tiếng Anh trong tổ hợp xét tuyển có môn Tiếng Anh, "
                    f"hoặc chuyển sang dùng điểm cộng khuyến khích cho tổ hợp không có Tiếng Anh / bài thi HSA không có môn Tiếng Anh (chỉ áp dụng khi chứng chỉ đủ 4 kỹ năng, không thi online và còn hạn 2 năm từ ngày thi) {c_ref}."
                )
        if bonus_row:
            br, bf = bonus_row
            b_ref = ref(br)
            b_val = bf["điểm cộng khuyến khích (thang 30)"]
            cap_row = next((r for r in methods_rows if "5.2." in r.get("content", "").lower() or "tổng điểm cộng" in r.get("content", "").lower()), None)
            cap_ref = ref(cap_row) if cap_row else ""
            if english:
                cap_note = f" Note that total bonus points cannot exceed 10% of the 30-point scale and total score cannot exceed 30 {cap_ref}." if cap_ref else ""
                sections.append(
                    f"Under the bonus-point rule for IELTS Academic {bf['ielts academic']}, the bonus is **{b_val} point(s)** on a 30-point scale for non-English THPT combinations or into the HSA exam without English {b_ref}.{cap_note}"
                )
            else:
                cap_note = f" Tổng điểm cộng không vượt quá 10% thang tối đa và tổng điểm xét không vượt quá 30 {cap_ref}." if cap_ref else ""
                sections.append(
                    f"Nếu chọn phương án cộng điểm khuyến khích (thay cho quy đổi môn Tiếng Anh), mức IELTS {bf['ielts academic']} được cộng **{b_val} điểm (thang 30)** vào tổ hợp không có Tiếng Anh hoặc **vào bài thi HSA không có môn Tiếng Anh** {b_ref}.{cap_note}"
                )

    if hsa_m:
        hsa_val = hsa_m.group(1).replace(".", ",")
        h_ref = ref(hsa_rule_row) if hsa_rule_row else ""
        thresh_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "entry_threshold"]
        t_head = next((r for r in thresh_rows if "thống nhất với tất cả" in r.get("content", "").lower()), None)
        t_refs = [r for r in thresh_rows if r is not t_head and _to_decimal(_parse_pipe_fields(r.get("content", "")).get("ngưỡng đầu vào")) is not None]
        if hsa_rule_row:
            thresh_note = ""
            if t_head or t_refs:
                sample_t = t_refs[0] if t_refs else t_head
                tr_ref = ref(sample_t)
                thresh_note = (
                    f" UET's 2026 unified quality entry threshold after conversion to the 30-point scale is 24 or 22 depending on programme group {tr_ref}."
                    if english else
                    f" Ngưỡng bảo đảm chất lượng đầu vào năm 2026 (áp dụng sau khi quy đổi về thang 30, đã gồm điểm ưu tiên) là 24 điểm hoặc 22 điểm tùy nhóm ngành {tr_ref}."
                )
            if english:
                sections.append(
                    f"Regarding your HSA score ({hsa_val}): HSA applies across all UET 2026 programmes if the certificate is within 2 years of test date and meets each major's entry threshold {h_ref}.{thresh_note} "
                    f"What can/cannot be concluded: while valid IELTS bonus points can be combined into the non-English HSA track under section 2.2.4, the verified UET sources here do not publish a raw HSA-to-30 conversion table or raw HSA floor score, so it is not yet possible to convert HSA {hsa_val} to the 30-point scale or conclude whether you pass the threshold or gain admission without UET's official conversion formula."
                )
            else:
                sections.append(
                    f"Về điểm HSA {hsa_val}: thí sinh dùng kết quả HSA còn hạn 2 năm và đạt ngưỡng đầu vào từng ngành được xét tuyển tất cả các ngành năm 2026 {h_ref}.{thresh_note}\n\n"
                    f"Kết luận từ dữ liệu bạn cung cấp: nếu chứng chỉ IELTS đạt đủ điều kiện (4 kỹ năng, còn hạn 2 năm, không thi online), bạn có thể dùng để cộng điểm khuyến khích vào xét tuyển theo HSA (nếu chọn phương án cộng khuyến khích thay cho quy đổi). Tuy nhiên, **kho nguồn UET hiện có chưa công bố bảng/công thức quy đổi điểm HSA sang thang 30 hay ngưỡng điểm thô HSA riêng**, nên chưa thể tự quy đổi mức HSA {hsa_val} sang thang 30 hay kết luận có đạt ngưỡng/chắc chắn đỗ hay không — bạn cần kiểm tra thêm công thức quy đổi điểm và điểm ưu tiên khu vực/đối tượng của kỳ tuyển sinh 2026."
                )

    if len(sections) < 2:
        return None
    return "\n\n".join(sections), used, True


def _try_format_general_tuition(packed_rows: list[dict], *, english: bool) -> tuple[str, list[dict], bool] | None:
    """Summarize real corpus tuition tiers across all retrieved programmes when user asks general tuition."""
    tuition_rows = [
        r for r in packed_rows
        if r.get("metadata", {}).get("topic") == "tuition"
        and _has_canonical_subject(_parse_pipe_fields(r.get("content", "")))
    ]
    if len(tuition_rows) < 5:
        return None
    by_fee: dict[str, list[tuple[str, str, dict]]] = {}
    period = ""
    for row in tuition_rows:
        fields = _parse_pipe_fields(row.get("content", ""))
        code, name = _extract_code_and_name(fields)
        fee_key = next((k for k in fields if k.startswith("học phí")), None)
        if not name or not fee_key:
            continue
        if not period:
            m = re.search(r"(\d{4}\s*[-–—]\s*\d{4})", fee_key)
            if m:
                period = m.group(1).replace(" ", "")
        by_fee.setdefault(fields[fee_key], []).append((code, name, row))
    if not by_fee:
        return None
    used: list[dict] = []
    lines: list[str] = []
    for fee_val, items_list in by_fee.items():
        refs = []
        labels = []
        for code, name, r in items_list:
            if r not in used:
                used.append(r)
            refs.append(f"[E{used.index(r) + 1}]")
            labels.append(f"{name} ({code})" if code else name)
        joined_labels = ", ".join(labels)
        if english:
            lines.append(f"- **{fee_val}** ({period}): {joined_labels} {''.join(refs)}")
        else:
            lines.append(f"- **{fee_val}** (năm học {period}): {joined_labels} {''.join(refs)}")
    if english:
        header = f"Published VNU-UET tuition fees for academic year {period} across retrieved programmes fall into these groups:"
        footer = "You can reply with a specific programme name or code (e.g. `CNTT` or `CN12`) if you want to check just that major."
    else:
        header = f"Học phí năm học {period} của UET theo các nhóm ngành có trong nguồn kiểm chứng gồm:"
        footer = "Nếu bạn muốn xem riêng một ngành cụ thể (ví dụ `CNTT` hoặc `Trí tuệ nhân tạo`), hãy nhắn tên ngành để mình tra chi tiết."
    return header + "\n" + "\n".join(lines) + "\n\n" + footer, used, True


def _try_format_composite_hsa_and_topic(
    *,
    effective_question: str,
    requested_codes: set[str],
    subject_hint: str,
    packed_rows: list[dict],
    detected_topics: set[str],
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Combine provisional 2027 HSA outlook with another verified official topic (e.g. cutoff 2026)."""
    if "hsa_exam" not in detected_topics or len(detected_topics) < 2:
        return None
    hsa_res = _format_provisional_hsa_2027(packed_rows, english=english)
    if not hsa_res:
        return None
    hsa_text, hsa_rows = hsa_res
    used = list(hsa_rows)
    hsa_text = re.sub(r"\[1\]", lambda _m: "[E1]", hsa_text)
    sections = [hsa_text]

    for other_topic in sorted(detected_topics - {"hsa_exam"}):
        if other_topic in {"cutoff", "tuition", "entry_threshold"}:
            topic_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == other_topic]
            matched = [r for r in topic_rows if _match_row_to_programme(r, requested_codes, subject_hint)]
            if len(matched) == 1:
                row = matched[0]
                fmt = {
                    "cutoff": _format_cutoff_row,
                    "tuition": _format_tuition_row,
                    "entry_threshold": _format_threshold_row,
                }[other_topic]
                t_text = fmt(row, english=english)
                if t_text:
                    used.append(row)
                    ref_tag = f"[E{len(used)}]"
                    t_text = re.sub(r"\s*\[1\]\.$", f" {ref_tag}.", t_text)
                    label = (
                        "Official published benchmark:" if english
                        else "Thông tin chính thức đã công bố:"
                    )
                    sections.append(f"{label} {t_text}")
    if len(sections) < 2:
        return None
    return "\n\n".join(sections), used, True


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
    body = content.replace("Thông tin liên hệ:", "").strip()
    parts: list[str] = []
    m_org = re.match(r"^(.*?)(?=\s*Địa chỉ:|$)", body)
    org = m_org.group(1).strip() if m_org else body
    if org:
        header = (
            f"**VNU-UET Admissions Office Contact:** {org}"
            if english else
            f"**Thông tin liên hệ tuyển sinh:** {org}"
        )
    else:
        header = "**VNU-UET Admissions Office Contact**" if english else "**Thông tin liên hệ tuyển sinh UET**"
    for label_vi, label_en, key_re in (
        ("Địa chỉ", "Address", r"Địa chỉ:\s*(.*?)(?=\s*(?:Điện thoại:|E-?mail:|Website:|$))"),
        ("Điện thoại", "Phone", r"Điện thoại:\s*(.*?)(?=\s*(?:E-?mail:|Website:|$))"),
        ("E-mail", "Email", r"E-?mail:\s*(.*?)(?=\s*(?:Website:|$))"),
        ("Website", "Website", r"Website:\s*(.*?)$"),
    ):
        m = re.search(key_re, body)
        if m and m.group(1).strip():
            parts.append(f"- **{label_en if english else label_vi}:** {m.group(1).strip()}")
    if parts:
        return f"{header}\n" + "\n".join(parts) + " [1]"
    if english:
        return f"VNU-UET Admissions Office contact information: {body} [1]."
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
    target_years: list[int] | None = None,
    missing_years: list[int] | None = None,
) -> tuple[str, list[dict], bool] | None:
    """Return (formatted_answer, selected_rows, used_e_markers) when verified structured rows suffice directly.

    Returns None when multi-part synthesis, nuanced comparison, prediction framing,
    or unstructured fixtures require the full LLM grounded generation path.
    """
    if not packed_rows:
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

    # Cross-topic composite queries resolved deterministically from real verified chunks
    if "hsa_exam" in detected_topics and len(detected_topics) >= 2:
        res = _try_format_composite_hsa_and_topic(
            effective_question=effective_question,
            requested_codes=requested_codes,
            subject_hint=subject_hint,
            packed_rows=packed_rows,
            detected_topics=detected_topics,
            english=english,
        )
        if res is not None:
            return res

    if "enrolment" in detected_topics and (
        "contact" in detected_topics or "applications" in detected_topics or len(detected_topics) >= 2
    ):
        res = _try_format_composite_enrolment(packed_rows, english=english)
        if res is not None:
            return res

    if topic == "methods" or "methods" in detected_topics:
        res = _try_format_methods_with_scores(question, packed_rows, english=english)
        if res is not None:
            return res

    # Verified multi-year or multi-programme comparisons (e.g. 2026 vs 2025, CN1 vs CN8)
    effective_topic = topic or (next(iter(detected_topics)) if len(detected_topics) == 1 else None)
    if effective_topic in {"cutoff", "tuition", "entry_threshold"} and (
        len(target_years or []) > 1 or bool(missing_years) or len(requested_codes) >= 2
    ):
        res = _try_format_comparison(
            effective_question=effective_question,
            topic=effective_topic,
            requested_codes=requested_codes,
            subject_hint=subject_hint,
            packed_rows=packed_rows,
            target_years=list(target_years or []),
            missing_years=list(missing_years or []),
            english=english,
        )
        if res is not None:
            return res

    # Verified multi-topic lookup for a single programme (e.g. cutoff + tuition after partial clarification)
    tabular_topics = [t for t in ("cutoff", "tuition", "entry_threshold") if t in detected_topics]
    if len(tabular_topics) >= 2 and (len(requested_codes) == 1 or (subject_hint and len(requested_codes) <= 1)):
        fmt_map = {
            "cutoff": _format_cutoff_row,
            "tuition": _format_tuition_row,
            "entry_threshold": _format_threshold_row,
        }
        parts, used = [], []
        for idx_topic in tabular_topics:
            t_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == idx_topic]
            matched = [r for r in t_rows if _match_row_to_programme(r, requested_codes, subject_hint)]
            if matched:
                text = fmt_map[idx_topic](matched[0], english=english)
                if text:
                    used.append(matched[0])
                    parts.append(re.sub(r"\s*\[1\]\.$", f" [E{len(used)}].", text))
        if len(parts) >= 2:
            return "\n\n".join(parts), used, True

    if "tuition" in detected_topics and "cutoff" in detected_topics and not requested_codes and not subject_hint:
        res = _try_format_general_tuition(packed_rows, english=english)
        if res is not None:
            txt, used_rows, used_e = res
            extra = (
                "\n\nFor the admission cutoff score, which programme would you like to check?"
                if english else
                "\n\nCòn về **điểm chuẩn** (hoặc học phí riêng từng ngành), bạn muốn tra cho **ngành nào**?"
            )
            return txt + extra, used_rows, used_e

    if not topic:
        return None
    # Keep multi-part or nuanced comparison queries on LLM reasoning.
    if len(detected_topics - {"hsa_exam"}) > 1 and topic != "programmes":
        return None
    folded = fold_text(effective_question)
    if _COMPARISON_OR_NUANCE_RE.search(folded):
        return None

    if topic == "tuition" and not requested_codes and not subject_hint:
        res = _try_format_general_tuition(packed_rows, english=english)
        if res is not None:
            return res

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
