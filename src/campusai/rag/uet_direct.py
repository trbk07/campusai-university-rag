"""Direct verified answers from structured UET corpus rows without LLM calls."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher
import re

from campusai.rag.uet_evidence import asks_institution_code, candidate_bonus_field, candidate_preference_field, normalize_student_query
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


@dataclass(frozen=True)
class AdmissionScoreEntry:
    """Structured admission score record separated by year, programme, method, type, scale, and tie-breaker."""

    year: int
    code: str
    name: str
    method: str
    score_type: str  # "cutoff" | "entry_threshold"
    scale: int
    raw_score: str
    decimal_score: Decimal | None
    tie_breaker: str
    row: dict


_HSA_CONVERSION_LINE_RE = re.compile(
    r"\bHSA\s*(\d{2,3})\s*[:\-–—]\s*(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:điểm\s*A00|điểm|/30)?(?:[^.\n]*?thứ\s*hạng\s*(\d{1,2}(?:[.,]\d{1,2})?%))?",
    re.I,
)
_HSA_EXPLICIT_SCORE_RE = re.compile(
    r"\bhsa(?:\s+(?:dat|đạt|duoc|được|muc|mức|goc|gốc|diem|điểm|la|là))?\s*(\d{2,3}(?:[.,]\d{1,2})?)(?:\s*/\s*150)?\b",
    re.I,
)
_HSA_RAW_NUMBER_RE = re.compile(r"\b(\d{2,3})\s*(?:/\s*150|(?:điểm|diem)\s+(?:gốc|goc|thô|tho))\b", re.I)
_HSA_NUMBER_BEFORE_CONVERSION_RE = re.compile(
    r"(?<![\w.,])(\d{2,3}(?:[.,]\d{1,2})?)\s+(?:điểm|diem)\s+"
    r"(?:(?:quy\s+)?(?:đổi|doi)|tương\s+đương|tuong\s+duong)\s+"
    r"(?:(?:sang|ra|về|ve)\s+)?(?:a00|thang\s*(?:(?:điểm|diem)\s*)?30)\b",
    re.I,
)
_HSA_SCALE_150_RE = re.compile(
    r"\b(?:thang\s*(?:diem\s*)?150|/\s*150|diem\s+hsa\s+goc|hsa\s+goc|hsa\s+tho|raw\s+hsa|150[\s-]*point)\b",
    re.I,
)


def explicit_hsa_score(question: str):
    if not re.search(r"\bhsa\b", question, re.I):
        return None
    explicit = _HSA_EXPLICIT_SCORE_RE.search(question) or _HSA_RAW_NUMBER_RE.search(question)
    if explicit is not None:
        return explicit
    # A table heading can separate HSA from the score. The number must still
    # directly introduce an A00/30 conversion, rather than merely occur nearby.
    if re.search(r"\b(?:sat|ielts|toefl|thpt)\b", question, re.I):
        return None
    matches = list(_HSA_NUMBER_BEFORE_CONVERSION_RE.finditer(question))
    return matches[0] if len(matches) == 1 else None


def _infer_score_scale(raw_score: str, fields: dict[str, str], content: str) -> int:
    lower_c = content.lower()
    if "/150" in raw_score or "thang 150" in lower_c or "thang điểm 150" in lower_c:
        return 150
    if "/1600" in raw_score or "thang 1600" in lower_c:
        return 1600
    dec = _to_decimal(raw_score)
    if dec is not None:
        if dec > Decimal("160"):
            return 1600
        if dec > Decimal("35"):
            return 150
    return 30


def _parse_admission_score_entry(row: dict, *, score_type: str) -> AdmissionScoreEntry | None:
    content = str(row.get("content") or "")
    fields = _parse_pipe_fields(content)
    if not _has_canonical_subject(fields):
        return None
    code, name = _extract_code_and_name(fields)
    year = row.get("metadata", {}).get("admission_year")
    if not name or not isinstance(year, int):
        return None
    if score_type == "entry_threshold":
        raw_score = fields.get("ngưỡng đầu vào") or ""
        if not raw_score:
            return None
        return AdmissionScoreEntry(
            year=year,
            code=code.upper(),
            name=name,
            method="unified_30",
            score_type="entry_threshold",
            scale=_infer_score_scale(raw_score, fields, content),
            raw_score=raw_score.strip(),
            decimal_score=_to_decimal(raw_score),
            tie_breaker="",
            row=row,
        )
    multi_methods = [
        (k.upper(), fields[k])
        for k in ("thpt", "đgnl", "sat", "ielts")
        if k in fields
    ]
    if len(multi_methods) > 1:
        raw_score = ", ".join(f"{m}: {v}" for m, v in multi_methods)
        return AdmissionScoreEntry(
            year=year,
            code=code.upper(),
            name=name,
            method="multi_method",
            score_type="cutoff",
            scale=30,
            raw_score=raw_score,
            decimal_score=None,
            tie_breaker=fields.get("tiêu chí phụ", "").strip(),
            row=row,
        )
    raw_score = (
        fields.get("điểm trúng tuyển")
        or fields.get("điểm chuẩn")
        or fields.get("điểm chuẩn thpt")
        or fields.get("thpt")
        or ""
    )
    if not raw_score:
        return None
    method = "thpt" if ("điểm chuẩn thpt" in fields or "thpt" in fields) else "unified_30"
    return AdmissionScoreEntry(
        year=year,
        code=code.upper(),
        name=name,
        method=method,
        score_type="cutoff",
        scale=_infer_score_scale(raw_score, fields, content),
        raw_score=raw_score.strip(),
        decimal_score=_to_decimal(raw_score),
        tie_breaker=fields.get("tiêu chí phụ", "").strip(),
        row=row,
    )


def _extract_hsa_conversion_table(rows: list[dict], year: int) -> dict:
    """Dynamically parse official HSA-to-A00/30 conversion table and formula for a specific admission year."""
    entries: dict[int, tuple[str, Decimal, str, dict]] = {}
    formula_row: dict | None = None
    rule_row: dict | None = None
    for row in rows:
        meta = row.get("metadata") or {}
        if meta.get("admission_year") != year or meta.get("status") != "official":
            continue
        content = str(row.get("content") or "")
        low = content.lower()
        if meta.get("topic") == "methods" and "hsa" in low:
            if "2.2.2." in low and rule_row is None:
                rule_row = row
            if ("điểm xt" in low or "diem xt" in low or "công thức" in low) and "hsa" in low and formula_row is None:
                formula_row = row
            if "quy đổi" in low or "bảng tra" in low or "a00" in low:
                for m in _HSA_CONVERSION_LINE_RE.finditer(content):
                    hsa_int = int(m.group(1))
                    a00_str = m.group(2).strip()
                    a00_dec = _to_decimal(a00_str)
                    pct = (m.group(3) or "").strip()
                    if 40 <= hsa_int <= 150 and a00_dec is not None and Decimal("0") < a00_dec <= Decimal("30"):
                        entries.setdefault(hsa_int, (a00_str, a00_dec, pct, row))
                fields = _parse_pipe_fields(content)
                if "hsa" in fields and ("a00" in fields or "điểm quy đổi" in fields or "thang 30" in fields):
                    h_dec = _to_decimal(fields.get("hsa"))
                    a_raw = fields.get("a00") or fields.get("điểm quy đổi") or fields.get("thang 30") or ""
                    a_dec = _to_decimal(a_raw)
                    if h_dec is not None and h_dec == int(h_dec) and a_dec is not None and 40 <= h_dec <= 150 and 0 < a_dec <= 30:
                        pct = fields.get("thứ hạng (%)") or fields.get("thứ hạng", "")
                        if re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?\s*%?", pct) and 0 <= _to_decimal(pct) <= 100:
                            pct = pct.rstrip("% ").strip() + "%"
                        else:
                            pct = ""
                        entries.setdefault(int(h_dec), (a_raw.strip(), a_dec, pct, row))
    return {
        "year": year,
        "entries": entries,
        "formula_row": formula_row,
        "rule_row": rule_row,
    }


def verified_hsa_table_comparison(question: str, items: list[dict], *, year: int, english: bool):
    """Compare two named HSA rows, or report the published endpoints."""
    folded = fold_text(question)
    if not re.search(r"\bhsa\b", folded) or not re.search(r"\b(?:quy doi|a00|conversion|convert)\b", folded):
        return None
    if re.search(r"\b(?:sat|ielts|toefl|thpt|uu tien|diem cong|bonus|priority|cutoff|trung tuyen)\b", folded):
        return None
    pair = re.search(
        r"\b(\d{2,3})\s+(?:va|and|voi|so voi|khac|versus|vs\.?)\s+(?:hsa\s+)?(\d{2,3})\b",
        folded,
    )
    numbers = re.findall(r"\b\d+(?:[.,]\d+)?\b", re.sub(r"\b20\d{2}\b", "", folded))
    if not (pair and numbers == list(pair.groups()) and _COMP_CUE_RE.search(folded)):
        if numbers or not re.search(r"\b(?:dau mut|tu bao nhieu den bao nhieu|dai diem|endpoints|lowest and highest)\b", folded):
            return None
        pair = None

    entries = _extract_hsa_conversion_table(items, year)["entries"]
    if not entries:
        return None
    if pair is None:
        low, high = min(entries), max(entries)
        text = (
            f"The published HSA conversion table for {year} covers {low}–{high} on the 150-point scale [E1] [E2]."
            if english else
            f"Bảng quy đổi HSA năm {year} công bố từ {low} đến {high} điểm HSA trên thang 150 [E1] [E2]."
        )
        return text, [entries[low][3], entries[high][3]]
    left, right = map(int, pair.groups())
    if left == right or left not in entries or right not in entries:
        return None
    first, second = entries[left], entries[right]
    difference = abs(first[1] - second[1])
    if english:
        text = (f"UET {year}: HSA {left} → {first[1]:.2f}/30 [E1]; HSA {right} → {second[1]:.2f}/30 [E2]. "
                f"The converted scores differ by {difference:.2f} points before any additions.")
    else:
        first_vi, second_vi, difference_vi = (
            f"{value:.2f}".replace(".", ",") for value in (first[1], second[1], difference)
        )
        text = (f"UET {year}: HSA {left} → {first_vi}/30 [E1]; HSA {right} → {second_vi}/30 [E2]. "
                f"Điểm quy đổi chênh {difference_vi} điểm trước các khoản cộng.")
    return text, [first[3], second[3]]


def _try_format_hsa_score_or_cutoff(
    *,
    question: str,
    effective_question: str,
    requested_codes: set[str],
    subject_hint: str,
    packed_rows: list[dict],
    all_items: list[dict] | None,
    target_years: list[int] | None,
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Handle HSA /150 score evaluation and HSA-vs-/30 cutoff queries with explicit scale separation."""
    folded_q = fold_text(question)
    folded_eff = fold_text(effective_question)
    combined_folded = f"{folded_q} {folded_eff}"
    if not re.search(r"\bhsa\b", combined_folded):
        return None
    # Do not intercept 2027 provisional HSA exam schedule/format queries or composite IELTS+methods queries.
    if re.search(r"\b(?:lich\s+thi|ky\s+thi|dinh\s+huong|du\s+kien|to\s+chuc|cau\s+truc\s+de)\b", folded_q) and not _HSA_EXPLICIT_SCORE_RE.search(question):
        return None
    if re.search(r"\b(?:ielts|toefl|sat)\b", folded_q) and not _HSA_SCALE_150_RE.search(folded_q):
        return None

    hsa_score_m = explicit_hsa_score(question) or explicit_hsa_score(effective_question)
    asks_150_scale = bool(_HSA_SCALE_150_RE.search(folded_q) or _HSA_SCALE_150_RE.search(folded_eff))
    asks_cutoff_or_admit = bool(
        re.search(
            r"\b(?:diem\s+chuan|diem\s+trung\s+tuyen|trung\s+tuyen|bao\s+nhieu\s+hsa|can\s+bao\s+nhieu|"
            r"da\s+do|co\s+do|de\s+do|de\s+dau|chac\s+do|cutoff|pass|admitted)\b",
            combined_folded,
        )
    )
    asks_distinguish = bool(
        re.search(r"\b(?:phan\s+biet|khac\s+nhau|nguong\s+(?:nop\s+ho\s+so|dau\s+vao))\b", combined_folded)
    )
    if not (hsa_score_m or asks_150_scale or (asks_cutoff_or_admit and (requested_codes or subject_hint))):
        return None

    pool = list(all_items or packed_rows)
    # Determine target year strictly without cross-year substitution.
    target_year: int | None = None
    if target_years:
        target_year = target_years[0]
    else:
        yr_m = re.search(r"\b(20\d{2})\b", question) or re.search(r"\b(20\d{2})\b", effective_question)
        if yr_m:
            target_year = int(yr_m.group(1))
        else:
            row_years = [
                int(r["metadata"]["admission_year"])
                for r in packed_rows
                if isinstance(r.get("metadata", {}).get("admission_year"), int)
            ]
            if row_years:
                target_year = max(row_years)
    if target_year is None:
        return None

    conv = _extract_hsa_conversion_table(pool, target_year)
    entries = conv["entries"]
    formula_row = conv["formula_row"]
    rule_row = conv["rule_row"]

    # Match cutoff & entry_threshold entries for the requested programme in target_year.
    cutoff_entry: AdmissionScoreEntry | None = None
    thresh_entry: AdmissionScoreEntry | None = None
    all_thresh_rows_year = [
        r for r in pool
        if (r.get("metadata") or {}).get("topic") == "entry_threshold"
        and (r.get("metadata") or {}).get("admission_year") == target_year
    ]
    for r in pool:
        meta = r.get("metadata") or {}
        if meta.get("admission_year") != target_year:
            continue
        if meta.get("topic") == "cutoff" and cutoff_entry is None:
            if _match_row_to_programme(r, requested_codes, subject_hint):
                cutoff_entry = _parse_admission_score_entry(r, score_type="cutoff")
        elif meta.get("topic") == "entry_threshold" and thresh_entry is None:
            if _match_row_to_programme(r, requested_codes, subject_hint):
                thresh_entry = _parse_admission_score_entry(r, score_type="entry_threshold")

    if cutoff_entry is None and thresh_entry is None and not entries and rule_row is None and not all_thresh_rows_year:
        return None

    used: list[dict] = []
    sections: list[str] = []

    def ref(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    prog_label = (
        f"{cutoff_entry.name} ({cutoff_entry.code})"
        if cutoff_entry and cutoff_entry.code
        else (
            f"{thresh_entry.name} ({thresh_entry.code})"
            if thresh_entry and thresh_entry.code
            else (cutoff_entry.name if cutoff_entry else (thresh_entry.name if thresh_entry else ""))
        )
    )

    # Optional distinction between entry threshold and admission cutoff
    if asks_distinguish:
        t_head = next((r for r in all_thresh_rows_year if "thống nhất với tất cả" in str(r.get("content") or "").lower()), None)
        t_ref = f" {ref(t_head)}" if t_head else (f" {ref(thresh_entry.row)}" if thresh_entry else "")
        c_ref = f" {ref(cutoff_entry.row)}" if cutoff_entry else ""
        if english:
            sections.append(
                f"**Entry threshold vs. admission cutoff ({target_year}):** "
                f"The **entry threshold** (on the 30-point converted scale) is the minimum floor required to submit an application for a programme{t_ref}; "
                f"meeting the entry threshold does **not** mean admission. The **admission cutoff** is the final qualifying score on the 30-point scale (plus tie-breaker if applied) required to be admitted{c_ref}."
            )
        else:
            sections.append(
                f"**Phân biệt ngưỡng nộp hồ sơ (ngưỡng đầu vào) và điểm trúng tuyển (điểm chuẩn) năm {target_year}:**\n"
                f"- **Ngưỡng đầu vào (thang 30 sau quy đổi):** mức điểm tối thiểu để đủ điều kiện đăng ký xét tuyển vào ngành{t_ref} — đạt ngưỡng **chưa có nghĩa là đã đỗ**.\n"
                f"- **Điểm trúng tuyển / điểm chuẩn (thang 30):** mức điểm xét tuyển tối thiểu (kèm tiêu chí phụ nếu có) để trúng tuyển chính thức vào ngành{c_ref}."
            )

    if hsa_score_m:
        conversion_only = not (requested_codes or subject_hint or asks_cutoff_or_admit or asks_distinguish)
        raw_hsa_str = hsa_score_m.group(1).replace(",", ".")
        hsa_dec = _to_decimal(raw_hsa_str)
        hsa_int = int(hsa_dec) if hsa_dec is not None and hsa_dec == int(hsa_dec) else None
        hsa_disp = raw_hsa_str.replace(".", ",") if not english else raw_hsa_str

        if hsa_int is not None and hsa_int in entries:
            a00_str, a00_dec, pct_str, conv_row = entries[hsa_int]
            c_ref = ref(conv_row)
            a00_disp = a00_str.replace(",", ".") if english else a00_str
            f_note = ""
            if formula_row is not None:
                f_ref = ref(formula_row)
                formula_text = str(formula_row["content"]).split(" | ", 1)[0].strip()
                f_note = (
                    f" Official admission score formula: **{formula_text}** {f_ref}."
                    if english else
                    f" Công thức tính điểm xét tuyển: **{formula_text}** {f_ref}."
                )
            pct_note = (f" (xếp thứ hạng {pct_str})" if pct_str and not english else (f" (percentile {pct_str.replace(',', '.')})" if pct_str else ""))
            if english:
                sections.append(
                    f"**Official {target_year} HSA conversion:** Raw **HSA {hsa_disp}/150** converts to **{a00_disp}/30** (A00 scale, before bonus and priority points){pct_note} {c_ref}.{f_note}"
                )
            else:
                sections.append(
                    f"**Quy đổi HSA năm {target_year} theo bảng chính thức:** Mức **HSA {hsa_disp}/150** quy đổi sang thang 30 (tổ hợp A00) là **{a00_disp}/30** (trước điểm cộng và điểm ưu tiên){pct_note} {c_ref}.{f_note}"
                )
            if conversion_only:
                return "\n\n".join(sections), used, True
            # Compare against threshold & cutoff if available
            comp_lines: list[str] = []
            if thresh_entry and thresh_entry.decimal_score is not None:
                tr_ref = ref(thresh_entry.row)
                t_disp = thresh_entry.raw_score.replace(",", ".") if english else thresh_entry.raw_score
                meets_t = a00_dec >= thresh_entry.decimal_score
                if english:
                    comp_lines.append(
                        f"- **Entry threshold for {prog_label} ({target_year}):** **{t_disp}/30** {tr_ref} — converted score {a00_disp}/30 {'meets' if meets_t else 'is below'} the entry threshold before bonus/priority points."
                    )
                else:
                    comp_lines.append(
                        f"- **Ngưỡng đầu vào ngành {prog_label} năm {target_year}:** **{t_disp}/30** {tr_ref} — mức quy đổi {a00_disp}/30 **{'đạt' if meets_t else 'chưa đạt'} ngưỡng nộp hồ sơ** (chưa tính điểm cộng/ưu tiên)."
                    )
            elif all_thresh_rows_year:
                t_synth = _format_entry_threshold_synthesis(all_thresh_rows_year, ref, english=english)
                if t_synth:
                    comp_lines.append(f"- {t_synth}")
            if cutoff_entry and cutoff_entry.decimal_score is not None:
                cu_ref = ref(cutoff_entry.row)
                cu_disp = cutoff_entry.raw_score.replace(",", ".") if english else cutoff_entry.raw_score
                tb = f" (tiêu chí phụ: {cutoff_entry.tie_breaker})" if cutoff_entry.tie_breaker and not english else (f" (tie-breaker: {cutoff_entry.tie_breaker})" if cutoff_entry.tie_breaker else "")
                if english:
                    cmp_txt = "is below" if a00_dec < cutoff_entry.decimal_score else "reaches/exceeds"
                    comp_lines.append(
                        f"- **Admission cutoff for {prog_label} ({target_year}):** **{cu_disp}/30**{tb} {cu_ref} — converted score {a00_disp}/30 {cmp_txt} the cutoff before bonus/priority points."
                    )
                else:
                    cmp_txt = "thấp hơn" if a00_dec < cutoff_entry.decimal_score else "đạt/vượt"
                    comp_lines.append(
                        f"- **Điểm trúng tuyển ngành {prog_label} năm {target_year}:** **{cu_disp}/30**{tb} {cu_ref} — mức quy đổi {a00_disp}/30 đang **{cmp_txt}** điểm trúng tuyển nếu chưa tính điểm cộng và điểm ưu tiên."
                    )
            if comp_lines:
                sections.append("\n".join(comp_lines))
            if english:
                sections.append(
                    "**Conclusion:** Raw **HSA " + hsa_disp + "/150** alone does **not** guarantee admission. Final admission depends on converted score + eligible bonus points + priority points (capped at 30), programme entry conditions, tie-breaker criteria, and preference order."
                )
            else:
                sections.append(
                    f"**Kết luận:** Mức **HSA {hsa_disp}/150** **không tự động bảo đảm đỗ** (đạt ngưỡng đầu vào và trúng tuyển là hai bước khác nhau). Kết quả xét tuyển thực tế còn phụ thuộc tổng điểm xét sau khi cộng điểm khuyến khích/ưu tiên (nếu có), điều kiện hồ sơ, thứ tự nguyện vọng và tiêu chí phụ."
                )
        else:
            # Conversion table not present in indexed sources for target_year (or raw score out of table bounds)
            if thresh_entry:
                tr_ref = ref(thresh_entry.row)
                sections.append(
                    f"Ngưỡng đầu vào ngành {prog_label} năm {target_year}: **{thresh_entry.raw_score}/30** (thang 30 sau quy đổi) {tr_ref}."
                    if not english else
                    f"Entry threshold for {prog_label} ({target_year}): **{thresh_entry.raw_score.replace(',', '.')}/30** (30-point converted scale) {tr_ref}."
                )
            elif all_thresh_rows_year:
                t_synth = _format_entry_threshold_synthesis(all_thresh_rows_year, ref, english=english)
                if t_synth:
                    sections.append(t_synth)
            if cutoff_entry:
                cu_ref = ref(cutoff_entry.row)
                tb = f" (tiêu chí phụ: {cutoff_entry.tie_breaker})" if cutoff_entry.tie_breaker else ""
                sections.append(
                    f"Điểm trúng tuyển ngành {prog_label} năm {target_year}: **{cutoff_entry.raw_score}/30** (thang 30){tb} {cu_ref}."
                    if not english else
                    f"Admission cutoff for {prog_label} ({target_year}): **{cutoff_entry.raw_score.replace(',', '.')}/30** (30-point scale){tb} {cu_ref}."
                )
            if rule_row:
                r_ref = ref(rule_row)
                sections.append(
                    f"Quy định phương thức HSA năm {target_year}: áp dụng cho các ngành tuyển sinh khi đạt ngưỡng đầu vào theo thang 30 sau quy đổi {r_ref}."
                    if not english else
                    f"HSA admission rule ({target_year}): applies across programmes provided candidates meet the 30-point converted entry threshold {r_ref}."
                )
            if entries:
                lo_hsa, hi_hsa = min(entries), max(entries)
                if conversion_only:
                    sections.clear()
                    used.clear()
                table_ref = ref(entries[lo_hsa][3])
                gap_msg = (
                    f"Bảng quy đổi HSA năm {target_year} trong nguồn chính thức chỉ công bố dải từ **HSA {lo_hsa}/150 đến {hi_hsa}/150**, nên **không có dòng tra trực tiếp cho HSA {hsa_disp}/150** (hệ thống không tự nội suy/ngoại suy ngoài bảng công bố)."
                    if not english else
                    f"The official {target_year} HSA conversion table only covers **HSA {lo_hsa}/150 to {hi_hsa}/150**, so **HSA {hsa_disp}/150** is outside the published table (CampusAI does not interpolate or extrapolate beyond published rows)."
                )
            else:
                gap_msg = (
                    f"**Giới hạn dữ liệu đã tra:** Kho nguồn đã tra trong hệ thống hiện **chưa có bảng/công thức quy đổi điểm HSA thang 150 sang thang 30 cho năm {target_year}** (điều này không đồng nghĩa UET chưa công bố). Do đó, chưa thể quy đổi trực tiếp **HSA {hsa_disp}/150** sang thang 30 hay kết luận đã đỗ; bạn cần đối chiếu thêm bảng quy đổi HSA → thang 30 chính thức của kỳ {target_year}, điểm cộng khuyến khích và điểm ưu tiên (nếu có)."
                    if not english else
                    f"**Indexed-source limitation:** The sources currently indexed here do **not** include the {target_year} HSA (/150) to 30-point conversion table (this reflects indexed coverage, not necessarily whether UET has published it). Therefore, **HSA {hsa_disp}/150** cannot be converted or confirmed as admitted from these sources alone; you need the official {target_year} HSA-to-30 conversion table plus any bonus/priority points."
                )
            sections.append(f"{gap_msg} {table_ref}" if entries else gap_msg)
    else:
        # Case B: Asking what raw HSA /150 score is needed for admission/cutoff for a programme
        if cutoff_entry is not None:
            cu_ref = ref(cutoff_entry.row)
            cu_disp = cutoff_entry.raw_score.replace(",", ".") if english else cutoff_entry.raw_score
            tb_vi = f" (tiêu chí phụ: {cutoff_entry.tie_breaker})" if cutoff_entry.tie_breaker else ""
            tb_en = f" (tie-breaker: {cutoff_entry.tie_breaker})" if cutoff_entry.tie_breaker else ""
            if cutoff_entry.scale == 150:
                sections.append(
                    f"Năm {target_year}, điểm trúng tuyển theo phương thức HSA của ngành **{prog_label}** trên **thang 150** là **{cu_disp}/150**{tb_vi} {cu_ref}."
                    if not english else
                    f"For {target_year}, the HSA cutoff for **{prog_label}** on the **150-point scale** is **{cu_disp}/150**{tb_en} {cu_ref}."
                )
            else:
                if english:
                    sections.append(
                        f"For {target_year}, VNU-UET's published admission cutoff for **{prog_label}** is **{cu_disp}/30** on the **30-point scale**{tb_en} {cu_ref} — UET does **not** publish a single standalone raw HSA (/150) cutoff score that guarantees admission."
                    )
                else:
                    sections.append(
                        f"Năm {target_year}, thông báo điểm trúng tuyển ngành **{prog_label}** được công bố theo **thang 30** là **{cu_disp}/30**{tb_vi} {cu_ref} (đây là điểm xét tuyển trên thang 30, **không phải** điểm HSA gốc trên thang 150)."
                    )
                if thresh_entry is not None:
                    tr_ref = ref(thresh_entry.row)
                    sections.append(
                        f"- **Ngưỡng đầu vào (thang 30 sau quy đổi):** **{thresh_entry.raw_score}/30** {tr_ref}."
                        if not english else
                        f"- **Entry threshold (30-point converted scale):** **{thresh_entry.raw_score.replace(',', '.')}/30** {tr_ref}."
                    )
                if entries and cutoff_entry.decimal_score is not None:
                    f_note = ""
                    if formula_row is not None:
                        f_ref = ref(formula_row)
                        f_note = (
                            f" Theo công thức xét tuyển HSA năm {target_year}: **Điểm XT = (điểm HSA quy đổi + điểm cộng (nếu có)) + điểm ưu tiên (nếu có)** {f_ref}."
                            if not english else
                            f" Official {target_year} formula: `Điểm XT = (converted HSA + bonus points if any) + priority points if any` {f_ref}."
                        )
                    # Find smallest HSA raw score whose converted A00 score >= cutoff (strictly before bonus/priority)
                    qualifying = [
                        (h_score, a_str, a_dec, row)
                        for h_score, (a_str, a_dec, _, row) in sorted(entries.items())
                        if a_dec >= cutoff_entry.decimal_score
                    ]
                    if qualifying:
                        min_h, min_a_str, _, min_row = qualifying[0]
                        m_ref = ref(min_row)
                        if english:
                            sections.append(
                                f"**Reference against the {target_year} HSA → A00 (/30) conversion table:**{f_note} "
                                f"Strictly before any bonus or priority points, the lowest indexed raw HSA score converting to at least {cu_disp}/30 is **HSA {min_h}/150 → {min_a_str.replace(',', '.')}/30** {m_ref}. "
                                f"However, this **cannot be treated as a single guaranteed raw HSA cutoff**, because final admission score depends on bonus points, priority points, application conditions, and tie-breaker criteria{tb_en}."
                            )
                        else:
                            sections.append(
                                f"**Đối chiếu với bảng quy đổi HSA → A00 (thang 30) năm {target_year}:**{f_note} "
                                f"Nếu xét thuần túy **trước điểm cộng và điểm ưu tiên**, mức thấp nhất trong bảng đạt từ {cu_disp}/30 là **HSA {min_h}/150 → {min_a_str}/30** {m_ref}. "
                                f"Tuy nhiên, **không thể suy ra một mức điểm HSA gốc cố định bảo đảm đỗ**, vì điểm xét tuyển thực tế còn cộng thêm điểm khuyến khích/ưu tiên (nếu có) và áp dụng điều kiện hồ sơ, tiêu chí phụ{tb_vi}."
                            )
                else:
                    if english:
                        sections.append(
                            f"**Why no raw /150 HSA figure is given:** The sources currently indexed for {target_year} only contain the **30-point** admission cutoff ({cu_disp}/30) and do **not** include the {target_year} HSA (/150) → 30-point conversion table (this reflects indexed coverage, not whether UET has published one). To compare a raw HSA score on the 150-point scale, you need the official {target_year} HSA-to-30 conversion table, plus applicable bonus points, priority points, and tie-breaker conditions."
                        )
                    else:
                        sections.append(
                            f"**Giải thích về thang 150:** Kho nguồn đã tra cho năm {target_year} hiện **chỉ có điểm trúng tuyển theo thang 30 ({cu_disp}/30)** và **chưa có bảng/công thức quy đổi HSA thang 150 sang thang 30** (lưu ý: đây là giới hạn nguồn đã tra trong chỉ mục, không khẳng định UET chưa công bố). Để đối chiếu mức HSA gốc trên thang 150, bạn cần tra thêm bảng quy đổi HSA → thang 30 chính thức của kỳ {target_year}, cộng điểm khuyến khích/ưu tiên (nếu có) và kiểm tra tiêu chí phụ{tb_vi}."
                        )
        else:
            return None

    if not sections or not used:
        return None
    return "\n\n".join(sections), used, True


_CANDIDATE_SCORE_RE = re.compile(
    r"(?:(?:dat|đạt|duoc|được|muc|mức|diem|điểm|neu|nếu|la|là|co|có|voi|với|dung|đúng)\s+)*"
    r"(\d{2}(?:[.,]\d{1,2})?)\s*(?:diem|điểm|/\s*30|\b(?=\s*(?:nv\s*\d|nguyen\s+vong|thi\s+sao|co\s+do|co\s+cua)))",
    re.I,
)
_TIEBREAK_NV_RE = re.compile(r"\bnv\s*(?:<=|≤)\s*(\d{1,2})\b", re.I)
_TIEBREAK_BONUS_RE = re.compile(r"(?:đc|điểm cộng)\s*(?:<=|≤)\s*(\d+(?:[.,]\d+)?)", re.I)
_PRIOR_CANDIDATE_SCORE_RE = re.compile(r"\bso với điểm xét tuyển trước đó là (\d{2}(?:[.,]\d{1,2})?)/30\b", re.I)


def _cutoff_priority_note(rows, cutoff_row):
    source = cutoff_row.get("metadata") or {}
    url = source.get("canonical_url")
    if not url:
        return None
    return next((row for row in rows if (meta := row.get("metadata") or {}).get("topic") == "cutoff_tiebreak"
                 and meta.get("admission_year") == source.get("admission_year")
                 and meta.get("canonical_url") == url), None)


def _describe_bonus_boundary(rule, question, preference, *, english):
    """Explain the published numeric fields without predicting an admission outcome."""
    bonus_limit = _TIEBREAK_BONUS_RE.search(rule)
    if bonus_limit is None:
        return ""
    field = candidate_bonus_field(question)
    if field is None:
        if english:
            return " To compare against this rule, what are your bonus points (ĐC)?"
        return " Bạn có bao nhiêu **điểm cộng (ĐC)**? Cần giá trị này để đối chiếu tiêu chí phụ."
    bonus = _to_decimal(field.group(1))
    ceiling = _to_decimal(bonus_limit.group(1))
    show = lambda value: _fmt_vi_num(value).replace(",", ".") if english else _fmt_vi_num(value)
    if english:
        relation = "above" if bonus > ceiling else "equal to" if bonus == ceiling else "below"
        text = f" Your bonus of **{show(bonus)}** is {relation} the published bonus boundary of **{show(ceiling)}**."
        if _TIEBREAK_NV_RE.search(rule) and preference is None:
            text += " What is your preference rank?"
    else:
        relation = "cao hơn" if bonus > ceiling else "bằng" if bonus == ceiling else "thấp hơn"
        text = f" Điểm cộng của bạn là **{show(bonus)}**, {relation} mốc điểm cộng công bố **{show(ceiling)}**."
        if _TIEBREAK_NV_RE.search(rule) and preference is None:
            text += " Bạn đặt ngành này ở nguyện vọng thứ mấy?"
    return text


def verified_cutoff_priority(question, rows, *, year, subject_hint, english):
    """Answer an explicit policy lookup using the note and the matching result row."""
    folded = fold_text(question)
    if not re.search(r"\b(?:tieu chi phu|tie breaker|tie break)\b", folded):
        return None
    if _CANDIDATE_SCORE_RE.search(question) or candidate_preference_field(question) or candidate_bonus_field(question):
        return None
    notes = [row for row in rows if (meta := row.get("metadata") or {}).get("topic") == "cutoff_tiebreak"
             and meta.get("admission_year") == year]
    if len(notes) != 1:
        return None
    note = notes[0]
    text = (
        "For applicants tied at the end of the list, UET prioritizes lower bonus points and then higher preference rank."
        if english else
        "Khi nhiều thí sinh bằng điểm xét ở cuối danh sách, UET ưu tiên **điểm cộng thấp hơn**, rồi đến **thứ tự nguyện vọng cao hơn**."
    )
    if not subject_hint:
        return text + " [1]", [note]
    codes = {code.upper() for code in re.findall(r"\bCN\d+\b", subject_hint, re.I)}
    if len(codes) > 1:
        return None
    matched = [row for row in rows if (meta := row.get("metadata") or {}).get("topic") == "cutoff"
               and meta.get("admission_year") == year and _cutoff_priority_note(notes, row)
               and _match_row_to_programme(row, codes, subject_hint)]
    if len(matched) != 1 or not (entry := _parse_admission_score_entry(matched[0], score_type="cutoff")):
        return None
    cutoff_label = r"(?:diem chuan|diem trung tuyen|(?:admission )?cutoff(?: score)?)"
    tie_label = r"(?:tieu chi phu|tie break(?:er)?)"
    if re.search(rf"\b(?:{cutoff_label}\s+(?:va|kem|cung|and|with)\s+{tie_label}|"
                 rf"{tie_label}\s+(?:va|kem|cung|and|with)\s+{cutoff_label})\b", folded):
        lead = _format_cutoff_row(matched[0], english=english)
        if lead:
            return f"{lead}\n\n{text} [1]", [matched[0], note]
    label = f"**{entry.name} ({entry.code})**"
    if entry.tie_breaker:
        lead = (f"{label} lists **{entry.tie_breaker}** in the {year} cutoff table." if english
                else f"Bảng điểm trúng tuyển {year} ghi tiêu chí phụ của {label} là **{entry.tie_breaker}**.")
    else:
        lead = (f"The {year} cutoff table has no separate tie-break entry for {label}." if english
                else f"Ô tiêu chí phụ của {label} trong bảng điểm trúng tuyển {year} để trống.")
    return f"{lead} [1]\n\n{text} [1]", [matched[0], note]


def _try_format_cutoff_with_candidate_score(
    *,
    question: str,
    effective_question: str,
    cutoff_row: dict,
    packed_rows: list[dict],
    english: bool,
    all_items: list[dict] | None = None,
) -> tuple[str, list[dict], bool] | None:
    """Compare a candidate's explicit score (and optional preference NV) against a verified cutoff & tie-breaker."""
    # Extract candidate score from current user question ONLY (never from history or year numbers).
    m_sc = _CANDIDATE_SCORE_RE.search(question)
    if not m_sc:
        return None
    u_score = _to_decimal(m_sc.group(1))
    if u_score is None or not (Decimal("10") <= u_score <= Decimal("30")):
        return None
    entry = _parse_admission_score_entry(cutoff_row, score_type="cutoff")
    if entry is None or entry.decimal_score is None or entry.scale != 30:
        return None

    m_nv = candidate_preference_field(question)
    u_nv = int(m_nv.group(1)) if m_nv else None
    # An NV-only threshold cannot decide a combined rule that also uses point bonuses.
    tb_m = _TIEBREAK_NV_RE.fullmatch(entry.tie_breaker.strip()) if entry.tie_breaker else None
    max_nv = int(tb_m.group(1)) if tb_m else None

    prog_label = f"{entry.name} ({entry.code})" if entry.code else entry.name
    u_disp = _fmt_vi_num(u_score).replace(",", ".") if english else _fmt_vi_num(u_score)
    c_disp = entry.raw_score.replace(",", ".") if english else entry.raw_score
    tb_vi = f" (tiêu chí phụ: **{entry.tie_breaker}**)" if entry.tie_breaker else ""
    tb_en = f" (tie-breaker: **{entry.tie_breaker}**)" if entry.tie_breaker else ""

    selected = [cutoff_row]
    thresh_rows = [
        r for r in packed_rows
        if (r.get("metadata") or {}).get("topic") == "entry_threshold"
        and (r.get("metadata") or {}).get("admission_year") == entry.year
        and _extract_code_and_name(_parse_pipe_fields(r.get("content", "")))[0].upper() == entry.code
    ]
    thresh_line = ""
    if thresh_rows:
        t_entry = _parse_admission_score_entry(thresh_rows[0], score_type="entry_threshold")
        if t_entry:
            selected.append(thresh_rows[0])
            t_disp = t_entry.raw_score.replace(",", ".") if english else t_entry.raw_score
            thresh_line = (
                f"\n- **Entry threshold ({entry.year}, /30):** **{t_disp}/30** [E2]."
                if english else
                f"\n- **Ngưỡng đầu vào năm {entry.year} (thang 30):** **{t_disp}/30** [E2]."
            )

    if u_score == entry.decimal_score:
        if entry.tie_breaker:
            tb_rule_vi = (
                f"Tiêu chí phụ (**{entry.tie_breaker}**) chỉ áp dụng khi thí sinh có **điểm xét tuyển bằng đúng điểm trúng tuyển ({c_disp}/30)** ở cuối danh sách, xét theo đúng thứ tự công bố [E1]."
            )
            tb_rule_en = (
                f"The tie-breaker (**{entry.tie_breaker}**) applies **only** when candidates tie at the exact cutoff score (**{c_disp}/30**) at the bottom of the list, evaluated in published order [E1]."
            )
            if u_nv is not None and max_nv is not None:
                if u_nv > max_nv:
                    verdict_vi = f"Với mức đúng **{u_disp}/30** và đặt **NV{u_nv}**, điều kiện tiêu chí phụ **{entry.tie_breaker}** **không đạt** theo mốc năm {entry.year} [E1]."
                    verdict_en = f"At exactly **{u_disp}/30** with preference **NV{u_nv}**, the published tie-breaker **{entry.tie_breaker}** is **not met** for {entry.year} [E1]."
                else:
                    verdict_vi = f"Với mức đúng **{u_disp}/30** và đặt **NV{u_nv}**, thí sinh đáp ứng mốc điểm trúng tuyển và tiêu chí phụ **{entry.tie_breaker}** của năm {entry.year} [E1]."
                    verdict_en = f"At **{u_disp}/30** with preference **NV{u_nv}**, the {entry.year} cutoff and tie-breaker **{entry.tie_breaker}** are met [E1]."
            else:
                verdict_vi = f"Vì **{u_disp}/30** bằng đúng điểm trúng tuyển, bạn cần kiểm tra điều kiện tiêu chí phụ **{entry.tie_breaker}** [E1]."
                verdict_en = f"Because **{u_disp}/30** equals the cutoff, the tie-breaker **{entry.tie_breaker}** must be satisfied [E1]."
            bonus_detail = _describe_bonus_boundary(entry.tie_breaker, question, u_nv, english=english)
            comp_block = tb_rule_en if english else tb_rule_vi
            if not bonus_detail:
                comp_block += f" {verdict_en if english else verdict_vi}"
            note = _cutoff_priority_note(all_items or packed_rows, cutoff_row)
            if note:
                selected.append(note)
                source_ref = f"[E{len(selected)}]"
                if english:
                    comp_block += f" UET prioritizes lower bonus points first, then higher preference rank {source_ref}."
                else:
                    comp_block += f" UET ưu tiên **điểm cộng thấp hơn**, sau đó mới xét **thứ tự nguyện vọng cao hơn** {source_ref}."
            comp_block += bonus_detail
        else:
            comp_block = (
                f"Your score (**{u_disp}/30**) equals the {entry.year} cutoff (**{c_disp}/30**) [E1]."
                if english else
                f"Mức **{u_disp}/30** bằng đúng điểm trúng tuyển năm {entry.year} (**{c_disp}/30**) [E1]."
            )
    elif u_score > entry.decimal_score:
        tb_note_vi = (
            f" **Tiêu chí phụ ({entry.tie_breaker}) không áp dụng** ở mức điểm này (chỉ dùng khi đồng điểm ở cuối danh sách) [E1]."
            if entry.tie_breaker else ""
        )
        tb_note_en = (
            f" The **tie-breaker ({entry.tie_breaker}) does not apply** at this score (tie-breakers only apply to ties at the cutoff) [E1]."
            if entry.tie_breaker else ""
        )
        comp_block = (
            f"**{u_disp}/30** is above the {entry.year} admission cutoff (**{c_disp}/30**) for **{prog_label}** [E1].{tb_note_en}"
            if english else
            f"Mức **{u_disp}/30** cao hơn điểm trúng tuyển năm {entry.year} của ngành **{prog_label}** (**{c_disp}/30**) [E1].{tb_note_vi}"
        )
    else:
        comp_block = (
            f"**{u_disp}/30** is below the {entry.year} admission cutoff (**{c_disp}/30**) for **{prog_label}** [E1]."
            if english else
            f"Mức **{u_disp}/30** thấp hơn điểm trúng tuyển năm {entry.year} của ngành **{prog_label}** (**{c_disp}/30**) [E1]."
        )
    prior = _PRIOR_CANDIDATE_SCORE_RE.search(question)
    if prior and entry.tie_breaker:
        prior_score = _to_decimal(prior.group(1))
        if prior_score == entry.decimal_score and u_score != entry.decimal_score:
            comp_block += (
                f" The previous **{c_disp}/30** scenario was at the cutoff, where the tie-breaker may apply [E1]."
                if english else
                f" Trường hợp trước ở **{c_disp}/30** bằng mốc công bố nên cần xét tiêu chí phụ khi đồng điểm cuối danh sách [E1]."
            )

    if english:
        ans = (
            f"CampusAI cannot guarantee admission; below is the official {entry.year} reference benchmark for **{prog_label}** (30-point scale):\n\n"
            f"- **Admission cutoff ({entry.year}, /30):** **{c_disp}/30**{tb_en} [E1].{thresh_line}\n"
            f"- **Comparison for {u_disp}/30:** {comp_block}\n\n"
            f"Note: Admission requires meeting all eligibility rules, subject-combination/conversion rules, and valid preference ordering."
        )
    else:
        ans = (
            f"CampusAI không thể cam kết đỗ hay trượt; dưới đây là mốc tham khảo chính thức năm {entry.year} của ngành **{prog_label}** (thang 30):\n\n"
            f"- **Điểm trúng tuyển năm {entry.year} (thang 30):** **{c_disp}/30**{tb_vi} [E1].{thresh_line}\n"
            f"- **Đối chiếu mức {u_disp}/30:** {comp_block}\n\n"
            f"Lưu ý: Kết quả thực tế còn phụ thuộc điều kiện hồ sơ, quy tắc quy đổi/điểm ưu tiên và thứ tự nguyện vọng hợp lệ."
        )
    return ans, selected, True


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
        scalar_by_year: dict[int, tuple[Decimal, str, int]] = {}
        table_by_year: dict[int, tuple[Decimal | None, str, str, int]] = {}
        for idx, (yr, row) in enumerate(year_rows, 1):
            text = formatter(row, english=english)
            if not text:
                continue
            text = re.sub(r"\s*\[1\]\.$", f" [E{idx}].", text)
            parts.append(text)
            used.append(row)
            if topic == "cutoff":
                code, name, dec, raw_lbl = _cutoff_scalar(row)
                prog_lbl = f"{name} ({code})" if code else name
                if prog_lbl and raw_lbl:
                    table_by_year[yr] = (dec, raw_lbl, prog_lbl, len(used))
                if dec is not None:
                    scalar_by_year[yr] = (dec, prog_lbl, len(used))
        if not parts:
            return None

        eff_folded = fold_text(effective_question)
        wants_table = bool(re.search(r"\b(?:bang|table|\d+\s*(?:dong|hang)|hai\s*(?:dong|hang)|ba\s*(?:dong|hang))\b", eff_folded))
        table_only = bool(re.search(r"\b(?:chi\s+bang|dung\s+(?:\d+|hai|ba)\s*(?:dong|hang)|table\s+only)\b", eff_folded))
        if wants_table and len(table_by_year) >= 2:
            chron = sorted(table_by_year.keys())
            label = table_by_year[chron[-1]][2]
            if english:
                rows_md = [
                    "| Year | Programme | Admission cutoff (/30) | Source |",
                    "| --- | --- | --- | --- |",
                ]
            else:
                rows_md = [
                    "| Năm | Ngành | Điểm trúng tuyển (thang 30) | Nguồn |",
                    "| --- | --- | --- | --- |",
                ]
            for yr in chron:
                dec, raw_lbl, prog_l, e_idx = table_by_year[yr]
                val_str = raw_lbl.replace(",", ".") if (english and dec is not None) else raw_lbl
                rows_md.append(f"| {yr} | {prog_l} | {val_str} | [E{e_idx}] |")
            for m_yr in sorted(missing_years):
                miss_cell = "Not in indexed sources" if english else "Chưa có dữ liệu trong nguồn đã tra"
                rows_md.append(f"| {m_yr} | {label} | {miss_cell} | — |")
            return "\n".join(rows_md), used, True

        # Compute exact verified difference when 2 comparable years are present
        if len(scalar_by_year) == 2 and len(year_rows) == 2 and not table_only:
            y_recent, y_prev = sorted(scalar_by_year.keys(), reverse=True)
            v_recent, label, _ = scalar_by_year[y_recent]
            v_prev, _, _ = scalar_by_year[y_prev]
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
        elif len(table_by_year) >= 3:
            chron = sorted(table_by_year.keys())
            label = table_by_year[chron[-1]][2]
            if english:
                rows_md = [f"**Multi-year cutoff summary for {label} ({chron[0]}–{chron[-1]}):**", "", "| Year | Cutoff | Change vs prior year | Ref |", "| --- | --- | --- | --- |"]
            else:
                rows_md = [f"**Tổng hợp điểm chuẩn {label} giai đoạn {chron[0]}–{chron[-1]}:**", "", "| Năm | Điểm trúng tuyển | Biến động so với năm trước | Nguồn |", "| --- | --- | --- | --- |"]
            prev_val: Decimal | None = None
            for yr in chron:
                dec, raw_lbl, _, e_idx = table_by_year[yr]
                if dec is not None:
                    val_str = _fmt_vi_num(dec).replace(",", ".") if english else _fmt_vi_num(dec)
                    if prev_val is None:
                        delta_str = "Mốc đầu" if not english else "Baseline"
                    else:
                        d = dec - prev_val
                        delta_str = (
                            f"+{_fmt_vi_num(d)}" if d > 0 else (_fmt_vi_num(d) if d < 0 else "0")
                        ) + (" pts" if english else " điểm")
                else:
                    val_str = raw_lbl
                    delta_str = "Theo từng phương thức" if not english else "Per method"
                rows_md.append(f"| {yr} | {val_str} | {delta_str} | [E{e_idx}] |")
                prev_val = dec
            parts.append("\n".join(rows_md))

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


_ENROL_DOC_ITEMS: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("giấy khai sinh", "birth certificate", re.compile(r"\b(?:giay\s+khai\s+sinh|khai\s+sinh|birth\s+certificate)\b")),
    ("học bạ", "high-school transcript", re.compile(r"\b(?:hoc\s+ba|transcript)\b")),
    ("giấy chứng nhận tốt nghiệp", "graduation certificate", re.compile(r"\b(?:giay\s+chung\s+nhan\s+tot\s+nghiep|bang\s+tot\s+nghiep|graduation\s+certificate)\b")),
    ("giấy báo trúng tuyển", "admission notice", re.compile(r"\b(?:giay\s+bao\s+(?:trung\s+tuyen|nhap\s+hoc)|admission\s+letter)\b")),
    ("CCCD / căn cước công dân", "citizen ID (CCCD)", re.compile(r"\b(?:cccd|can\s+cuoc(?:\s+cong\s+dan)?|cmnd)\b")),
    ("giấy khám sức khỏe", "health certificate", re.compile(r"\b(?:giay\s+kham\s+suc\s+khoe|kham\s+suc\s+khoe|health\s+certificate)\b")),
    ("ảnh thẻ", "ID photo", re.compile(r"\b(?:anh\s+the|anh\s+3x4|anh\s+4x6)\b")),
    ("giấy chuyển nghĩa vụ quân sự", "military service transfer", re.compile(r"\b(?:nghia\s+vu\s+quan\s+su|nvqs)\b")),
    ("sơ yếu lý lịch / lý lịch sinh viên", "student resume/profile", re.compile(r"\b(?:so\s+yeu\s+ly\s+lich|ly\s+lich\s+sinh\s+vien)\b")),
)


def _classify_enrolment_row_stage(row: dict) -> str:
    """Classify an enrolment record into its procedural stage from content/URL."""
    content_f = fold_text(str(row.get("content") or ""))
    url_f = str((row.get("metadata") or {}).get("canonical_url") or "").lower()
    if "minh chung theo ho so" in content_f or "minh chung xet tuyen" in content_f or "studenthub" in content_f:
        return "application_proof"
    if "xac nhan nhap hoc" in content_f and "ho so nhap hoc" not in content_f:
        return "admission_confirmation"
    if "nhap hoc truc tiep" in content_f or "nop truc tiep" in content_f or "ban giay" in content_f:
        if "nhap hoc truc tuyen" in content_f or "nop truc tuyen" in content_f or "scan pdf" in content_f:
            return "enrolment_both"
        return "enrolment_in_person"
    if "nhap hoc truc tuyen" in content_f or "nop truc tuyen" in content_f or "scan pdf" in content_f or "thu-tuc-nhap-hoc" in url_f:
        return "enrolment_online"
    return "enrolment_general"


def _try_format_multi_metric_programme_table(
    *,
    effective_question: str,
    requested_codes: set[str],
    packed_rows: list[dict],
    all_items: list[dict] | None,
    detected_topics: set[str],
    target_years: list[int] | None,
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Build a multi-programme, multi-metric Markdown table with explicit missing-cell coverage."""
    metric_topics = [t for t in ("tuition", "cutoff", "entry_threshold") if t in detected_topics]
    if len(requested_codes) < 2 or len(metric_topics) < 2:
        return None
    pool = list(all_items or packed_rows)
    target_year = (target_years[0] if target_years else None)
    if target_year is None:
        yr_m = re.search(r"\b(20\d{2})\b", effective_question)
        if yr_m:
            target_year = int(yr_m.group(1))
        else:
            yrs = [
                int(r["metadata"]["admission_year"])
                for r in packed_rows
                if isinstance(r.get("metadata", {}).get("admission_year"), int)
            ]
            target_year = max(yrs) if yrs else None

    # Preserve order of programme codes as mentioned in the question
    ordered_codes: list[str] = []
    for m in re.finditer(r"\b(CN\d+)\b", effective_question, re.I):
        c = m.group(1).upper()
        if c in requested_codes and c not in ordered_codes:
            ordered_codes.append(c)
    for c in sorted(requested_codes):
        if c not in ordered_codes:
            ordered_codes.append(c)

    used: list[dict] = []

    def ref(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    col_headers = {
        "tuition": ("Học phí (năm học)", "Tuition fee"),
        "cutoff": ("Điểm trúng tuyển (thang 30)", "Cutoff (/30)"),
        "entry_threshold": ("Ngưỡng đầu vào (/30)", "Entry threshold (/30)"),
    }
    headers = (["Programme"] if english else ["Ngành"]) + [
        col_headers[t][1] if english else col_headers[t][0] for t in metric_topics
    ]
    rows_md = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    found_any = False
    for code in ordered_codes:
        prog_name = ""
        cells: list[str] = []
        for t in metric_topics:
            matched_row = None
            for r in pool:
                meta = r.get("metadata") or {}
                if meta.get("topic") != t:
                    continue
                if target_year is not None and meta.get("admission_year") != target_year:
                    continue
                if _match_row_to_programme(r, {code}, ""):
                    matched_row = r
                    break
            if matched_row is None:
                cells.append("Not in indexed sources" if english else "Chưa có dữ liệu trong nguồn đã tra")
                continue
            found_any = True
            fields = _parse_pipe_fields(matched_row.get("content", ""))
            _, name = _extract_code_and_name(fields)
            if name and not prog_name:
                prog_name = name
            r_tag = ref(matched_row)
            if t == "tuition":
                fee_key = next((k for k in fields if k.startswith("học phí")), None)
                fee_val = fields.get(fee_key, "").strip() if fee_key else ""
                cells.append(f"{fee_val} {r_tag}" if fee_val else ("Not in indexed sources" if english else "Chưa có dữ liệu trong nguồn đã tra"))
            elif t == "cutoff":
                entry = _parse_admission_score_entry(matched_row, score_type="cutoff")
                if entry:
                    tb = f" ({entry.tie_breaker})" if entry.tie_breaker else ""
                    sc = entry.raw_score.replace(",", ".") if english else entry.raw_score
                    cells.append(f"{sc}/{entry.scale}{tb} {r_tag}")
                else:
                    cells.append("Not in indexed sources" if english else "Chưa có dữ liệu trong nguồn đã tra")
            elif t == "entry_threshold":
                entry = _parse_admission_score_entry(matched_row, score_type="entry_threshold")
                if entry:
                    sc = entry.raw_score.replace(",", ".") if english else entry.raw_score
                    cells.append(f"{sc}/{entry.scale} {r_tag}")
                else:
                    cells.append("Not in indexed sources" if english else "Chưa có dữ liệu trong nguồn đã tra")
        prog_disp = f"{prog_name} ({code})" if prog_name else code
        rows_md.append("| " + " | ".join([prog_disp, *cells]) + " |")
    if not found_any or not used:
        return None
    return "\n".join(rows_md), used, True


def _try_format_composite_enrolment(
    packed_rows: list[dict],
    *,
    english: bool,
    question: str = "",
    effective_question: str = "",
    all_items: list[dict] | None = None,
    target_years: list[int] | None = None,
) -> tuple[str, list[dict], bool] | None:
    """Synthesize enrolment checklist vs application proofs cleanly by stage, cohort, and requested document item."""
    q_folded = fold_text(question)
    eff_folded = fold_text(effective_question or question)
    pool = list(packed_rows)
    eff_years = set(target_years or []) or {
        int(r["metadata"]["admission_year"])
        for r in packed_rows
        if isinstance(r.get("metadata", {}).get("admission_year"), int)
    }
    if all_items:
        existing_ids = {id(r) for r in pool}
        for r in all_items:
            if id(r) in existing_ids:
                continue
            meta = r.get("metadata") or {}
            if meta.get("topic") == "enrolment" and (not eff_years or meta.get("admission_year") in eff_years):
                pool.append(r)
                existing_ids.add(id(r))

    enrol_rows = [r for r in pool if (r.get("metadata") or {}).get("topic") == "enrolment"]
    app_rows = [r for r in pool if (r.get("metadata") or {}).get("topic") == "applications"]
    contact_rows = [r for r in pool if (r.get("metadata") or {}).get("topic") == "contact"]
    if not enrol_rows:
        return None

    # Separate actual enrolment-checklist rows from online application-proof rows.
    checklist_rows = [r for r in enrol_rows if _classify_enrolment_row_stage(r) != "application_proof"]
    studenthub_row = next((r for r in enrol_rows if "studenthub" in str(r.get("content") or "").lower()), None)
    proof_rows = [r for r in enrol_rows if "minh chứng theo hồ sơ" in str(r.get("content") or "").lower()]

    # Detect if the user asked specifically about a single document item (e.g. "chỉ nói giấy khai sinh cần bản nào").
    requested_items = [
        (vi_lbl, en_lbl, pat)
        for vi_lbl, en_lbl, pat in _ENROL_DOC_ITEMS
        if pat.search(q_folded)
    ]
    cohort_m = re.search(r"\b(K\d{2}|QH-\d{4})\b", f"{question} {effective_question}", re.I)
    cohort_lbl = cohort_m.group(1).upper() if cohort_m else ""
    yr_val = next(iter(sorted(eff_years, reverse=True)), None)
    scope_lbl = " ".join(filter(None, [cohort_lbl, f"năm {yr_val}" if yr_val and not english else (str(yr_val) if yr_val else "")]))

    used: list[dict] = []

    def add_row(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    # Case 1: Specific document-item query (e.g. birth certificate original vs copy)
    if requested_items:
        vi_lbl, en_lbl, pat = requested_items[0]
        matching_rows = [r for r in checklist_rows if pat.search(fold_text(str(r.get("content") or "")))]
        if not matching_rows:
            matching_rows = [r for r in enrol_rows if pat.search(fold_text(str(r.get("content") or "")))]
        if matching_rows:
            lines: list[str] = []
            for row in matching_rows[:3]:
                stage = _classify_enrolment_row_stage(row)
                ref = add_row(row)
                stage_tag = {
                    "enrolment_online": ("Hồ sơ nhập học trực tuyến", "Online enrolment"),
                    "enrolment_in_person": ("Hồ sơ nhập học trực tiếp", "In-person enrolment"),
                    "enrolment_both": ("Hồ sơ nhập học (trực tuyến & trực tiếp)", "Enrolment (online & in-person)"),
                    "application_proof": ("Minh chứng đăng ký xét tuyển trực tuyến", "Online application proof"),
                    "admission_confirmation": ("Xác nhận nhập học", "Admission confirmation"),
                }.get(stage, ("Hướng dẫn nhập học", "Enrolment guide"))
                tag = stage_tag[1] if english else stage_tag[0]
                # Extract the sentence(s) mentioning the requested document so the answer is laser-focused.
                raw_txt = " ".join(str(row.get("content") or "").split())
                sents = [s.strip() for s in re.split(r"(?<=[.;])\s+|\n+|\s*\|\s*", raw_txt) if s.strip()]
                rel = [s for s in sents if pat.search(fold_text(s))]
                snippet = "; ".join(rel[:2]) if rel else raw_txt
                lines.append(f"- **{tag}:** {snippet} {ref}")
            hdr = (
                f"Regarding **{en_lbl}**" + (f" ({scope_lbl})" if scope_lbl else "") + ":"
                if english else
                f"Quy định đối với **{vi_lbl}**" + (f" ({scope_lbl})" if scope_lbl else "") + ":"
            )
            return hdr + "\n" + "\n".join(lines), used, True
        # Requested item is NOT present in indexed enrolment records: report gap honestly!
        ref_row = checklist_rows[0] if checklist_rows else (studenthub_row or proof_rows[0])
        ref = add_row(ref_row)
        if english:
            ans = (
                f"The VNU-UET sources currently indexed" + (f" for {scope_lbl}" if scope_lbl else "")
                + f" do **not** specify whether **{en_lbl}** requires an original or certified copy "
                f"(the indexed enrolment records here only cover online admission-application proofs on Studenthub, not the full post-admission enrolment checklist) {ref}. "
                f"Please check the official VNU-UET enrolment instructions for {scope_lbl or 'your cohort'} before preparing hard-copy documents."
            )
        else:
            ans = (
                f"Kho nguồn UET đã tra" + (f" cho {scope_lbl}" if scope_lbl else "")
                + f" hiện **chưa có hướng dẫn chi tiết về bản chính hay bản sao của {vi_lbl}** "
                f"(dữ liệu nhập học trong chỉ mục hiện chủ yếu là bảng **minh chứng đăng ký xét tuyển trực tuyến** trên Studenthub, chưa gồm danh mục chi tiết hồ sơ nhập học) {ref}. "
                f"Bạn cần đối chiếu trực tiếp thông báo hướng dẫn thủ tục nhập học chính thức của UET cho {scope_lbl or 'khóa tuyển sinh'} để xác nhận yêu cầu bản chính/bản sao y."
            )
        return ans, used, True

    asks_enrolment_checklist = bool(
        re.search(r"\b(?:ho\s+so\s+nhap\s+hoc|thu\s+tuc\s+nhap\s+hoc|ban\s+chinh|ban\s+sao|nhap\s+hoc\s+truc\s+tiep|nhap\s+hoc\s+truc\s+tuyen)\b", eff_folded)
    )
    asks_application_proof = bool(
        re.search(r"\b(?:minh\s+chung|studenthub|xet\s+tuyen\s+truc\s+tuyen)\b", eff_folded)
    )

    sections: list[str] = []

    # If the corpus has actual enrolment checklist rows (online/in-person), prioritize them for checklist queries!
    if checklist_rows and (asks_enrolment_checklist or not asks_application_proof):
        online_rows = [r for r in checklist_rows if _classify_enrolment_row_stage(r) in {"enrolment_online", "enrolment_both", "enrolment_general"}]
        inperson_rows = [r for r in checklist_rows if _classify_enrolment_row_stage(r) in {"enrolment_in_person", "enrolment_both"}]
        confirm_rows = [r for r in checklist_rows if _classify_enrolment_row_stage(r) == "admission_confirmation"]
        if confirm_rows:
            c_lines = [f"- {' '.join(str(r.get('content') or '').split())} {add_row(r)}" for r in confirm_rows[:2]]
            sections.append(("**Admission confirmation:**\n" if english else "**Xác nhận nhập học:**\n") + "\n".join(c_lines))
        if online_rows:
            o_lines = [f"- {' '.join(str(r.get('content') or '').split())} {add_row(r)}" for r in online_rows[:4]]
            sections.append(("**Online enrolment dossier:**\n" if english else "**Hồ sơ nhập học trực tuyến:**\n") + "\n".join(o_lines))
        if inperson_rows:
            p_lines = [f"- {' '.join(str(r.get('content') or '').split())} {add_row(r)}" for r in inperson_rows[:4]]
            sections.append(("**In-person enrolment dossier:**\n" if english else "**Hồ sơ nhập học trực tiếp:**\n") + "\n".join(p_lines))

    # If user asked for enrolment checklist (especially original vs copy) and the index ONLY has application proofs:
    if asks_enrolment_checklist and not checklist_rows and (proof_rows or studenthub_row):
        if english:
            sections.append(
                f"**Stage distinction ({scope_lbl or 'VNU-UET'}):** *Online application proofs* (submitted on Studenthub to verify admission criteria) and the *post-admission enrolment dossier* (online/in-person original & certified-copy checklist) are two separate stages. "
                f"The sources currently indexed here only contain the **online application proof** table below and do **not** yet include the full original-vs-copy enrolment checklist."
            )
        else:
            sections.append(
                f"**Phân biệt giai đoạn ({scope_lbl or 'UET'}):** *Minh chứng đăng ký xét tuyển* (nộp online trên Studenthub để đối chiếu phương thức trúng tuyển) và *hồ sơ nhập học* (danh mục giấy tờ bản chính/bản sao nộp trực tuyến và trực tiếp sau khi xác nhận nhập học) là hai bộ tài liệu khác nhau. "
                f"Kho nguồn đã tra trong hệ thống hiện **chưa có danh mục chi tiết hồ sơ nhập học (phân biệt bản chính/bản sao)** cho {scope_lbl or 'khóa này'}, mà mới có phần **minh chứng đăng ký xét tuyển trực tuyến** dưới đây:"
            )

    if (proof_rows or studenthub_row) and (asks_application_proof or not checklist_rows):
        if proof_rows:
            def _tt_order(r: dict) -> int:
                tt = _parse_pipe_fields(r.get("content", "")).get("tt", "")
                m = re.search(r"\d+", tt)
                return int(m.group(0)) if m else 99

            items_text = []
            for row in sorted(proof_rows, key=_tt_order):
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
                "**Online admissions application proofs** (submitted per admission method):"
                if english else
                "**Minh chứng theo hồ sơ đăng ký xét tuyển trực tuyến** (theo từng phương thức trúng tuyển):"
            )
            sections.append(intro + "\n" + "\n".join(items_text))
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


def _format_entry_threshold_synthesis(
    thresh_rows: list[dict],
    ref_fn,
    *,
    english: bool,
) -> str:
    """Dynamically summarize retrieved entry_threshold rules and tier values."""
    t_head = next((r for r in thresh_rows if "thống nhất với tất cả" in r.get("content", "").lower()), None)
    t_refs = [
        r for r in thresh_rows
        if r is not t_head and _to_decimal(_parse_pipe_fields(r.get("content", "")).get("ngưỡng đầu vào")) is not None
    ]
    if not t_head and not t_refs:
        return ""
    by_val: dict[str, list[tuple[str, str, dict]]] = {}
    for row in t_refs:
        fields = _parse_pipe_fields(row.get("content", ""))
        code, name = _extract_code_and_name(fields)
        val = fields.get("ngưỡng đầu vào", "").strip()
        if val:
            by_val.setdefault(val, []).append((code, name, row))
    parts: list[str] = []
    if t_head:
        h_ref = ref_fn(t_head)
        year = t_head.get("metadata", {}).get("admission_year") or ""
        if english:
            parts.append(
                f"For {year}, VNU-UET applies the minimum entry threshold uniformly across all admission methods and subject combinations "
                f"(on a 30-point converted scale, already including regional and priority points) {h_ref}."
            )
        else:
            parts.append(
                f"Ngưỡng bảo đảm chất lượng đầu vào năm {year} được áp dụng thống nhất với tất cả các phương thức và tổ hợp xét tuyển "
                f"(sau khi quy đổi về thang điểm 30, đã bao gồm điểm ưu tiên khu vực và đối tượng) {h_ref}."
            )
    if by_val:
        tier_lines: list[str] = []
        for val, items_list in sorted(by_val.items(), key=lambda kv: -(_to_decimal(kv[0]) or Decimal(0))):
            refs = "".join(ref_fn(r) for _, _, r in items_list)
            labels = ", ".join(f"{name} ({code})" if code else name for code, name, _ in items_list)
            if english:
                tier_lines.append(f"- **Minimum threshold {val} (30-point scale):** {labels} {refs}")
            else:
                tier_lines.append(f"- **Ngưỡng đầu vào {val} điểm (thang 30):** {labels} {refs}")
        subset_note = ""
        if len(t_refs) < 20:
            subset_note = (
                f" (showing the {len(t_refs)} programme threshold records retrieved in context)"
                if english else
                f" (theo {len(t_refs)} bản ghi ngưỡng đầu vào từng ngành đã truy xuất)"
            )
        intro = (
            f"Published entry-threshold groups{subset_note}:"
            if english else
            f"Các mức ngưỡng đầu vào cụ thể theo từng nhóm ngành{subset_note}:"
        )
        parts.append(intro + "\n" + "\n".join(tier_lines))
    return "\n\n".join(parts)


def _try_format_methods_with_scores(
    question: str,
    packed_rows: list[dict],
    *,
    english: bool,
    all_items: list[dict] | None = None,
    target_years: list[int] | None = None,
) -> tuple[str, list[dict], bool] | None:
    """Answer admission methods combined with IELTS / HSA / SAT scores & thresholds from verified corpus tables."""
    folded = fold_text(question)
    # Match against raw question first so decimal scores like 6.5 / 7.5 are never split by fold_text
    ielts_m = re.search(
        r"\bielts(?:\s+academic)?(?:\s+(?:dat|đạt|duoc|được|muc|mức|band|score|of|la|là|tu|từ))*\s*(\d+(?:[.,]\d+)?)\b"
        r"|\b(\d+(?:[.,]\d+)?)\s*(?:diem\s+|điểm\s+)?ielts(?:\s+academic)?\b",
        question,
        re.I,
    )
    hsa_m = re.search(r"\bhsa\s*(\d+(?:[.,]\d+)?)\b", question, re.I)
    sat_m = re.search(r"\bsat\s*(\d+(?:[.,]\d+)?)(?:\s*/\s*\d+)?\b", question, re.I)
    asks_sat = bool(re.search(r"\bsat\b", folded))
    asks_hsa = bool(re.search(r"\bhsa\b", folded))
    asks_threshold = bool(re.search(r"\b(?:nguong|diem toi thieu|diem san|minimum score|entry threshold)\b", folded))
    asks_online_cert = bool(
        re.search(r"\b(?:ielts|toefl)\b", folded)
        and re.search(r"\b(?:online|truc tuyen|o nha|tai nha|home edition|internet)\b", folded)
    )
    asks_plain_methods = bool(
        re.search(
            r"\b(?:nhung\s+phuong\s+thuc|cac\s+phuong\s+thuc|phuong\s+thuc\s+(?:nao|gi|xet\s+tuyen|tuyen\s+sinh)|"
            r"may\s+phuong\s+thuc|what\s+(?:admission\s+)?methods)\b",
            folded,
        )
        and not re.search(
            r"\b(?:uu\s+tien|cong\s+diem|quy\s+doi|ho\s+so|minh\s+chung|nguon\s+tuyen|dieu\s+kien|thang\s+diem|cong\s+thuc)\b",
            folded,
        )
    )
    if not (
        ielts_m
        or hsa_m
        or sat_m
        or asks_online_cert
        or asks_plain_methods
        or (asks_sat and asks_threshold)
        or (asks_hsa and asks_threshold)
    ):
        return None
    eff_years = set(target_years or []) or {
        int(r["metadata"]["admission_year"])
        for r in packed_rows
        if isinstance(r.get("metadata", {}).get("admission_year"), int)
    }
    methods_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "methods"]
    if all_items and (not methods_rows or (asks_sat and not any("2.2.3." in r.get("content", "").lower() for r in methods_rows)) or (asks_hsa and not any("2.2.2." in r.get("content", "").lower() for r in methods_rows))):
        extra_m = [
            r for r in all_items
            if r.get("metadata", {}).get("topic") == "methods"
            and (not eff_years or r.get("metadata", {}).get("admission_year") in eff_years)
            and r not in methods_rows
        ]
        methods_rows = methods_rows + extra_m
    thresh_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "entry_threshold"]
    if all_items and not thresh_rows and asks_threshold:
        thresh_rows = [
            r for r in all_items
            if r.get("metadata", {}).get("topic") == "entry_threshold"
            and (not eff_years or r.get("metadata", {}).get("admission_year") in eff_years)
        ]
    if not methods_rows and not thresh_rows:
        return None

    if asks_online_cert and not (ielts_m or hsa_m or sat_m):
        online_row = next(
            (r for r in methods_rows if "không chấp nhận chứng chỉ thi online" in r.get("content", "").lower()),
            None,
        )
        if online_row is not None:
            yr = online_row.get("metadata", {}).get("admission_year") or ""
            if english:
                ans = (
                    f"No — for {yr} undergraduate admissions, VNU-UET **does not accept online English certificates** "
                    f"(certificates must cover all 4 skills and remain valid within 2 years from the test date) [E1]."
                )
            else:
                ans = (
                    f"**Không.** Trong kỳ tuyển sinh năm {yr}, Trường ĐH Công nghệ (ĐHQGHN) **không chấp nhận chứng chỉ tiếng Anh thi online** "
                    f"(chứng chỉ phải đủ 4 kỹ năng và còn thời hạn sử dụng 2 năm kể từ ngày thi) [E1]."
                )
            return ans, [online_row], True

    overview_row = next((r for r in methods_rows if "2.2. phương thức tuyển sinh" in r.get("content", "").lower()), None)
    hsa_rule_row = next((r for r in methods_rows if "2.2.2." in r.get("content", "").lower()), None)
    sat_rule_row = next((r for r in methods_rows if "2.2.3." in r.get("content", "").lower()), None)

    if asks_sat and not sat_rule_row:
        return None
    if asks_hsa and not hsa_rule_row:
        return None
    if asks_threshold and (asks_sat or asks_hsa) and not thresh_rows:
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

    conv_row = None
    bonus_row = None
    if ielts_m:
        u_ielts = _to_decimal(ielts_m.group(1) or ielts_m.group(2))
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
            if in_band and any(k.startswith("điểm quy đổi") for k in fields):
                conv_row = (r, fields)
            elif in_band and any(k.startswith("điểm cộng khuyến khích") for k in fields):
                bonus_row = (r, fields)
        if conv_row:
            cr, cf = conv_row
            c_ref = ref(cr)
            conv_key = next(k for k in cf if k.startswith("điểm quy đổi"))
            conv_score = cf[conv_key]
            if english:
                conv_disp = conv_score.replace(",", ".")
                sections.append(
                    f"For IELTS Academic {cf['ielts academic']}: VNU-UET allows converting it to **{conv_disp}/10** for English in subject combinations containing English, "
                    f"or using bonus points for subject combinations/HSA exams without English (certificate must cover all 4 skills, be non-online, and remain valid within 2 years of test date) {c_ref}."
                )
            else:
                sections.append(
                    f"Với chứng chỉ IELTS Academic {cf['ielts academic']}: bạn có thể dùng để **quy đổi thành {conv_score} điểm** (thang 10) môn Tiếng Anh trong tổ hợp xét tuyển có môn Tiếng Anh, "
                    f"hoặc chuyển sang dùng điểm cộng khuyến khích cho tổ hợp không có Tiếng Anh / bài thi HSA không có môn Tiếng Anh (chỉ áp dụng khi chứng chỉ đủ 4 kỹ năng, không thi online và còn hạn 2 năm từ ngày thi) {c_ref}."
                )
        if bonus_row:
            br, bf = bonus_row
            b_ref = ref(br)
            bonus_key = next(k for k in bf if k.startswith("điểm cộng khuyến khích"))
            b_val = bf[bonus_key]
            cap_row = next((r for r in methods_rows if "5.2." in r.get("content", "").lower() or "tổng điểm cộng" in r.get("content", "").lower()), None)
            cap_ref = ref(cap_row) if cap_row else ""
            if english:
                b_disp = b_val.replace(",", ".")
                cap_note = f" Note that total bonus points cannot exceed 10% of the 30-point scale and total score cannot exceed 30 {cap_ref}." if cap_ref else ""
                sections.append(
                    f"Under the bonus-point rule for IELTS Academic {bf['ielts academic']}, the bonus is **{b_disp} point(s)** on a 30-point scale for non-English THPT combinations or into the HSA exam without English {b_ref}.{cap_note}"
                )
            else:
                cap_note = f" Tổng điểm cộng không vượt quá 10% thang tối đa và tổng điểm xét không vượt quá 30 {cap_ref}." if cap_ref else ""
                sections.append(
                    f"Nếu chọn phương án cộng điểm khuyến khích (thay cho quy đổi môn Tiếng Anh), mức IELTS {bf['ielts academic']} được cộng **{b_val} điểm (thang 30)** vào tổ hợp không có Tiếng Anh hoặc **vào bài thi HSA không có môn Tiếng Anh** {b_ref}.{cap_note}"
                )

    if sat_rule_row and asks_sat:
        s_ref = ref(sat_rule_row)
        sat_txt = sat_rule_row.get("content", "")
        val_m = re.search(r"thời hạn sử dụng\s+(\d+)\s+năm", sat_txt, re.I)
        validity_num = val_m.group(1) if val_m else "2"
        year_m = re.search(r"tuyển sinh năm\s+(20\d{2})", sat_txt, re.I)
        yr_str = year_m.group(1) if year_m else str(sat_rule_row.get("metadata", {}).get("admission_year") or "")
        if english:
            sections.append(
                f"For SAT admissions ({yr_str}): VNU-UET accepts SAT scores valid within **{validity_num} years** from the test date that meet each programme's entry threshold, "
                f"applicable to all {yr_str} undergraduate programmes {s_ref}."
            )
        else:
            sections.append(
                f"Về xét tuyển theo SAT năm {yr_str}: UET áp dụng cho tất cả các ngành tuyển sinh năm {yr_str} đối với thí sinh có điểm thi SAT còn thời hạn sử dụng **{validity_num} năm** kể từ ngày thi và đạt ngưỡng đầu vào do Trường ĐHCN quy định đối với từng ngành {s_ref}."
            )

    if hsa_rule_row and (hsa_m or asks_hsa):
        h_ref = ref(hsa_rule_row)
        hsa_txt = hsa_rule_row.get("content", "")
        val_m = re.search(r"thời hạn sử dụng\s+(\d+)\s+năm", hsa_txt, re.I)
        validity_num = val_m.group(1) if val_m else "2"
        year_m = re.search(r"tuyển sinh năm\s+(20\d{2})", hsa_txt, re.I)
        yr_str = year_m.group(1) if year_m else str(hsa_rule_row.get("metadata", {}).get("admission_year") or "")
        if hsa_m:
            hsa_val = hsa_m.group(1).replace(".", ",")
            t_head = next((r for r in thresh_rows if "thống nhất với tất cả" in r.get("content", "").lower()), None)
            t_refs = [r for r in thresh_rows if r is not t_head and _to_decimal(_parse_pipe_fields(r.get("content", "")).get("ngưỡng đầu vào")) is not None]
            thresh_note = ""
            if t_head or t_refs:
                sample_t = t_head or t_refs[0]
                tr_ref = ref(sample_t)
                vals = sorted(
                    {_parse_pipe_fields(r.get("content", "")).get("ngưỡng đầu vào", "").strip() for r in t_refs if _parse_pipe_fields(r.get("content", "")).get("ngưỡng đầu vào")},
                    reverse=True,
                )
                vals_text = " hoặc ".join(vals) if not english else " or ".join(vals)
                if english:
                    thresh_note = (
                        f" UET's {yr_str} unified quality entry threshold after conversion to the 30-point scale is {vals_text} depending on programme group {tr_ref}."
                        if vals_text else
                        f" Entry thresholds are applied uniformly on the 30-point scale after conversion {tr_ref}."
                    )
                else:
                    thresh_note = (
                        f" Ngưỡng bảo đảm chất lượng đầu vào năm {yr_str} (áp dụng sau khi quy đổi về thang 30, đã gồm điểm ưu tiên) là {vals_text} điểm tùy nhóm ngành {tr_ref}."
                        if vals_text else
                        f" Ngưỡng bảo đảm chất lượng đầu vào năm {yr_str} được áp dụng thống nhất sau khi quy đổi về thang 30 {tr_ref}."
                    )
            if english:
                ielts_clause = (
                    "While valid IELTS bonus points can be combined into the non-English HSA track under section 2.2.4, "
                    if ielts_m else ""
                )
                sections.append(
                    f"Regarding your HSA score ({hsa_val}/150): HSA applies across all UET {yr_str} programmes if the certificate is within {validity_num} years of test date and meets each major's entry threshold {h_ref}.{thresh_note} "
                    f"What can/cannot be concluded: {ielts_clause}the sources currently indexed here do not include a raw HSA (/150) to 30-point conversion table for {yr_str} (this reflects indexed coverage, not necessarily whether UET has published it), so it is not possible to convert HSA {hsa_val}/150 to the 30-point scale or conclude whether you pass the threshold or gain admission without the official {yr_str} conversion table and any bonus/priority points."
                )
            else:
                ielts_clause = (
                    "Nếu chứng chỉ IELTS đạt đủ điều kiện (4 kỹ năng, còn hạn 2 năm, không thi online), bạn có thể dùng để cộng điểm khuyến khích vào xét tuyển theo HSA (nếu chọn phương án cộng khuyến khích thay cho quy đổi). Tuy nhiên, "
                    if ielts_m else ""
                )
                sections.append(
                    f"Về điểm HSA {hsa_val}/150: thí sinh dùng kết quả HSA còn hạn {validity_num} năm và đạt ngưỡng đầu vào từng ngành được xét tuyển tất cả các ngành năm {yr_str} {h_ref}.{thresh_note}\n\n"
                    f"Kết luận từ dữ liệu hiện có: {ielts_clause}**kho nguồn đã tra trong hệ thống hiện chưa có (chưa công bố trong chỉ mục) bảng/công thức quy đổi điểm HSA thang 150 sang thang 30 cho năm {yr_str}**, nên chưa thể tự quy đổi mức HSA {hsa_val}/150 sang thang 30 hay kết luận đạt ngưỡng/đỗ — bạn cần đối chiếu bảng quy đổi chính thức của kỳ {yr_str} cùng điểm cộng và điểm ưu tiên (nếu có)."
                )
        else:
            if english:
                sections.append(
                    f"For HSA admissions ({yr_str}): VNU-UET accepts HSA results valid within **{validity_num} years** from the test date across all {yr_str} undergraduate programmes, provided the candidate meets each programme's entry threshold {h_ref}."
                )
            else:
                sections.append(
                    f"Về xét tuyển theo điểm thi Đánh giá năng lực HSA năm {yr_str}: điểm thi HSA còn thời hạn sử dụng **{validity_num} năm** kể từ ngày thi và áp dụng cho **tất cả các ngành** tuyển sinh năm {yr_str} của UET nếu đạt ngưỡng đầu vào từng ngành {h_ref}."
                )

    if asks_threshold and thresh_rows and not hsa_m:
        thresh_block = _format_entry_threshold_synthesis(thresh_rows, ref, english=english)
        if thresh_block:
            sections.append(thresh_block)
        if asks_sat or asks_hsa:
            exam_label = "SAT (1600-scale)" if asks_sat else "HSA"
            if english:
                sections.append(
                    f"Note on raw {exam_label} minimum score: verified UET {sat_rule_row.get('metadata', {}).get('admission_year') if sat_rule_row else ''} sources do not publish a standalone raw {exam_label} floor score or raw-to-30 conversion table; candidates must meet the converted 30-point entry threshold for their chosen major."
                )
            else:
                exam_vi = "SAT (thang 1600)" if asks_sat else "HSA"
                sections.append(
                    f"Lưu ý về điểm thô tối thiểu: các nguồn công khai đã kiểm chứng của UET hiện **không công bố ngưỡng điểm thô riêng** hay bảng quy đổi điểm {exam_vi} sang thang 30, mà chỉ quy định ngưỡng đầu vào thống nhất theo thang điểm 30 sau quy đổi như trên."
                )

    plain_overview = (
        asks_plain_methods
        and eff_years == {2026}
        and overview_row is not None
        and overview_row.get("metadata", {}).get("admission_year") == 2026
    )
    min_sections = 1 if (
        plain_overview or (ielts_m and (conv_row or bonus_row)) or (sat_rule_row and asks_sat) or (hsa_rule_row and asks_hsa)
    ) else 2
    if len(sections) < min_sections:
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
    if "hsa_exam" not in detected_topics:
        return None
    hsa_res = _format_provisional_hsa_2027(packed_rows, english=english)
    if not hsa_res:
        return None
    hsa_text, hsa_rows = hsa_res
    used = list(hsa_rows)
    hsa_text = re.sub(r"\[1\]", lambda _m: "[E1]", hsa_text)
    sections = [hsa_text]

    hsa_rule_row = next(
        (r for r in packed_rows if r.get("metadata", {}).get("topic") == "methods" and "2.2.2." in r.get("content", "")),
        None,
    )
    if hsa_rule_row is not None and re.search(r"\b(?:hieu luc|thoi han|bao lau|het han)\b", fold_text(effective_question)):
        used.append(hsa_rule_row)
        r_ref = f"[E{len(used)}]"
        yr = hsa_rule_row.get("metadata", {}).get("admission_year") or "2026"
        val_m = re.search(r"thời hạn sử dụng\s+(\d+)\s+năm", hsa_rule_row.get("content", ""), re.I)
        validity = val_m.group(1) if val_m else "2"
        if english:
            sections.insert(0, f"For {yr} UET admissions, HSA scores have a validity of **{validity} years** from the test date across all programmes {r_ref}.")
        else:
            sections.insert(0, f"Đối với xét tuyển năm {yr}: điểm thi HSA có **thời hạn sử dụng {validity} năm** kể từ ngày thi và áp dụng cho tất cả các ngành nếu đạt ngưỡng đầu vào {r_ref}.")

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
    code = re.sub(r"\*+", "", code).strip()
    name = re.sub(r"\*+", "", name).strip()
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


def verified_annual_tuition(items: list[dict], *, code: str, year: int):
    """Find a source row with one consistent annual amount for this programme and year."""
    matches = []
    for row in items:
        meta = row.get("metadata", {})
        if (meta.get("topic"), meta.get("admission_year"), meta.get("status")) != ("tuition", year, "official"):
            continue
        fields = _parse_pipe_fields(row.get("content", ""))
        if not _has_canonical_subject(fields) or _extract_code_and_name(fields)[0] != code:
            continue
        fee_fields = [(key, amount) for key, amount in fields.items() if key.startswith("học phí")]
        if len(fee_fields) != 1:
            continue
        key, amount = fee_fields[0]
        if not re.fullmatch(rf"học phí năm học {year}\s*[-–—]\s*{year + 1}", key):
            continue
        match = re.fullmatch(r"(\d{1,3}(?:\.\d{3})+|\d+)\s*đồng", amount.strip())
        if match:
            matches.append((int(match[1].replace(".", "")), row))
    return matches[0] if matches and len({amount for amount, _ in matches}) == 1 else None


def annual_tuition_budget(items: list[dict], *, code: str, year: int, months: int, english: bool,
                          already_saved: int = 0):
    """Estimate voluntary monthly savings using the annual fee and user inputs."""
    verified = verified_annual_tuition(items, code=code, year=year)
    if verified is None or not 1 <= months <= 120 or already_saved < 0:
        return None
    annual, row = verified
    summary = _format_tuition_row(row, english=english)
    if not summary:
        return None
    remaining = max(annual - already_saved, 0)
    monthly = round(Decimal(remaining) / months)
    amount = f"{monthly:,}"
    if english:
        saved = (f" With **{already_saved:,} VND** already set aside, **{remaining:,} VND** remains."
                 if already_saved else "")
        answer = f"{summary}{saved} Saving over {months} months would take about **{amount} VND per month**. This is a personal budget estimate; check the university's payment notice for actual due dates."
    else:
        amount = amount.replace(",", ".")
        saved_amount = f"{already_saved:,}".replace(",", ".")
        remaining_amount = f"{remaining:,}".replace(",", ".")
        saved = (f" Bạn đã để riêng **{saved_amount} đồng**, nên còn **{remaining_amount} đồng**."
                 if already_saved else "")
        answer = f"{summary}{saved} Nếu dành đều trong {months} tháng, bạn cần khoảng **{amount} đồng/tháng**. Đây là khoản tự dành; lịch đóng học phí theo thông báo của trường."
    return answer, row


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


def _clean_quota(raw: str | None) -> tuple[str, bool]:
    if not raw:
        return "", False
    m = re.match(r"(\d+)", str(raw).strip())
    quota = m.group(1) if m else str(raw).strip()
    is_pilot = "*" in str(raw) or "thí điểm" in str(raw).lower()
    return quota, is_pilot


def _format_programme_row(row: dict, *, english: bool) -> str | None:
    fields = _parse_pipe_fields(row.get("content", ""))
    if not _has_canonical_subject(fields):
        return None
    code, name = _extract_code_and_name(fields)
    if not name:
        return None
    year = row.get("metadata", {}).get("admission_year")
    major_code = fields.get("mã ngành", "").strip()
    quota_raw = fields.get("số lượng tuyển sinh")
    quota, quota_pilot = _clean_quota(quota_raw)
    is_pilot = quota_pilot or "*" in name or "thí điểm" in row.get("content", "").lower()
    label = f"{name} ({code})" if code else name
    if english:
        parts = [f"In {year}, admission code {code or name} corresponds to **{name}**"]
        if major_code and major_code != code:
            parts.append(f"7-digit major code **{major_code}**")
        if quota:
            parts.append(f"admission quota **{quota}**")
        note = " (pilot training programme)" if is_pilot else ""
        return ", ".join(parts) + note + " [1]."
    parts = [f"Năm {year}, mã xét tuyển **{code}**" if code else f"Năm {year}, ngành **{name}**"]
    if code:
        parts[0] += f" là ngành **{name}**"
    if major_code and major_code != code:
        parts.append(f"mã ngành **{major_code}**")
    if quota:
        parts.append(f"chỉ tiêu tuyển sinh **{quota}**")
    note = " (lưu ý: đây là chương trình đào tạo thí điểm)" if is_pilot else ""
    return ", ".join(parts) + note + " [1]."


def verified_programme_choices(items: list[dict], codes: list[str], *, year: int):
    """Resolve model-proposed options only against official catalogue rows for the requested year."""
    rows_by_code = {}
    for row in items:
        meta = row.get("metadata") or {}
        if (meta.get("topic") != "programmes" or meta.get("status") != "official"
                or meta.get("admission_year") != year or not meta.get("canonical_url")):
            continue
        code, name = _extract_code_and_name(_parse_pipe_fields(row.get("content", "")))
        if code and name:
            rows_by_code.setdefault(code.upper(), (code.upper(), name.rstrip(" *"), row))
    return [rows_by_code[code] for code in dict.fromkeys(codes) if code in rows_by_code]


_CATALOGUE_MEMBERSHIP = re.compile(
    r"^(?:(?:o |tai )?(?:uet|vnu uet|truong) co (?:mo |tuyen(?: sinh)? |dao tao )?nganh "
    r"(?P<after>.+?)(?: nam (?P<after_year>20\d{2}))? (?:khong|ko)|"
    r"nganh (?P<before>.+?) co (?:trong (?:danh muc|(?:ky )?tuyen sinh)(?: cua)?|duoc tuyen tai) "
    r"(?:uet|vnu uet|truong)(?: nam (?P<before_year>20\d{2}))? (?:khong|ko))$"
)


def catalogue_membership(question: str, items: list[dict], *, default_year: int):
    """Check a named programme against the published catalogue for the requested year."""
    from campusai.rag.uet_evidence import _strip_negated_entity_spans

    cleaned = re.sub(r"([,;.!?]\s*)(?:mình|minh|em|tôi|toi)\s+(?=(?:không|khong|ko)\b)",
                     r"\1", question, flags=re.I)
    cleaned = _strip_negated_entity_spans(cleaned).rstrip("?.! ")
    if re.search(r"[,;!?]", cleaned):
        return None
    words = re.findall(r"[^\W_]+", cleaned)
    normalized = [fold_text(word) for word in words]
    match = _CATALOGUE_MEMBERSHIP.fullmatch(" ".join(normalized))
    if match is None:
        return None
    group = "after" if match["after"] else "before"
    name = match[group]
    if len(name.split()) > 12 or re.search(r"\b(?:20\d{2}|hay|hoac|lien quan|ve|nao|gi)\b", name):
        return None
    start = len(match.string[:match.start(group)].split())
    label = " ".join(words[start:start + len(name.split())])
    year = int(match[group + "_year"] or default_year)
    name = fold_text(normalize_student_query(label))

    covered_pages = {}
    related = False
    for row in items:
        meta = row.get("metadata", {})
        if (meta.get("topic"), meta.get("status"), meta.get("admission_year")) != ("programmes", "official", year):
            continue
        fields = _parse_pipe_fields(row.get("content", ""))
        if not _has_canonical_subject(fields):
            continue
        code, official_name = _extract_code_and_name(fields)
        if not code or not official_name or not meta.get("canonical_url"):
            continue
        base_name, _, annotation = official_name.partition("(")
        normalized_name = fold_text(official_name)
        programme_label = fold_text(annotation.rstrip(")"))
        official_names = {normalized_name, fold_text(base_name), fold_text(code)}
        if programme_label.startswith("chuong trinh "):
            official_names.add(programme_label.removeprefix("chuong trinh "))
        if name in official_names:
            return "answered", year, f"Có. Danh mục tuyển sinh UET năm {year} ghi **{official_name} ({code})** [1].", [row]
        related |= f" {name} " in f" {normalized_name} "
        covered_pages.setdefault((meta["canonical_url"], row.get("page")), row)

    if related or re.search(r"\bva\b", name):
        return None
    if not covered_pages:
        return "insufficient_evidence", year, f"Mình chưa có danh mục tuyển sinh UET năm {year} đã xác minh để kiểm tra ngành **{label}**.", []
    sources = " ".join(f"[{idx}]" for idx in range(1, len(covered_pages) + 1))
    answer = (
        f"Trong các trang danh mục tuyển sinh đại học chính quy UET năm {year} đã đối chiếu, "
        f"không có ngành mang tên **{label}** {sources}."
    )
    return "answered", year, answer, list(covered_pages.values())


def _format_programmes_catalogue(
    rows: list[dict],
    *,
    english: bool,
    effective_question: str = "",
) -> tuple[str, list[dict]] | None:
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
        quota, _ = _clean_quota(fields.get("số lượng tuyển sinh"))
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
    text = header + "\n" + "\n".join(lines)
    folded_q = fold_text(effective_question)
    if re.search(r"\b(?:co so|dia diem|hoc o dau|campus|location)\b", folded_q):
        campus_row = next(
            (r for r in rows if "10.1. địa điểm học" in r.get("content", "").lower() or "địa điểm học" in r.get("content", "").lower()),
            None,
        )
        if campus_row:
            used.append(campus_row)
            c_ref = f"[E{len(used)}]"
            campus_text = re.sub(r"^10\.1\.\s*Địa điểm học\s*:\s*None\s*\|\s*10\.1\.\s*Địa điểm học\s*", "", campus_row.get("content", ""), flags=re.I).strip()
            campus_text = campus_text or campus_row.get("content", "").strip()
            if english:
                text += f"\n\n**Study campuses:** {campus_text} {c_ref}"
            else:
                text += f"\n\n**Địa điểm học tập:** {campus_text} {c_ref}"
    return text, used


def _match_programme_rows_with_fuzzy(
    effective_question: str,
    requested_codes: set[str],
    subject_hint: str,
    prog_rows: list[dict],
) -> list[dict]:
    """Match programme rows by code, subject_hint, and fuzzy/folded name scan against question."""
    matched: list[dict] = []
    seen_ids: set[int] = set()

    def add_row(r: dict) -> None:
        if id(r) not in seen_ids:
            seen_ids.add(id(r))
            matched.append(r)

    for row in prog_rows:
        fields = _parse_pipe_fields(row.get("content", ""))
        code, name = _extract_code_and_name(fields)
        if requested_codes and code.upper() in requested_codes:
            add_row(row)
        elif subject_hint and not requested_codes:
            target = fold_text(re.sub(r"^ngành\s+", "", subject_hint, flags=re.I))
            if name and (target == fold_text(name) or target in fold_text(name)):
                add_row(row)

    folded_q = fold_text(effective_question)
    q_tokens = folded_q.split()
    if len(q_tokens) >= 2:
        for row in prog_rows:
            if id(row) in seen_ids:
                continue
            fields = _parse_pipe_fields(row.get("content", ""))
            _code, name = _extract_code_and_name(fields)
            if not name:
                continue
            base_name = re.sub(r"\s*\([^)]*\)\s*$", "", name).strip().rstrip(" .*")
            for cand in (name.rstrip(" .*"), base_name):
                target = fold_text(cand)
                if not target:
                    continue
                if re.search(rf"\b{re.escape(target)}\b", folded_q):
                    add_row(row)
                    break
                t_len = len(target.split())
                if t_len < 2 or len(q_tokens) < t_len:
                    continue
                hit = False
                for window in range(max(2, t_len - 1), min(len(q_tokens), t_len + 1) + 1):
                    for idx in range(len(q_tokens) - window + 1):
                        span = " ".join(q_tokens[idx:idx + window])
                        if SequenceMatcher(None, span, target).ratio() >= 0.84:
                            add_row(row)
                            hit = True
                            break
                    if hit:
                        break
                if hit:
                    break
    return matched


def _try_format_programmes_request(
    effective_question: str,
    requested_codes: set[str],
    subject_hint: str,
    packed_rows: list[dict],
    *,
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Format single/multi-programme metadata or programme-count + campus summary dynamically."""
    from campusai.rag.uet_evidence import _strip_negated_entity_spans
    effective_question = _strip_negated_entity_spans(effective_question)
    folded_q = fold_text(effective_question)
    prog_rows = [
        r for r in packed_rows
        if r.get("metadata", {}).get("topic") == "programmes"
        and _has_canonical_subject(_parse_pipe_fields(r.get("content", "")))
    ]
    asks_campus = bool(re.search(r"\b(?:co so|dia diem|hoc o dau|campus|location)\b", folded_q))
    asks_count = bool(re.search(r"\b(?:bao nhieu nganh|tat ca.*nganh|tong so nganh|how many (?:majors|programmes))\b", folded_q))
    if asks_campus and asks_count and not requested_codes:
        campus_row = next(
            (r for r in packed_rows if "địa điểm học" in r.get("content", "").lower()),
            None,
        )
        count_row = next(
            (r for r in packed_rows if re.search(r"(\d+/\d+)\s+ngành đào tạo", r.get("content", ""), re.I)),
            None,
        )
        if len(prog_rows) >= 18:
            cat = _format_programmes_catalogue(packed_rows, english=english, effective_question=effective_question)
            if cat:
                return cat[0], cat[1], True
        if campus_row and count_row:
            cnt_m = re.search(r"(\d+)/(\d+)\s+ngành đào tạo", count_row.get("content", ""), re.I)
            elig_n, total_n = cnt_m.group(1), cnt_m.group(2)
            dec_m = re.search(r"Nghị định(?:\s+số)?\s+([^\s,.)]+)", count_row.get("content", ""), re.I)
            dec_str = dec_m.group(1) if dec_m else ""
            year = campus_row.get("metadata", {}).get("admission_year") or count_row.get("metadata", {}).get("admission_year") or ""
            campus_text = re.sub(r"^10\.1\.\s*Địa điểm học\s*:\s*None\s*\|\s*10\.1\.\s*Địa điểm học\s*", "", campus_row.get("content", ""), flags=re.I).strip()
            campus_text = campus_text or campus_row.get("content", "").strip()
            dec_en_clause = (
                f" (of which {elig_n} are listed under Government Decree {dec_str})"
                if dec_str else
                f" (of which {elig_n} are in the scholarship-eligible category list)"
            )
            dec_vi_clause = (
                f" (trong đó có {elig_n} ngành thuộc danh mục hưởng chính sách học bổng theo Nghị định số {dec_str})"
                if dec_str else
                f" (trong đó có {elig_n} ngành thuộc danh mục hưởng chính sách học bổng)"
            )
            if english:
                ans = (
                    f"In {year}, VNU-UET offers **{total_n} regular undergraduate programmes**"
                    f"{dec_en_clause} [E1].\n\n"
                    f"**Study campuses:** {campus_text} [E2]."
                )
            else:
                ans = (
                    f"Năm {year}, Trường Đại học Công nghệ (ĐHQGHN) tuyển sinh tổng cộng **{total_n} ngành đào tạo** trình độ đại học chính quy"
                    f"{dec_vi_clause} [E1].\n\n"
                    f"**Các địa điểm học tập:** {campus_text} [E2]."
                )
            return ans, [count_row, campus_row], True

    if not requested_codes and not subject_hint:
        return None

    matched = _match_programme_rows_with_fuzzy(effective_question, requested_codes, subject_hint, prog_rows)
    if not matched:
        return None
    # If the user specifically asks about footnote meaning ("dấu sao") without footnote text in row, defer to LLM
    if re.search(r"\b(?:dau sao|y nghia)\b", folded_q) and not any("thí điểm" in r.get("content", "").lower() for r in matched):
        return None

    if len(matched) == 1:
        text = _format_programme_row(matched[0], english=english)
        if not text:
            return None
        return text, [matched[0]], False

    lines: list[str] = []
    used: list[dict] = []
    for idx, row in enumerate(matched, 1):
        txt = _format_programme_row(row, english=english)
        if not txt:
            continue
        txt = re.sub(r"\s*\[1\]\.$", f" [E{len(used) + 1}].", txt)
        lines.append("- " + txt)
        used.append(row)
    if not lines:
        return None
    return "\n".join(lines), used, True


def _try_format_broad_and_specific_tuition(
    effective_question: str,
    requested_codes: set[str],
    subject_hint: str,
    packed_rows: list[dict],
    *,
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Answer combined tuition-tier overview + specific programme fee dynamically from retrieved rows."""
    folded = fold_text(effective_question)
    if not (requested_codes or subject_hint):
        return None
    if not re.search(r"\b(?:chia\s+lam\s+may\s+muc|may\s+muc|cac\s+nganh|tat\s+ca|nhung\s+muc|tiers?|all\s+programmes?)\b", folded):
        return None
    tuition_rows = [
        r for r in packed_rows
        if r.get("metadata", {}).get("topic") == "tuition"
        and _has_canonical_subject(_parse_pipe_fields(r.get("content", "")))
    ]
    if len(tuition_rows) < 3:
        return None
    specific_rows = [r for r in tuition_rows if _match_row_to_programme(r, requested_codes, subject_hint)]
    if not specific_rows:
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
    if len(by_fee) < 2:
        return None

    used: list[dict] = []

    def ref(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    spec_lines: list[str] = []
    for row in specific_rows:
        t = _format_tuition_row(row, english=english)
        if t:
            r_tag = ref(row)
            spec_lines.append(re.sub(r"\s*\[1\]\.$", f" {r_tag}.", t))

    tier_lines: list[str] = []
    for fee_val, items_list in sorted(by_fee.items(), key=lambda kv: -(_to_decimal(kv[0].replace(".", "")) or Decimal(0))):
        refs = "".join(ref(r) for _, _, r in items_list)
        labels = ", ".join(f"{name} ({code})" if code else name for code, name, _ in items_list)
        if english:
            tier_lines.append(f"- **{fee_val}** ({period}): {labels} {refs}")
        else:
            tier_lines.append(f"- **{fee_val}** (năm học {period}): {labels} {refs}")

    if not spec_lines or not tier_lines:
        return None
    subset_note = (
        f" (across the {len(tuition_rows)} programme records retrieved in context)"
        if len(tuition_rows) < 20 and english else
        (f" (theo {len(tuition_rows)} bản ghi học phí ngành đã truy xuất)" if len(tuition_rows) < 20 else "")
    )
    if english:
        header = f"Across retrieved VNU-UET {period} tuition records{subset_note}, tuition falls into **{len(by_fee)} tiers**:"
    else:
        header = f"Theo các bản ghi học phí năm học {period} của UET đã truy xuất{subset_note}, học phí chia thành **{len(by_fee)} mức**:"
    return "\n\n".join(spec_lines) + "\n\n" + header + "\n" + "\n".join(tier_lines), used, True


def _try_format_programmes_and_specific_tuition(
    effective_question: str,
    requested_codes: set[str],
    subject_hint: str,
    packed_rows: list[dict],
    *,
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Answer combined broad programmes catalogue + specific programme annual tuition dynamically."""
    folded = fold_text(effective_question)
    if not (requested_codes or subject_hint):
        return None
    if not re.search(r"\b(?:nhung nganh nao|cac nganh|danh sach nganh|which\s+(?:undergraduate\s+)?programmes?|what\s+(?:undergraduate\s+)?programmes?|offer)\b", folded):
        return None
    tuition_rows = [
        r for r in packed_rows
        if r.get("metadata", {}).get("topic") == "tuition"
        and _has_canonical_subject(_parse_pipe_fields(r.get("content", "")))
    ]
    specific_tuition = [r for r in tuition_rows if _match_row_to_programme(r, requested_codes, subject_hint)]
    prog_rows = [
        r for r in packed_rows
        if r.get("metadata", {}).get("topic") == "programmes"
        and _has_canonical_subject(_parse_pipe_fields(r.get("content", "")))
    ]
    if not specific_tuition or len(prog_rows) < 3:
        return None

    used: list[dict] = []

    def ref(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    tuition_lines: list[str] = []
    for row in specific_tuition:
        t = _format_tuition_row(row, english=english)
        if t:
            r_tag = ref(row)
            tuition_lines.append(re.sub(r"\s*\[1\]\.$", f" {r_tag}.", t))

    prog_lines: list[str] = []
    for row in prog_rows:
        fields = _parse_pipe_fields(row.get("content", ""))
        code, name = _extract_code_and_name(fields)
        if not name:
            continue
        quota, _ = _clean_quota(fields.get("số lượng tuyển sinh"))
        major_code = fields.get("mã ngành")
        meta_parts = []
        if major_code and major_code != code:
            meta_parts.append(f"major code {major_code}" if english else f"mã ngành {major_code}")
        if quota:
            meta_parts.append(f"quota {quota}" if english else f"chỉ tiêu {quota}")
        detail = f" ({', '.join(meta_parts)})" if meta_parts else ""
        r_tag = ref(row)
        prog_lines.append(f"- {code + ' — ' if code else ''}{name}{detail} {r_tag}")

    if not tuition_lines or not prog_lines:
        return None
    year = prog_rows[0].get("metadata", {}).get("admission_year") or ""
    if english:
        subset_note = f" (showing the {len(prog_lines)} programmes retrieved in the current evidence window; check the full {year} announcement for any additional codes)" if len(prog_lines) < 20 else ""
        prog_header = f"Retrieved VNU-UET {year} undergraduate programmes{subset_note}:"
    else:
        subset_note = f" (hiển thị {len(prog_lines)} ngành có trong cửa sổ ngữ cảnh đã truy xuất)" if len(prog_lines) < 20 else ""
        prog_header = f"Các ngành đào tạo đại học chính quy năm {year} của UET trong dữ liệu truy xuất{subset_note}:"
    return "\n\n".join(tuition_lines) + "\n\n" + prog_header + "\n" + "\n".join(prog_lines), used, True


def _try_format_scholarships(
    requested_codes: set[str],
    subject_hint: str,
    packed_rows: list[dict],
    *,
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Answer Decree 179 scholarship count and programme membership dynamically when a programme is asked."""
    if not (requested_codes or subject_hint):
        return None
    sch_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "scholarships"]
    if not sch_rows:
        return None
    list_rows = [r for r in sch_rows if _has_canonical_subject(_parse_pipe_fields(r.get("content", "")))]
    overview_row = next((r for r in sch_rows if "cơ hội được xem xét" in r.get("content", "").lower()), None)
    ratio_row = next((r for r in list_rows if re.search(r"(\d+/\d+)\s+ngành đào tạo", r.get("content", ""), re.I)), None)
    if not list_rows and not overview_row:
        return None

    used: list[dict] = []

    def ref(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    parts: list[str] = []
    target_total_eligible = None
    dec_src = (ratio_row or overview_row or list_rows[0]).get("content", "") if (ratio_row or overview_row or list_rows) else ""
    dec_m_global = re.search(r"Nghị định(?:\s+số)?\s+([^\s,.)]+)", dec_src, re.I)
    dec_str = dec_m_global.group(1) if dec_m_global else ""
    if ratio_row:
        r_ref = ref(ratio_row)
        cnt_m = re.search(r"(\d+)/(\d+)\s+ngành đào tạo", ratio_row.get("content", ""), re.I)
        if cnt_m:
            target_total_eligible = int(cnt_m.group(1))
            ratio_str = f"{cnt_m.group(1)}/{cnt_m.group(2)}"
            dec_en = f"Government Decree {dec_str}" if dec_str else "this scholarship policy"
            dec_vi = f"Nghị định số {dec_str}" if dec_str else "chính sách học bổng"
            if english:
                parts.append(
                    f"Under {dec_en}, **{ratio_str} undergraduate programmes** at VNU-UET are in the eligible category list {r_ref}."
                )
            else:
                parts.append(
                    f"Theo {dec_vi}, có **{ratio_str} ngành đào tạo** trình độ đại học của UET thuộc danh mục các ngành áp dụng chính sách học bổng {r_ref}."
                )

    matched_rows = [r for r in list_rows if _match_row_to_programme(r, requested_codes, subject_hint)]
    target_label = ", ".join(sorted(requested_codes)) if requested_codes else re.sub(r"^ngành\s+", "", subject_hint, flags=re.I)
    if matched_rows:
        m_row = matched_rows[0]
        m_ref = ref(m_row)
        fields = _parse_pipe_fields(m_row.get("content", ""))
        code, name = _extract_code_and_name(fields)
        dec_en = f"Decree {dec_str}" if dec_str else "this scholarship"
        if english:
            parts.append(f"Programme **{name} ({code})** **is included** in the {dec_en} list {m_ref}.")
        else:
            parts.append(f"Ngành **{name} ({code})** **có nằm trong** danh sách ngành áp dụng chính sách học bổng này {m_ref}.")
    elif list_rows:
        sample_refs = "".join(ref(r) for r in list_rows[:3])
        dec_en_attach = f"Decree {dec_str}" if dec_str else "official"
        if target_total_eligible is not None and len(list_rows) >= target_total_eligible:
            if english:
                parts.append(f"Programme **{target_label}** does **not** appear in any of the {len(list_rows)} eligible programmes listed {sample_refs}.")
            else:
                parts.append(f"Ngành **{target_label}** **không nằm trong danh sách** {len(list_rows)} ngành thuộc diện áp dụng đã công bố {sample_refs}.")
        else:
            total_str = str(target_total_eligible) if target_total_eligible is not None else "các"
            if english:
                parts.append(
                    f"Programme **{target_label}** does **not** appear in the {len(list_rows)} of {total_str} eligible-list rows retrieved in the current context {sample_refs} "
                    f"(verify against the complete {dec_en_attach} attachment to confirm all {total_str} entries)."
                )
            else:
                parts.append(
                    f"Ngành **{target_label}** **không xuất hiện trong {len(list_rows)}/{total_str} dòng danh sách ngành thuộc diện áp dụng đã truy xuất** {sample_refs} "
                    f"(nếu cần đối chiếu đầy đủ toàn bộ {total_str} ngành trong phụ lục chính thức, bạn nên kiểm tra thêm văn bản đính kèm của trường)."
                )

    if overview_row:
        o_ref = ref(overview_row)
        dec_en = f" under Decree {dec_str}" if dec_str else ""
        if english:
            parts.append(
                f"Note: admitted students have the opportunity to be considered for this scholarship{dec_en}, and UET will issue specific announcements later {o_ref}."
            )
        else:
            parts.append(
                f"Lưu ý: thí sinh trúng tuyển có cơ hội được xem xét hưởng chính sách học bổng này, và Nhà trường sẽ thông báo cụ thể sau {o_ref}."
            )

    if not parts:
        return None
    return "\n\n".join(parts), used, True


def _try_format_direct_admission_award(
    effective_question: str,
    packed_rows: list[dict],
    *,
    english: bool,
) -> tuple[str, list[dict], bool] | None:
    """Dynamically format national/international or provincial/VNU HSG award rules & bonuses."""
    folded = fold_text(effective_question)
    if not re.search(r"\b(?:tuyen thang|hoc sinh gioi|hsg)\b", folded):
        return None
    has_award_cue = bool(re.search(r"\b(?:hsg|hoc sinh gioi|olympic|giai nhat|giai nhi|giai ba|giai khuyen khich)\b", folded))
    has_exam_cue = bool(re.search(r"\b(?:gmat|v-sat|vsat|sat|hsa|tsa|ielts|toefl|act|pte|duolingo|toefl|ap|ib|a-level)\b", folded))
    if has_exam_cue and not has_award_cue:
        return None
    methods_rows = [r for r in packed_rows if r.get("metadata", {}).get("topic") == "methods"]

    is_provincial = bool(
        re.search(r"\b(?:cap tinh|tinh|thanh pho|dhqghn|olympic bac thpt|bac thpt)\b", folded)
        and not re.search(r"\b(?:quoc gia|quoc te)\b", folded)
    )
    if is_provincial:
        prov_row = next(
            (
                r for r in methods_rows
                if "cấp tỉnh" in r.get("content", "").lower()
                and ("7.2" in r.get("content", "") or "điểm xét thưởng" in r.get("content", "").lower() or "ưu tiên cộng điểm" in r.get("content", "").lower())
            ),
            None,
        )
        if prov_row is None:
            return None
        cap_row = next((r for r in methods_rows if "5.2." in r.get("content", "").lower() or "tổng điểm cộng" in r.get("content", "").lower()), None)
        used: list[dict] = [prov_row]
        p_txt = prov_row.get("content", "")
        cond_m = re.search(r"(Đối với các thí sinh.+?học lực xếp loại giỏi trở lên\))", p_txt, re.I)
        cond_str = cond_m.group(1).strip() if cond_m else p_txt.split("như sau:")[0].strip()
        prize_map: list[tuple[str, str]] = []
        for m in re.finditer(r"Giải\s+(nhất|nhì|ba)[^:]*:\s*được cộng\s*([^;\n.]+)", p_txt, re.I):
            prize_map.append((m.group(1).strip(), m.group(2).strip()))
        matched_prize = next(((p, pts) for p, pts in prize_map if f"giai {fold_text(p)}" in folded), None)
        subj_map: list[tuple[str, str]] = []
        tbl_part = p_txt.split("Ngành phù hợp được cộng điểm", 1)[-1] if "Ngành phù hợp được cộng điểm" in p_txt else ""
        for m in re.finditer(
            r"\b\d+\s+(Toán|Tin học|Vật lý|Hóa học|Sinh học)\s+(.+?)(?=\s+\d+\s+(?:Toán|Tin học|Vật lý|Hóa học|Sinh học)\b|\s*-\s*Giải\b|$)",
            tbl_part,
            re.I,
        ):
            subj_map.append((m.group(1).strip(), m.group(2).strip().rstrip(" .;")))
        matched_subj = next(((s, target) for s, target in subj_map if fold_text(s) in folded), None)

        parts: list[str] = []
        if matched_prize:
            p_name, p_pts = matched_prize
            subj_clause = f" môn **{matched_subj[0]}** (áp dụng cho **{matched_subj[1]}**)" if matched_subj else ""
            if english:
                parts.append(
                    f"**Provincial / VNU-HSG bonus (not national direct admission):** **Giải {p_name}**{subj_clause} receives **+{p_pts}** on the 30-point scale [E1]."
                )
            else:
                parts.append(
                    f"**Ưu tiên cộng điểm xét thưởng (không phải xét tuyển thẳng cấp quốc gia):** thí sinh đạt **giải {p_name}** HSG cấp tỉnh/thành phố hoặc cấp ĐHQGHN{subj_clause} được cộng **{p_pts}** (thang điểm 30) [E1]."
                )
        elif prize_map:
            p_sum = "; ".join(f"Giải {p}: {pts}" for p, pts in prize_map)
            parts.append(f"**Mức cộng điểm HSG cấp tỉnh / ĐHQGHN:** {p_sum} [E1].")
        if english:
            parts.append(f"**Mandatory conditions & eligible subjects:** {cond_str} [E1].")
        else:
            parts.append(f"**Điều kiện bắt buộc:** {cond_str} [E1].")
            if subj_map and not matched_subj:
                parts.append("**Ngành phù hợp theo môn:** " + "; ".join(f"{s}: {t}" for s, t in subj_map) + " [E1].")
        if cap_row:
            used.append(cap_row)
            c_txt = cap_row.get("content", "")
            pct_m = re.search(r"(\d+\s*%)", c_txt)
            max_m = re.search(r"vượt quá\s+(?:mức điểm\s+)?(\d+)\s+điểm", c_txt)
            pct_str = pct_m.group(1).replace(" ", "") if pct_m else "10%"
            max_str = max_m.group(1) if max_m else "30"
            if not english:
                parts.append(f"**Giới hạn điểm cộng:** tổng điểm cộng không vượt quá {pct_str} điểm tối đa thang xét tuyển và tổng điểm xét không vượt quá {max_str} điểm [E2].")
        return "\n\n".join(parts), used, True

    direct_row = next(
        (r for r in methods_rows if "thí sinh đoạt giải" in r.get("content", "").lower() and "ngành xét tuyển thẳng" in r.get("content", "").lower()),
        None,
    )
    bonus_row = next(
        (r for r in methods_rows if "không dùng quyền xét tuyển thẳng" in r.get("content", "").lower() and "7.2" in r.get("content", "")),
        None,
    )
    if not direct_row or not bonus_row:
        return None
    cap_row = next((r for r in methods_rows if "5.2." in r.get("content", "").lower() or "tổng điểm cộng" in r.get("content", "").lower()), None)

    used: list[dict] = []

    def ref(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    d_txt = direct_row.get("content", "")
    d_ref = ref(direct_row)
    cond_m = re.search(r"(thí sinh đoạt giải.+?tốt nghiệp THPT năm 20\d{2})", d_txt, re.I)
    cond_str = cond_m.group(1).strip().rstrip(" ,.;") if cond_m else d_txt.split("cụ thể:")[0].strip(" ❖,.")

    subject_map: list[tuple[str, str]] = []
    tbl_part = d_txt.split("Ngành xét tuyển thẳng", 1)[-1] if "Ngành xét tuyển thẳng" in d_txt else ""
    for m in re.finditer(
        r"\b\d+\s+(Toán|Tin học|Vật lý|Hóa học|Sinh học)\s+(.+?)(?=\s+\d+\s+(?:Toán|Tin học|Vật lý|Hóa học|Sinh học)\b|$)",
        tbl_part,
        re.I,
    ):
        subject_map.append((m.group(1).strip(), m.group(2).strip().rstrip(" .;")))

    asked_subj_m = re.search(
        r"\bmôn\s+(?!thi\b|xét\b|nào\b|gì\b)([A-Za-zÀ-ỹ]+(?:\s+[A-Za-zÀ-ỹ]+){0,2}?)"
        r"(?=\s+(?:năm|này|thì|có|ở|tại|của|vào|được|không|20\d{2}|[,.?]|$))",
        effective_question,
        re.I,
    )
    matched_subj = next(((s, target) for s, target in subject_map if fold_text(s) in folded), None)
    if matched_subj is None and asked_subj_m:
        asked_f = fold_text(asked_subj_m.group(1))
        if len(asked_f) >= 2:
            matched_subj = next(
                ((s, target) for s, target in subject_map if asked_f in fold_text(s).split() or asked_f == fold_text(s)),
                None,
            )

    b_txt = bonus_row.get("content", "")
    b_ref = ref(bonus_row)
    prize_map: list[tuple[str, str]] = []
    for m in re.finditer(r"Giải\s+(nhất|nhì|ba|khuyến khích)[^:]*:\s*được cộng\s*([^;\n.]+)", b_txt, re.I):
        prize_map.append((m.group(1).strip(), m.group(2).strip()))
    matched_prize = next(((p, pts) for p, pts in prize_map if f"giai {fold_text(p)}" in folded), None)
    one_time_m = re.search(r"(chỉ được tính 01 lần[^;\n.]+)", b_txt, re.I)
    one_time_note = one_time_m.group(1).strip() if one_time_m else ""

    parts: list[str] = []
    if matched_subj:
        subj_name, subj_scope = matched_subj
        if english:
            parts.append(
                f"For national/international HSG awardees in **{subj_name}**: eligible majors are **{subj_scope}**, "
                f"provided mandatory conditions are met ({cond_str}) {d_ref}."
            )
        else:
            parts.append(
                f"**Về xét tuyển thẳng môn {subj_name}:** áp dụng cho **{subj_scope}**, với điều kiện bắt buộc: {cond_str} {d_ref}."
            )
    else:
        scope_list = "; ".join(f"{s}: {t}" for s, t in subject_map)
        yr_d = direct_row.get("metadata", {}).get("admission_year") or ""
        if asked_subj_m:
            asked_subj = asked_subj_m.group(1).strip()
            if english:
                parts.append(
                    f"**Direct admission for {asked_subj}:** The verified {yr_d} UET HSG direct-admission table lists only "
                    f"5 subjects ({scope_list}), and does not include **{asked_subj}** ({cond_str}) {d_ref}."
                )
            else:
                parts.append(
                    f"**Về xét tuyển thẳng môn {asked_subj}:** Danh mục xét tuyển thẳng theo giải HSG quốc gia, quốc tế trong nguồn UET"
                    f"{f' năm {yr_d}' if yr_d else ''} chỉ liệt kê 5 môn ({scope_list}), **không có môn {asked_subj}** trong bảng ngành phù hợp xét tuyển thẳng ({cond_str}) {d_ref}."
                )
        else:
            if english:
                parts.append(f"Direct admission applies when meeting mandatory conditions ({cond_str}): {scope_list} {d_ref}.")
            else:
                parts.append(f"**Về xét tuyển thẳng:** {cond_str} ({scope_list}) {d_ref}.")

    if matched_prize:
        p_name, p_pts = matched_prize
        note_str = f" ({one_time_note})" if one_time_note else ""
        if english:
            parts.append(
                f"**If not using direct admission:** a **Giải {p_name}** national/international award (MOET) receives **+{p_pts}** on the 30-point scale{note_str} {b_ref}."
            )
        else:
            parts.append(
                f"**Nếu không dùng quyền xét tuyển thẳng:** thí sinh đạt **giải {p_name}** HSG quốc gia, quốc tế do Bộ GD&ĐT tổ chức được ưu tiên cộng **{p_pts}** theo thang điểm 30{note_str} {b_ref}."
            )
    elif prize_map:
        p_summary = "; ".join(f"Giải {p}: {pts}" for p, pts in prize_map)
        if english:
            parts.append(f"**If not using direct admission (30-point scale):** {p_summary} {b_ref}.")
        else:
            parts.append(f"**Nếu không dùng quyền xét tuyển thẳng (thang điểm 30):** {p_summary} {b_ref}.")

    if cap_row:
        c_ref = ref(cap_row)
        c_txt = cap_row.get("content", "")
        pct_m = re.search(r"(\d+\s*%)", c_txt)
        max_m = re.search(r"vượt quá\s+(?:mức điểm\s+)?(\d+)\s+điểm", c_txt)
        pct_str = pct_m.group(1).replace(" ", "") if pct_m else "10%"
        max_str = max_m.group(1) if max_m else "30"
        if english:
            parts.append(
                f"**Bonus cap:** total bonus points cannot exceed {pct_str} of the maximum {max_str}-point scale and total score cannot exceed {max_str} {c_ref}."
            )
        else:
            parts.append(
                f"**Giới hạn điểm cộng:** tổng điểm cộng không vượt quá {pct_str} điểm tối đa của thang điểm xét tuyển và không có thí sinh nào có tổng điểm xét vượt quá {max_str} điểm {c_ref}."
            )

    return "\n\n".join(parts), used, True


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


_SCORE_BAND_QUERY_RE = re.compile(
    r"\b(?:ngam|chon|phu\s+hop|vao\s+(?:duoc|dc)|do\b|dau\b|trung\s+tuyen|co\s+hoi|"
    r"(?:co\s+)?cua(?:\s+(?:vao|do|dau|nao|uet))?|kha\s+nang\s+(?:vao|do|dau|trung\s+tuyen)|"
    r"nganh\s+nao|khoi\s+nao|which\s+majors?|what\s+majors?|chances?|options?|eligible)\b"
)
_ENGINEERING_MAJOR_RE = re.compile(
    r"\b(?:ky\s+thuat|co\s+ky\s+thuat|co\s+dien\s+tu|dien\s+tu|vien\s+thong|robot|tu\s+dong|"
    r"khong\s+gian|hang\s+khong|vat\s+lieu|ban\s+dan|vi\s+mach|may\s+tinh|cong\s+nghe\s+thong\s+tin|"
    r"tri\s+tue\s+nhan\s+tao|du\s+lieu|mang|an\s+toan|vat\s+ly|nang\s+luong|xay\s+dung)\b"
)


def _try_format_score_band_cutoffs(
    effective_question: str,
    candidate_rows: list[dict],
    *,
    target_years: list[int] | None = None,
    english: bool = False,
) -> tuple[str, list[dict], bool] | None:
    """List verified UET cutoffs near a user-provided candidate score using exact Decimal comparisons."""
    folded = fold_text(effective_question)
    if re.search(r"\b(?:ielts|toefl|hsa|sat|act|nguong|diem\s+san|hoc\s+phi|chi\s+tieu|hoc\s+bong)\b", folded):
        return None
    if not _SCORE_BAND_QUERY_RE.search(folded):
        return None

    score_match = re.search(
        r"(?<![\w.])(\d{2}(?:[.,]\d{1,2})?)\s*(?:điểm|diem|points?)\b|\b(?:mức\s+điểm|muc\s+diem|điểm(?:\s+thi\s+thử)?)\s+(\d{2}(?:[.,]\d{1,2})?)(?![\w.,])",
        effective_question.casefold(),
    )
    if not score_match:
        return None
    target_score = _to_decimal((score_match.group(1) or score_match.group(2) or "").replace(",", "."))
    if target_score is None or not (Decimal("15") <= target_score <= Decimal("30")):
        return None

    cutoff_rows = [r for r in candidate_rows if r.get("metadata", {}).get("topic") == "cutoff"]
    if not cutoff_rows:
        return None
    available_years = sorted(
        {r.get("metadata", {}).get("admission_year") for r in cutoff_rows if isinstance(r.get("metadata", {}).get("admission_year"), int)},
        reverse=True,
    )
    if not available_years:
        return None
    chosen_year = next((y for y in (target_years or []) if y in available_years), available_years[0])

    dedup: dict[str, tuple[dict, str, str, Decimal, str]] = {}
    for row in cutoff_rows:
        if row.get("metadata", {}).get("admission_year") != chosen_year:
            continue
        code, name, dec, raw_label = _cutoff_scalar(row)
        if not name or dec is None:
            continue
        key = (code or name).upper()
        if key not in dedup:
            dedup[key] = (row, code, name, dec, raw_label)
    if not dedup:
        return None

    prefers_eng = bool(re.search(r"\b(?:ky\s+thuat|engineering|cong\s+nghe|tech)\b", folded))
    entries = list(dedup.values())

    def _eng_rank(entry: tuple[dict, str, str, Decimal, str]) -> int:
        if not prefers_eng:
            return 0
        txt = fold_text(entry[0].get("content", ""))
        return 0 if _ENGINEERING_MAJOR_RE.search(txt) else 1

    at_or_below = sorted(
        [e for e in entries if e[3] <= target_score],
        key=lambda e: (_eng_rank(e), -(e[3])),
    )[:5]
    slightly_above = sorted(
        [e for e in entries if target_score < e[3] <= target_score + Decimal("1.5")],
        key=lambda e: (_eng_rank(e), e[3]),
    )[:5]
    # Include both safety/match and near-reach rows so candidate sees full picture around their score
    selected_entries = at_or_below + [e for e in slightly_above if e not in at_or_below]
    if not selected_entries:
        selected_entries = sorted(entries, key=lambda e: (_eng_rank(e), abs(e[3] - target_score)))[:6]

    score_disp = str(target_score).replace(".", ",") if not english else str(target_score)
    selected_rows = [e[0] for e in selected_entries]
    table_lines = [
        f"| {'Code' if english else 'Mã'} | {'Programme' if english else 'Ngành đào tạo'} | {'Cutoff' if english else 'Điểm chuẩn'} {chosen_year} | {'Reference note' if english else 'So sánh với mốc tham khảo'} |",
        "|---|---|---|---|",
    ]
    for idx, (_row, code, name, dec, raw_label) in enumerate(selected_entries, 1):
        code_txt = f"**{code}**" if code else "—"
        if dec <= target_score:
            status_txt = f"Below/equal (`<= {score_disp}`)" if english else f"Điểm chuẩn <= {score_disp}"
        else:
            diff = (dec - target_score).normalize()
            diff_str = str(diff).replace(".", ",") if not english else str(diff)
            status_txt = f"+{diff_str} above" if english else f"Cao hơn +{diff_str} điểm (cần cố gắng thêm)"
        table_lines.append(f"| {code_txt} | {name} | **{raw_label}** [E{idx}] | {status_txt} |")

    if english:
        intro = (
            f"CampusAI cannot guarantee admission, as cutoffs change annually by method, subject combination, and quota. "
            f"For reference around **{score_disp} points** using published VNU-UET **{chosen_year}** cutoff scores:"
        )
    else:
        intro = (
            f"CampusAI không thể cam kết đỗ hay trượt vì điểm chuẩn thay đổi từng năm theo chỉ tiêu, phương thức và tổ hợp xét tuyển. "
            f"Dưới đây là các ngành VNU-UET có điểm chuẩn công bố năm **{chosen_year}** gần mốc **{score_disp} điểm** để bạn tham khảo định hướng:"
        )
    return intro + "\n\n" + "\n".join(table_lines), selected_rows, True


_EXTREMA_MIN_RE = re.compile(r"\b(?:(?:it|thap|nho|be)(?:\s+[a-z0-9]+){0,3}\s+nhat|lowest|fewest|minimum)\b")
_EXTREMA_MAX_RE = re.compile(r"\b(?:(?:nhieu|cao|lon)(?:\s+[a-z0-9]+){0,3}\s+nhat|highest|most|maximum)\b")
_FILTERED_PROG_RE = re.compile(
    r"\b(?:co\s+(?:mo\s+|tuyen(?:\s+sinh)?\s+)?(?:dao\s+tao\s+)?(?:nganh|chuong\s+trinh)(?:\s+dao\s+tao)?(?:\s+nao)?(?:\s+(?:ve|lien\s+quan|hoc|thuoc))?|"
    r"nganh\s+nao\s+(?:ve|lien\s+quan|thuoc|day|dao\s+tao)|"
    r"does\s+uet\s+(?:have|offer)\s+(?:any\s+)?(?:majors?|programmes?)(?:\s+(?:in|about|related\s+to))?)\b"
)
_DOMAIN_SYNONYMS: tuple[tuple[re.Pattern[str], tuple[str, ...]], ...] = (
    (re.compile(r"\b(?:sinh\s+hoc|y\s+sinh|biotech\w*|biology)\b"), ("sinh hoc", "cn21")),
    (re.compile(r"\b(?:ai|tri\s+tue\s+nhan\s+tao|artificial\s+intelligence|machine\s+learning)\b"), ("tri tue nhan tao", "khoa hoc may tinh", "khoa hoc du lieu")),
    (re.compile(r"\b(?:ban\s+dan|vi\s+mach|chip|semiconductor)\b"), ("ky thuat may tinh", "dien tu", "vat ly ky thuat", "vat lieu")),
    (re.compile(r"\b(?:an\s+ninh\s+mang|bao\s+mat|cybersecurity)\b"), ("an toan thong tin", "mang may tinh")),
    (re.compile(r"\b(?:phan\s+mem|lap\s+trinh|cntt|software)\b"), ("cong nghe thong tin", "khoa hoc may tinh", "he thong thong tin")),
    (re.compile(r"\b(?:hang\s+khong|vu\s+tru|aerospace)\b"), ("ky thuat khong gian", "hang khong")),
    (re.compile(r"\b(?:robot|tu\s+dong|co\s+dien\s+tu|robotics)\b"), ("robot", "tu dong hoa", "co dien tu")),
    (re.compile(r"\b(?:du\s+lieu|data)\b"), ("du lieu", "he thong thong tin")),
    (re.compile(r"\b(?:xay\s+dung|giao\s+thong|civil)\b"), ("xay dung", "giao thong")),
    (re.compile(r"\b(?:nong\s+nghiep|agricult\w*)\b"), ("nong nghiep",)),
)


def _try_format_metric_extrema(
    effective_question: str,
    candidate_rows: list[dict],
    *,
    target_years: list[int] | None = None,
    english: bool = False,
) -> tuple[str, list[dict], bool] | None:
    """Answer min/max extrema across UET quotas, cutoffs, or tuition tiers using exact Decimal math."""
    folded = fold_text(effective_question)
    has_min = bool(_EXTREMA_MIN_RE.search(folded))
    has_max = bool(_EXTREMA_MAX_RE.search(folded))
    if not (has_min or has_max):
        return None
    if re.search(r"\bchi\s+tieu\b|\bquota\b", folded):
        ext_topic = "programmes"
    elif re.search(r"\bhoc\s+phi\b|\btuition\b|\bfee\b", folded):
        ext_topic = "tuition"
    elif re.search(r"\bdiem\b|\bcutoff\b", folded):
        ext_topic = "cutoff"
    else:
        return None

    rows = [r for r in candidate_rows if r.get("metadata", {}).get("topic") == ext_topic]
    years = sorted(
        {r.get("metadata", {}).get("admission_year") for r in rows if isinstance(r.get("metadata", {}).get("admission_year"), int)},
        reverse=True,
    )
    if not years:
        return None
    if target_years:
        if any(y not in years for y in target_years):
            return None
        chosen_years = list(dict.fromkeys(target_years))[:4]
    else:
        chosen_years = [years[0]]

    used: list[dict] = []

    def _ref(row: dict) -> str:
        if row not in used:
            used.append(row)
        return f"[E{used.index(row) + 1}]"

    parts: list[str] = []
    metric_vi = {"programmes": "chỉ tiêu", "cutoff": "điểm chuẩn", "tuition": "học phí"}[ext_topic]
    metric_en = {"programmes": "quota", "cutoff": "cutoff score", "tuition": "tuition fee"}[ext_topic]

    for chosen_year in chosen_years:
        canonical_total = 0
        entries: dict[str, tuple[dict, str, str, Decimal, str]] = {}
        for row in rows:
            if row.get("metadata", {}).get("admission_year") != chosen_year:
                continue
            fields = _parse_pipe_fields(row.get("content", ""))
            if not _has_canonical_subject(fields):
                continue
            canonical_total += 1
            code, name = _extract_code_and_name(fields)
            key = (code or name).upper()
            if not name or key in entries:
                continue
            val_dec: Decimal | None = None
            val_disp = ""
            if ext_topic == "programmes":
                quota_s, _ = _clean_quota(fields.get("số lượng tuyển sinh"))
                val_dec = _to_decimal(quota_s) if quota_s else None
                val_disp = f"{quota_s} chỉ tiêu" if quota_s else ""
            elif ext_topic == "cutoff":
                _, _, val_dec, val_disp = _cutoff_scalar(row)
            else:
                amt_raw = (
                    fields.get("học phí năm học 2026-2027")
                    or next((v for k, v in fields.items() if "học phí" in k), "")
                )
                amt_f = fold_text(amt_raw)
                if amt_raw and not re.search(r"(?:/|\bmỗi|\bmoi|\btheo)\s*(?:tháng|thang|tín\s+chỉ|tin\s+chi|học\s+kỳ|hoc\s+ky)\b", amt_raw, re.I):
                    m_amt = re.search(r"([\d.,]+)", amt_raw)
                    if m_amt:
                        raw_num = m_amt.group(1)
                        if "trieu" in amt_f:
                            val_dec = _to_decimal(raw_num.replace(",", "."))
                            if val_dec is not None:
                                val_dec = val_dec * Decimal(1_000_000)
                        elif re.search(r"\b(?:nghin|ngan)\b", amt_f):
                            val_dec = _to_decimal(raw_num.replace(".", "").replace(",", "."))
                            if val_dec is not None:
                                val_dec = val_dec * Decimal(1_000)
                        else:
                            val_dec = _to_decimal(raw_num.replace(".", ""))
                        val_disp = amt_raw.strip()
            if val_dec is not None:
                entries[key] = (row, code, name, val_dec, val_disp)
        if len(entries) < 3:
            return None

        vals = list(entries.values())
        scope_note_vi = (
            f" *(trong {len(entries)}/{canonical_total} ngành có số liệu đơn lẻ)*"
            if len(entries) < canonical_total else ""
        )
        scope_note_en = (
            f" *(across {len(entries)}/{canonical_total} programmes with single-score records)*"
            if len(entries) < canonical_total else ""
        )
        if has_min:
            min_val = min(e[3] for e in vals)
            min_items = [e for e in vals if e[3] == min_val]
            desc = "; ".join(f"**{e[1] + ' — ' if e[1] else ''}{e[2]}** ({e[4]}) {_ref(e[0])}" for e in min_items)
            parts.append(
                f"- **Lowest {metric_en} ({chosen_year}){scope_note_en}:** {desc}" if english
                else f"- **Ngành {metric_vi} thấp/ít nhất (năm {chosen_year}){scope_note_vi}:** {desc}"
            )
        if has_max:
            max_val = max(e[3] for e in vals)
            max_items = [e for e in vals if e[3] == max_val]
            desc = "; ".join(f"**{e[1] + ' — ' if e[1] else ''}{e[2]}** ({e[4]}) {_ref(e[0])}" for e in max_items)
            parts.append(
                f"- **Highest {metric_en} ({chosen_year}){scope_note_en}:** {desc}" if english
                else f"- **Ngành {metric_vi} cao/nhiều nhất (năm {chosen_year}){scope_note_vi}:** {desc}"
            )
    if not parts:
        return None
    return "\n".join(parts), used, True


def _try_format_filtered_programmes(
    effective_question: str,
    candidate_rows: list[dict],
    *,
    target_years: list[int] | None = None,
    english: bool = False,
) -> tuple[str, list[dict], bool] | None:
    """Filter official programmes by thematic domain rather than dumping all 20 rows."""
    from campusai.rag.uet_evidence import _strip_negated_entity_spans
    effective_question = _strip_negated_entity_spans(effective_question)
    folded = fold_text(effective_question)
    if _EXTREMA_MIN_RE.search(folded) or _EXTREMA_MAX_RE.search(folded):
        return None
    if not _FILTERED_PROG_RE.search(folded):
        return None
    if re.search(r"\b(?:bao\s+nhieu\s+nganh|tat\s+ca\s+(?:cac\s+)?nganh|liet\s+ke\s+toan\s+bo)\b", folded):
        return None

    m_topic = re.search(
        r"(?:\bve\b|\blien\s+quan(?:\s+den|\s+toi)?\b|\bmang\b|\blinh\s+vuc\b|\btheo\s+huong\b|(?:dao\s+tao|mo)\s+nganh\b|\b(?:in|about|related\s+to)\b)\s+(.+)$",
        folded,
    )
    raw_domain = m_topic.group(1) if m_topic else _FILTERED_PROG_RE.sub(" ", folded)
    stop_toks = {
        "ve", "linh", "vuc", "mang", "nganh", "mo", "dao", "tao", "uet", "vnu", "dhcn",
        "o", "tai", "cua", "khong", "k", "ko", "nhi", "vay", "ha", "a", "nha", "nhe",
        "hay", "hoac", "va", "co", "nao", "gi", "giup", "minh", "tui", "em", "toi",
        "nam", "2020", "2021", "2022", "2023", "2024", "2025", "2026",
        "any", "majors", "major", "programmes", "programme", "or",
    }
    search_phrases: list[str] = []
    for pat, syns in _DOMAIN_SYNONYMS:
        if pat.search(raw_domain) or pat.search(folded):
            search_phrases.extend(syns)
    alt_word_groups = [
        [w for w in part.split() if w not in stop_toks and (len(w) >= 2 or w == "y")]
        for part in re.split(r"\b(?:hay|hoac|or)\b", raw_domain)
    ]
    alt_word_groups = [grp for grp in alt_word_groups if grp]
    domain_words = [w for w in raw_domain.split() if w not in stop_toks and (len(w) >= 2 or w == "y")]
    if not search_phrases and not domain_words:
        return None

    prog_rows = [
        r for r in candidate_rows
        if r.get("metadata", {}).get("topic") == "programmes"
        and _has_canonical_subject(_parse_pipe_fields(r.get("content", "")))
    ]
    years = sorted(
        {r.get("metadata", {}).get("admission_year") for r in prog_rows if isinstance(r.get("metadata", {}).get("admission_year"), int)},
        reverse=True,
    )
    if not years:
        return None
    chosen_year = next((y for y in (target_years or []) if y in years), years[0])

    year_rows: list[dict] = []
    seen_codes: set[str] = set()
    for row in prog_rows:
        if row.get("metadata", {}).get("admission_year") != chosen_year:
            continue
        code, name = _extract_code_and_name(_parse_pipe_fields(row.get("content", "")))
        key = (code or name).upper()
        if name and key not in seen_codes:
            seen_codes.add(key)
            year_rows.append(row)
    if not year_rows:
        return None

    matched: list[dict] = []
    for row in year_rows:
        fields = _parse_pipe_fields(row.get("content", ""))
        searchable = fold_text(f"{fields.get('nhóm ngành', '')} {fields.get('ngành đào tạo', '')} {fields.get('mã xét tuyển', '')}")
        if any(phrase in searchable for phrase in search_phrases):
            matched.append(row)
        elif alt_word_groups and any(all(w in searchable for w in grp) for grp in alt_word_groups):
            matched.append(row)

    if 1 <= len(matched) <= 10:
        lines = []
        for idx, row in enumerate(matched, 1):
            fields = _parse_pipe_fields(row.get("content", ""))
            code, name = _extract_code_and_name(fields)
            quota, _ = _clean_quota(fields.get("số lượng tuyển sinh"))
            major_code = fields.get("mã ngành")
            extra = []
            if major_code and major_code != code:
                extra.append(f"mã ngành {major_code}" if not english else f"major code {major_code}")
            if quota:
                extra.append(f"chỉ tiêu {quota}" if not english else f"quota {quota}")
            detail = f" ({', '.join(extra)})" if extra else ""
            lines.append(f"- **{code + ' — ' if code else ''}{name}**{detail} [E{idx}]")
        head = (
            f"Yes — for **{chosen_year}**, VNU-UET offers the following matching programme(s):"
            if english else
            f"Có bạn nhé — năm **{chosen_year}**, VNU-UET tuyển sinh ngành phù hợp sau:"
        )
        return head + "\n" + "\n".join(lines), matched, True

    if not matched:
        topic_label = " ".join(domain_words) or raw_domain.strip()
        sample = year_rows[:1]
        if english:
            return (
                f"No — VNU-UET's **{chosen_year}** regular undergraduate catalog does not list a programme focused on **{topic_label}** [E1]. Let me know if you want the full 20-programme list!"
            ), sample, True
        return (
            f"Không — trong danh mục tuyển sinh đại học chính quy năm **{chosen_year}** của VNU-UET hiện không có ngành đào tạo chuyên về **{topic_label}** [E1]. Nếu bạn muốn xem danh sách các ngành công nghệ – kỹ thuật hiện có thì nhắn mình nhé!"
        ), sample, True
    return None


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
    all_items: list[dict] | None = None,
) -> tuple[str, list[dict], bool] | None:
    """Return (formatted_answer, selected_rows, used_e_markers) when verified structured rows suffice directly.

    Returns None when multi-part synthesis, nuanced comparison, prediction framing,
    or unstructured fixtures require the full LLM grounded generation path.
    """
    if not packed_rows:
        return None

    # Handle explicit HSA /150 score evaluation or HSA-vs-/30 cutoff requests before unified /30 cutoff fallback.
    res_hsa = _try_format_hsa_score_or_cutoff(
        question=question,
        effective_question=effective_question,
        requested_codes=requested_codes,
        subject_hint=subject_hint,
        packed_rows=packed_rows,
        all_items=all_items,
        target_years=target_years,
        english=english,
    )
    if res_hsa is not None:
        return res_hsa

    if prediction_framed:
        if topic not in {"cutoff", "methods", None}:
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
        res_score_cmp = _try_format_cutoff_with_candidate_score(
            question=question,
            effective_question=effective_question,
            cutoff_row=cutoff_row,
            packed_rows=packed_rows,
            english=english,
            all_items=all_items,
        )
        if res_score_cmp is not None:
            return res_score_cmp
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
    if "hsa_exam" in detected_topics and (
        len(detected_topics) >= 2
        or re.search(r"\b(?:hieu luc|thoi han|bao lau|het han)\b", fold_text(effective_question))
    ):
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

    if (
        (
            topic == "enrolment"
            and re.search(
                r"\b(?:giay\s+to|can\s+gi|chuan\s+bi|ban\s+chinh|ban\s+sao|ban\s+nao|giay\s+khai\s+sinh|"
                r"hoc\s+ba|cccd|giay\s+bao|kham\s+suc\s+khoe|anh\s+the|nghia\s+vu\s+quan\s+su|"
                r"ho\s+so\s+nhap\s+hoc|thu\s+tuc\s+nhap\s+hoc|nop\s+(?:truc\s+tuyen\s+)?(?:o|qua|tai)\s+dau)\b",
                fold_text(effective_question),
            )
        )
        or (
            "enrolment" in detected_topics
            and ("contact" in detected_topics or "applications" in detected_topics or len(detected_topics) >= 2)
        )
    ):
        res = _try_format_composite_enrolment(
            packed_rows,
            english=english,
            question=question,
            effective_question=effective_question,
            all_items=all_items,
            target_years=target_years,
        )
        if res is not None:
            return res

    res = _try_format_direct_admission_award(effective_question, packed_rows, english=english)
    if res is not None:
        return res

    if (
        not (len(requested_codes) >= 2 and ("cutoff" in detected_topics or "tuition" in detected_topics))
        and (
            topic in {"methods", "entry_threshold", "programmes"}
            or "methods" in detected_topics
            or re.search(r"\b(?:ielts|toefl)\b", fold_text(effective_question))
        )
    ):
        res = _try_format_methods_with_scores(
            question, packed_rows, english=english, all_items=all_items, target_years=target_years
        )
        if res is not None:
            return res

    cutoff_pool = list(all_items or packed_rows)
    matched_specific_prog = bool(
        subject_hint
        and any(
            _match_row_to_programme(r, requested_codes, subject_hint)
            for r in cutoff_pool
            if r.get("metadata", {}).get("topic") == "cutoff"
        )
    )
    if not requested_codes and topic in {"cutoff", "methods", "programmes", None} and (
        not matched_specific_prog
        or re.search(r"\b(?:may\s+nganh|cac\s+nganh|nhung\s+nganh|nganh\s+nao|cua\s+nao|which\s+majors?|what\s+majors?)\b", fold_text(effective_question))
    ):
        res = _try_format_score_band_cutoffs(
            effective_question,
            cutoff_pool,
            target_years=target_years,
            english=english,
        )
        if res is not None:
            return res

    if topic == "scholarships" or ("scholarships" in detected_topics and len(detected_topics) == 1):
        res = _try_format_scholarships(requested_codes, subject_hint, packed_rows, english=english)
        if res is not None:
            return res

    if "tuition" in detected_topics and "scholarships" in detected_topics and (requested_codes or subject_hint):
        tuition_rows = [
            r for r in packed_rows
            if r.get("metadata", {}).get("topic") == "tuition"
            and _match_row_to_programme(r, requested_codes, subject_hint)
        ]
        sch_res = _try_format_scholarships(requested_codes, subject_hint, packed_rows, english=english)
        if tuition_rows and sch_res is not None:
            t_text = _format_tuition_row(tuition_rows[0], english=english)
            if t_text:
                sch_txt, sch_used, _ = sch_res
                merged_rows = [tuition_rows[0]] + [r for r in sch_used if r is not tuition_rows[0]]
                t_tag = "[E1]"
                t_formatted = re.sub(r"\s*\[1\]\.$", f" {t_tag}.", t_text)
                def _remap_sch(m: re.Match[str]) -> str:
                    old_idx = int(m.group(1))
                    if 1 <= old_idx <= len(sch_used):
                        return f"[E{merged_rows.index(sch_used[old_idx - 1]) + 1}]"
                    return m.group(0)
                sch_remapped = re.sub(r"\[E(\d+)\]", _remap_sch, sch_txt)
                return t_formatted + "\n\n" + sch_remapped, merged_rows, True

    if "tuition" in detected_topics:
        res = _try_format_broad_and_specific_tuition(
            effective_question, requested_codes, subject_hint, packed_rows, english=english
        )
        if res is not None:
            return res

    if "programmes" in detected_topics and "tuition" in detected_topics:
        res = _try_format_programmes_and_specific_tuition(
            effective_question, requested_codes, subject_hint, packed_rows, english=english
        )
        if res is not None:
            return res

    if not requested_codes and (
        topic in {"programmes", "cutoff", "tuition"}
        or (
            topic is None
            and bool(detected_topics & {"programmes", "cutoff", "tuition"})
            and not (detected_topics & {"scholarships", "enrolment", "applications", "contact", "methods", "hsa_exam", "entry_threshold"})
        )
    ):
        res_ext = _try_format_metric_extrema(
            effective_question,
            cutoff_pool,
            target_years=target_years,
            english=english,
        )
        if res_ext is not None:
            return res_ext

    # Multi-programme + multi-metric comparison table (e.g. CN1 & CN8 tuition + cutoff in 2026)
    res_mm = _try_format_multi_metric_programme_table(
        effective_question=effective_question,
        requested_codes=requested_codes,
        packed_rows=packed_rows,
        all_items=all_items,
        detected_topics=detected_topics,
        target_years=target_years,
        english=english,
    )
    if res_mm is not None:
        return res_mm

    # Verified multi-year or multi-programme comparisons (e.g. 2026 vs 2025, CN1 vs CN8),
    # deferring to LLM reasoning if additional non-comparison sub-topics (e.g. IELTS/methods) are asked too.
    effective_topic = topic or (next(iter(detected_topics)) if len(detected_topics) == 1 else None)
    if effective_topic in {"cutoff", "tuition", "entry_threshold"} and len(detected_topics - {"hsa_exam"}) <= 1 and (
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
    tabular_topics = [t for t in ("programmes", "cutoff", "tuition", "entry_threshold") if t in detected_topics]
    folded_question = fold_text(question)
    if re.search(r"\b(?:lan luot|respectively)\b", folded_question) and {"cutoff", "entry_threshold"} <= set(tabular_topics):
        threshold_cue = re.search(r"\b(?:nguong|diem san|entry threshold)\b", folded_question)
        cutoff_cue = re.search(r"\b(?:diem chuan|diem trung tuyen|admission cutoff|cutoff(?: score)?)\b", folded_question)
        if threshold_cue and cutoff_cue and threshold_cue.start() < cutoff_cue.start():
            tabular_topics.remove("entry_threshold")
            tabular_topics.insert(tabular_topics.index("cutoff"), "entry_threshold")
    if len(tabular_topics) >= 2 and (len(requested_codes) == 1 or (subject_hint and len(requested_codes) <= 1)):
        fmt_map = {
            "programmes": _format_programme_row,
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

    folded = fold_text(effective_question)
    if (
        "tuition" in detected_topics
        and detected_topics <= {"tuition", "programmes"}
        and not requested_codes
        and not matched_specific_prog
        and not re.search(r"\b(?:chi\s+tieu|ma\s+nganh|to\s+hop|quota|major\s+code)\b", folded)
    ):
        t_pool = list(packed_rows)
        if all_items:
            eff_yrs = set(target_years or []) or {
                int(r["metadata"]["admission_year"])
                for r in packed_rows
                if isinstance(r.get("metadata", {}).get("admission_year"), int)
            }
            t_pool = [
                r for r in all_items
                if r.get("metadata", {}).get("topic") == "tuition"
                and (not eff_yrs or r.get("metadata", {}).get("admission_year") in eff_yrs)
            ]
        res = _try_format_general_tuition(t_pool, english=english)
        if res is not None:
            return res
    if not topic:
        return None
    # Keep multi-part or nuanced comparison queries on LLM reasoning.
    if len(detected_topics - {"hsa_exam"}) > 1 and topic != "programmes":
        return None
    if _COMPARISON_OR_NUANCE_RE.search(folded):
        return None

    if topic == "contact":
        for row in packed_rows:
            if row.get("metadata", {}).get("topic") == "contact":
                text = _format_contact_row(row, english=english)
                if text:
                    return text, [row], False
        return None

    if topic == "applications":
        if (
            not re.search(r"\b(?:(?:toi\s+da|bao\s+nhieu|may)\s+nguyen\s+vong|cong dang ky|dkytuyensinh|portal|le phi|fee|how many preferences)\b", folded)
            and asks_institution_code(folded)
        ):
            code_row = next(
                (
                    r for r in (packed_rows + list(all_items or []))
                    if "mã cơ sở đào tạo trong tuyển sinh" in r.get("content", "").lower()
                    and (not target_years or r.get("metadata", {}).get("admission_year") in target_years)
                ),
                None,
            )
            if code_row is not None:
                m_code = re.search(r"Mã cơ sở đào tạo trong tuyển sinh\s*:\s*([A-Z0-9]+)", code_row.get("content", ""), re.I)
                if m_code:
                    inst_code = m_code.group(1).strip().upper()
                    yr = code_row.get("metadata", {}).get("admission_year") or ""
                    yr_suffix = f" (năm {yr})" if yr and not english else (f" ({yr})" if yr else "")
                    ans = (
                        f"The VNU-UET institution/school code for undergraduate admissions{yr_suffix} is **{inst_code}** [1]."
                        if english else
                        f"Mã cơ sở đào tạo (mã trường) của Trường Đại học Công nghệ — ĐHQGHN trong tuyển sinh{yr_suffix} là **{inst_code}** [1]."
                    )
                    return ans, [code_row], False
        pref_row = next(
            (r for r in packed_rows if re.search(r"tối đa\s+\d+\s+nguyện vọng", r.get("content", ""), re.I)),
            None,
        )
        portal_row = next(
            (r for r in packed_rows if "địa chỉ đăng ký:" in r.get("content", "").lower()),
            None,
        )
        if pref_row and portal_row and re.search(r"\bnguyen vong\b", folded) and re.search(r"\b(?:dia chi|cong|web|truc tuyen|portal)\b", folded):
            m_nv = re.search(r"tối đa\s+(\d+)\s+nguyện vọng", pref_row.get("content", ""), re.I)
            m_url = re.search(r"Địa chỉ đăng ký:\s*(https?://\S+)", portal_row.get("content", ""), re.I)
            if m_nv and m_url:
                used_rows = [pref_row] if pref_row is portal_row else [pref_row, portal_row]
                p_ref = f"[E{used_rows.index(portal_row) + 1}]"
                if english:
                    ans = (
                        f"Candidates may register up to **{m_nv.group(1)} preferences** on the national portal [E1].\n\n"
                        f"**VNU-UET online registration portal:** {m_url.group(1)} {p_ref}."
                    )
                else:
                    ans = (
                        f"Thí sinh được đăng ký **tối đa {m_nv.group(1)} nguyện vọng** (xếp theo thứ tự ưu tiên từ cao xuống thấp) [E1].\n\n"
                        f"**Cổng đăng ký xét tuyển trực tuyến của UET:** {m_url.group(1)} {p_ref}."
                    )
                return ans, used_rows, True
        return None

    if topic == "hsa_exam":
        res = _format_provisional_hsa_2027(packed_rows, english=english)
        if res:
            return res[0], res[1], False
        return None

    if (
        topic == "programmes"
        and not requested_codes
        and not re.search(r"\bnguon\s+(?:tuyen|xet\s+tuyen)\b", fold_text(effective_question))
    ):
        res_filt = _try_format_filtered_programmes(
            effective_question,
            cutoff_pool,
            target_years=target_years,
            english=english,
        )
        if res_filt is not None:
            return res_filt

    if (
        topic == "programmes"
        and not requested_codes
        and not subject_hint
        and not re.search(r"\bnguon\s+(?:tuyen|xet\s+tuyen)\b", fold_text(effective_question))
    ):
        res = _format_programmes_catalogue(packed_rows, english=english, effective_question=effective_question)
        if res:
            return res[0], res[1], True

    if topic == "programmes" and not re.search(r"\b(?:co phai|dung khong)\b", folded):
        res = _try_format_programmes_request(
            effective_question, requested_codes, subject_hint, packed_rows, english=english
        )
        if res is not None:
            return res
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
    if topic == "cutoff":
        res_score_cmp = _try_format_cutoff_with_candidate_score(
            question=question,
            effective_question=effective_question,
            cutoff_row=chosen,
            packed_rows=packed_rows,
            english=english,
            all_items=all_items,
        )
        if res_score_cmp is not None:
            return res_score_cmp
    formatter = {
        "cutoff": _format_cutoff_row,
        "tuition": _format_tuition_row,
        "entry_threshold": _format_threshold_row,
    }[topic]
    text = formatter(chosen, english=english)
    if not text:
        return None
    return text, [chosen], False


def _provider_fallback_snippets(content: str) -> list[str]:
    """Clean evidence formatting and fit complete source units into short excerpts."""
    content = re.sub(r"(?m)^[ \t]*(?:#{1,6}(?:[ \t]+|$)|[-*+•][ \t]+)", "", content)
    content = re.sub(r"(?<!\w)(\*{1,3}|_{1,3}|`+)(\S(?:[^\n]*?\S)?)\1(?!\w)", r"\2", content)

    parts = [" ".join(field.split()) for field in content.split("|")]
    parts = [part for part in parts if part and not re.fullmatch(r"[-:*_`#]+|[^.!?;:]+:", part)]
    if not parts:
        return []

    separator = "; " if "|" in content else " "
    if separator == " ":
        parts = re.split(r"(?<=[.!?;]) (?=[^\W\d_])", parts[0])

    # Keep every unit in source order. A long sentence or field can exceed the
    # display target when splitting it would separate a claim from its conditions.
    snippets = []
    snippet = parts[0]
    for part in parts[1:]:
        joiner = " " if snippet.endswith((".", ";", "!", "?")) else separator
        next_snippet = snippet + joiner + part
        if len(next_snippet) > 360:
            snippets.append(snippet)
            snippet = part
        else:
            snippet = next_snippet
    snippets.append(snippet)
    return snippets


_FALLBACK_STOPWORDS = frozenset({
    "uet", "vnu", "dhcn", "dhqghn", "truong", "dai", "hoc", "nam", "cho", "minh", "em", "toi",
    "ban", "hoi", "la", "gi", "nao", "bao", "nhieu", "co", "khong", "ko", "duoc", "cua", "va",
    "voi", "hay", "ve", "tai", "o", "nha", "nhe", "a", "nhung", "cac", "mot", "hai", "ba",
})


def build_provider_fallback(
    *,
    packed_rows: list[dict],
    english: bool,
    prediction_framed: bool,
    topic: str | None = None,
    question: str = "",
    requested_codes: set[str] | None = None,
    degraded_reason: str | None = None,
) -> tuple[str, list[dict]] | None:
    """Build a focused fallback from verified retrieved records when the AI provider fails."""
    candidates = list(packed_rows or [])
    if topic:
        same_topic = [row for row in candidates if (row.get("metadata") or {}).get("topic") == topic]
        if same_topic:
            candidates = same_topic
        elif question:
            # Never dump completely unrelated topic rows when the requested topic has zero rows.
            candidates = []
    if requested_codes and candidates:
        code_matched = [
            row for row in candidates
            if _match_row_to_programme(row, requested_codes, "")
            or any(re.search(rf"\b{re.escape(c)}\b", str(row.get("content") or ""), re.I) for c in requested_codes)
        ]
        if code_matched:
            candidates = code_matched
    if question and candidates:
        q_tokens = {
            tok for tok in fold_text(question).split()
            if (len(tok) >= 3 or tok in {"ma", "ai", "cn"}) and tok not in _FALLBACK_STOPWORDS
        }
        if q_tokens:
            relevant = [
                row for row in candidates
                if q_tokens & set(fold_text(str(row.get("content") or "")).split())
            ]
            if relevant:
                candidates = relevant
            elif not topic and not requested_codes:
                return None
    selected = []
    lines = []
    for row in candidates:
        snippets = _provider_fallback_snippets(str(row.get("content") or ""))
        if not snippets:
            continue
        selected.append(row)
        yr = (row.get("metadata") or {}).get("admission_year")
        yr_prefix = (f"Year {yr}: " if english else f"Năm {yr}: ") if yr else ""
        for idx_s, snippet in enumerate(snippets):
            if idx_s == 0 and yr_prefix and str(yr) not in snippet:
                snippet = yr_prefix + snippet
            lines.append(f"- {snippet} [E{len(selected)}]")
        if len(selected) == 3:
            break
    if not lines:
        return None
    reason_vi = {
        "provider_rate_limited": "Nhà cung cấp AI đang tạm chạm hạn mức lượt gọi",
        "provider_overloaded": "Nhà cung cấp AI hiện đang quá tải",
        "provider_timeout": "Nhà cung cấp AI phản hồi quá thời gian chờ",
        "provider_unavailable": "Nhà cung cấp AI hiện tạm gián đoạn",
    }.get(degraded_reason or "", "Hệ thống AI tạm thời chạm hạn mức hoặc quá tải")
    reason_en = {
        "provider_rate_limited": "The AI provider is temporarily rate-limited",
        "provider_overloaded": "The AI provider is temporarily overloaded",
        "provider_timeout": "The AI provider timed out",
        "provider_unavailable": "The AI provider is temporarily unavailable",
    }.get(degraded_reason or "", "AI generation is temporarily rate-limited or overloaded")
    header = (
        f"{reason_en}; below are verified excerpts directly relevant to your question from VNU-UET official sources (you may retry shortly for a synthesized reply):"
        if english else
        f"{reason_vi}; dưới đây là trích đoạn xác minh liên quan trực tiếp từ nguồn UET để bạn đối chiếu (ngữ cảnh hội thoại vẫn được giữ khi bạn thử lại):"
    )
    if prediction_framed:
        caveat = (
            "CampusAI cannot guarantee admission; compare carefully against published benchmarks and conditions.\n\n"
            if english else
            "CampusAI không thể cam kết đỗ hay trượt; hãy đối chiếu với mốc tham khảo và điều kiện đã công bố:\n\n"
        )
        header = caveat + header
    return header + "\n" + "\n".join(lines), selected
