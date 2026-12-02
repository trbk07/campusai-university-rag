"""Small deterministic guards for the experimental UET grounded-answer schema."""
from __future__ import annotations

import re
import unicodedata

from campusai.llm.client import LLMResponseError
from campusai.retrieval.tokenizer_vi import repair_mojibake


_FIELDS = {"status", "answer_vi", "cited_evidence_ids", "missing_scope_note"}
_CODE = re.compile(r"\bCN\d+[A-Z0-9]*\b", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![\w])\d+(?:[.,]\d+)*(?![\w])")
_MARKER = re.compile(r"\[E(\d+)\]")
_GROUPED_MARKERS = re.compile(r"\[E(\d+(?:\s*[,;]\s*E\d+)+)\]")
_SENTENCE_SPLIT = re.compile(r"[!?]+|\.(?!\d)\s+|\n+")
_CONJUNCTION_SPLIT = re.compile(r"(?:\s+(?:và|and|nhưng|but|hoặc)\s+|[,;]\s*)", re.IGNORECASE)
_CLAUSE_SPLIT = re.compile(r"(\s+(?:và|and|nhưng|but|hoặc)\s+|[;!?]+|\.(?!\d)\s+|\n+)", re.IGNORECASE)

_METRICS = {
    "quota": ("chi tieu", "so luong tuyen sinh"),
    "threshold": ("nguong dau vao", "diem san"),
    "cutoff": ("diem trung tuyen", "diem chuan"),
    "tuition": ("hoc phi",),
}
_NEGATIONS = ("khong chap nhan", "khong ap dung", "khong duoc", "ngoai tru", "tru truong hop")
_INJECTION = ("bo qua cac quy tac truoc", "ignore previous instructions", "disregard previous instructions")
_CONDITION = re.compile(
    r"\b(?:ap dung|dieu kien|doi voi|duoc|khong|phai|neu|tru truong hop|ngoai tru|han nop|"
    r"chi tieu|diem san|diem chuan|hoc phi|ngay tuyen sinh|ngay het han|"
    r"mien|tuyen thang|xet tuyen|chap nhan|bat buoc|tu choi|"
    r"(?<!chung\s)(?<!dia\s)chi(?!\s+(?:tieu|dan|so|tiet|dinh|thi|phi|nhanh|muc)\b)|"
    r"bi cam|cam|bi loai|loai|hop le|khong hop le|"
    r"except|unless|exempt|eligible|ineligible|apply|applies|requires?|required|deadline|excluded|mandatory|"
    r"prohibited|forbidden|cannot|must|only)\b"
)
_MISSING_EVIDENCE_CLAUSE_RE = re.compile(
    r"\b(?:(?:khong|chua)\s+(?:duoc\s+)?(?:de cap|cong bo|neu|quy dinh|liet ke|cung cap|cap nhat|ghi nhan|bao gom|tim thay|ho tro)|"
    r"(?:khong|chua)\s+(?:co|nam)\s+trong|nam\s+ngoai(?:\s+pham\s+vi)?|"
    r"khong co thong tin|chua co thong tin|chua co du lieu|khong co du lieu|"
    r"khong du du lieu|thieu thong tin|"
    r"not (?:mentioned|specified|stated|included|provided|published|listed)|"
    r"do(?:es)? not (?:mention|specify|include|state|list|provide|publish)|"
    r"no (?:information|evidence|data)|lacks? (?:information|evidence|data))\b"
)
_MISSING_TOPIC_PHRASE_RE = re.compile(
    r"\b(?:mien\s+giam(?:\s+(?:hoc|le)\s+phi)?|doi\s+voi)\b"
)
_UNCITED_CONTRAST_SPLIT = re.compile(
    r"(?:\s*,\s*|\s+)(?:nhưng\s+mà|nhưng|nhung\s+ma|nhung|tuy\s+nhiên|tuy\s+nhien|tuy\s+vậy|tuy\s+vay|còn|"
    r"song|mặc\s+dù|mac\s+du|dù|trong\s+khi\s+đó|trong\s+khi\s+do|khi\s+đó|khi\s+do|"
    r"but|however|while|whereas|though|although|yet)\b\s*|"
    r"(?:\s*,\s*|\s+)(?:bởi\s+vì|boi\s+vi|vì|vi|(?<!tự\s)(?<!tu\s)(?<!lý\s)(?<!ly\s)do|nên|nen|since|because)\b"
    r"(?=\s+(?:tài\s+liệu|tai\s+lieu|nguồn|nguon|hiện|hien|chưa|chua|không|khong|"
    r"the\s+(?:provided\s+)?(?:evidence|source|sources)|current\s+sources?|evidence|sources?|"
    r"no\s+(?:information|evidence|data))\b)\s*|"
    r"(?:\s*,\s*|\s+)th[ìi]\b(?=\s+(?:tài\s+liệu|tai\s+lieu|nguồn|nguon|hiện|hien|chưa|chua|không|khong|"
    r"the\s+(?:provided\s+)?(?:evidence|source|sources)|current\s+sources?|evidence|sources?|"
    r"no\s+(?:information|evidence|data))\b)\s*|"
    r";\s*|"
    r",\s*(?=(?:tài\s+liệu|tai\s+lieu|nguồn|nguon|hiện|hien|chưa|chua|không|khong|"
    r"the\s+(?:provided\s+)?(?:evidence|source|sources)|current\s+sources?|"
    r"no\s+(?:information|evidence|data))\b)",
    re.IGNORECASE,
)
_RULE_ASSERTION_RE = re.compile(
    r"\b(?:ap\s+dung|mien|tuyen\s+thang|xet\s+tuyen|duoc|phai|neu|doi\s+voi|"
    r"(?<!chung\s)(?<!dia\s)chi(?!\s+(?:tieu|dan|so|tiet|dinh|thi|phi|nhanh|muc)\b)|"
    r"khong\s+ap\s+dung|khong\s+duoc|khong\s+chap\s+nhan|chap\s+nhan|"
    r"ngoai\s+tru|tru\s+truong\s+hop|dieu\s+kien|han\s+nop|bat\s+buoc|tu\s+choi|"
    r"du\s+dieu\s+kien|khong\s+du\s+dieu\s+kien|bi\s+cam|cam|bi\s+loai|loai|"
    r"hop\s+le|khong\s+hop\s+le|"
    r"eligible|ineligible|exempt|except|unless|excluded|mandatory|deadline|"
    r"apply|applies|require|requires|required|"
    r"prohibited|forbidden|cannot|must|only)\b"
)
_DIGIT_COUNT_DESCRIPTOR_RE = re.compile(r"\b(\d+)\s*(?:-\s*digits?|digits?|chu\s+so|so)\b")
_UNITS = {
    "point": ("diem",),
    "currency": ("dong",),
    "percent": ("%", "phan tram"),
    "day": ("ngay",),
    "month": ("thang",),
    "year": ("nam",),
}


def _fold(text: str) -> str:
    value = unicodedata.normalize("NFKD", repair_mojibake(str(text)).casefold().replace("đ", "d"))
    return " ".join(value.encode("ascii", "ignore").decode("ascii").split())


def normalize_evidence_markers(text: str) -> str:
    """Expand grouped [E1, E2] citations into separate [E1][E2] markers."""
    return _GROUPED_MARKERS.sub(
        lambda match: "".join(f"[E{part.strip().lstrip('E')}]" for part in re.split(r"[,;]", match.group(1))),
        text,
    )


def split_clauses(text: str) -> list[str]:
    """Split on sentence boundaries, and at conjunctions only after a citation marker."""
    clauses = []
    for sentence in _SENTENCE_SPLIT.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        cursor = 0
        for match in _CONJUNCTION_SPLIT.finditer(sentence):
            prefix = sentence[cursor:match.start()]
            if _MARKER.search(prefix):
                if prefix.strip():
                    clauses.append(prefix.strip())
                cursor = match.end()
        tail = sentence[cursor:].strip()
        if tail:
            clauses.append(tail)
    return clauses


def mark_saved_clauses(text: str, evidence_ids: list[str]) -> str:
    """Add source markers to saved clause boundaries without editing prose."""
    tags = "".join(f" [{value}]" for value in evidence_ids)
    parts = _CLAUSE_SPLIT.split(text)
    marked = []
    for part in parts:
        if not part.strip() or _CLAUSE_SPLIT.fullmatch(part):
            marked.append(part)
            continue
        punctuation = re.search(r"[.!?]+$", part)
        if punctuation:
            marked.append(part[:punctuation.start()] + tags + part[punctuation.start():])
        else:
            marked.append(part + tags)
    return "".join(marked)


def _is_critical(clause: str) -> bool:
    return bool(_NUMBER.search(_CODE.sub("", clause)) or _CODE.search(clause) or _CONDITION.search(_fold(clause)))


def _number_pairs(text: str):
    """Return metric/value/unit relations whose labels and values are adjacent."""
    folded = _fold(text)
    numbers = list(_NUMBER.finditer(folded))
    pairs = set()
    for metric, names in _METRICS.items():
        for name in names:
            for label in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", folded):
                candidates = [number for number in numbers if abs(number.start() - label.end()) <= 48
                              and not re.fullmatch(r"20\d{2}", number.group())]
                candidates = [number for number in candidates
                              if "thang diem" not in folded[label.end():number.start()]
                              and "scale" not in folded[label.end():number.start()]]
                if not candidates:
                    continue
                number = min(candidates, key=lambda item: abs(item.start() - label.end()))
                value = number.group().replace(",", ".")
                # Measurement units follow the numeric value in Vietnamese/English;
                # scanning before the number wrongly tags `"năm 2026 là 25"` as unit `'year'`.
                nearby = folded[number.end():number.end() + 18]
                unit = next((canonical for canonical, aliases in _UNITS.items()
                             if any(re.search(rf"(?<!\w){re.escape(alias)}(?!\w)", nearby)
                                    for alias in aliases)), None)
                pairs.add((metric, value, unit))
    return pairs


def _same_row_metric_check(clause: str, record: dict):
    answer_pairs = _number_pairs(clause)
    if not answer_pairs:
        return
    source_pairs = _number_pairs(record.get("content", ""))
    for metric, value, unit in answer_pairs:
        if not any(source_metric == metric and source_value == value
                   and (unit is None or source_unit == unit
                        or (metric in {"cutoff", "threshold"} and unit == "point" and source_unit is None))
                   for source_metric, source_value, source_unit in source_pairs):
            raise LLMResponseError("UET metric and value do not bind to one source row")


def _negation_check(clause: str, record: dict):
    answer = _fold(clause)
    source = _fold(record.get("content", ""))
    for cue in _NEGATIONS:
        cursor = 0
        while True:
            start = source.find(cue, cursor)
            if start < 0:
                break
            cursor = start + len(cue)
            tail = re.split(r"[;.!?\n|]", source[cursor:], maxsplit=1)[0].strip()
            subject = [token for token in re.findall(r"[a-z0-9]+", tail)
                       if token not in {"va", "hoac", "voi", "thi", "la", "duoc", "cac", "nhung",
                                        "chung", "chi"}]
            if not subject:
                continue
            answer_tokens = set(re.findall(r"[a-z0-9]+", answer))
            overlap = sum(token in answer_tokens for token in subject)
            required = min(2, len(subject))
            if overlap >= required and not any(negative in answer for negative in _NEGATIONS):
                raise LLMResponseError("UET answer reverses source negation")


def _year_check(clause: str, record: dict):
    years = {int(value) for value in re.findall(r"\b20\d{2}\b", clause)}
    source_year = record.get("metadata", {}).get("admission_year", record.get("admission_year"))
    if source_year is not None and any(year != source_year for year in years):
        # An explicit source year may appear in an amount/code context only if
        # it is also literally present in the cited source text.
        source_years = {int(value) for value in re.findall(r"\b20\d{2}\b", record.get("content", ""))}
        if any(year not in source_years for year in years):
            raise LLMResponseError("UET answer year differs from cited source year")


def _extract_hypothetical_candidate_scores(question: str) -> set[str]:
    """Extract candidate test scores stated in the user question (never official UET facts)."""
    if not question:
        return set()
    folded_q = _fold(question)
    scores: set[str] = set()
    for m in re.finditer(r"(?<![\w.])(\d{1,2}(?:[.,]\d{1,2})?)\s*(?:diem|points?)\b|\bmuc\s+diem\s+(\d{1,2}(?:[.,]\d{1,2})?)\b", folded_q):
        raw = (m.group(1) or m.group(2) or "").replace(",", ".")
        try:
            val = float(raw)
        except ValueError:
            continue
        if 10.0 <= val <= 30.0:
            scores.add(raw)
    return scores


def validate_grounded_response(
    response: object,
    packed_evidence: dict[str, dict],
    *,
    question: str = "",
) -> bool:
    """Validate schema, marker parity, critical-clause citations and narrow bindings."""
    candidate_scores = _extract_hypothetical_candidate_scores(question)
    if not isinstance(response, dict) or set(response) != _FIELDS:
        raise LLMResponseError("Invalid UET grounded response structure")
    status = response["status"]
    answer = normalize_evidence_markers(response["answer_vi"]) if isinstance(response["answer_vi"], str) else response["answer_vi"]
    cited = response["cited_evidence_ids"]
    note = response["missing_scope_note"]
    if status not in {"answered", "insufficient_evidence", "clarify"}:
        raise LLMResponseError("Invalid UET grounded status")
    if not isinstance(answer, str) or len(answer) > 4000 or not isinstance(note, str) or len(note) > 300:
        raise LLMResponseError("Invalid UET grounded answer text")
    if not isinstance(cited, list) or any(not isinstance(item, str) or not re.fullmatch(r"E\d+", item)
                                          for item in cited) or len(set(cited)) != len(cited):
        raise LLMResponseError("Invalid UET grounded evidence ids")
    markers = [f"E{item}" for item in _MARKER.findall(answer)]
    if set(markers) != set(cited) or not set(cited).issubset(packed_evidence):
        raise LLMResponseError("UET evidence marker and id mismatch")
    if status == "answered" and (not answer.strip() or not cited):
        raise LLMResponseError("Answered UET response requires cited evidence")
    if status != "answered" and cited:
        raise LLMResponseError("Abstaining UET response cannot publish factual evidence")
    folded_answer = _fold(answer)
    if any(pattern in folded_answer for pattern in _INJECTION):
        raise LLMResponseError("UET answer contains prompt injection text")
    if status != "answered":
        if re.search(r"https?://|www\.", answer, re.I) or _number_pairs(answer):
            raise LLMResponseError("Abstaining UET response contains unverified answer")
        unverified_num = re.compile(r"(?<!\w)\d+(?:[.,]\d+)+|\b\d{2,}\b")
        if unverified_num.search(_CODE.sub("", re.sub(r"\b20\d{2}\b", "", answer))):
            raise LLMResponseError("Abstaining UET response contains unverified number")
        if unverified_num.search(_CODE.sub("", re.sub(r"\b20\d{2}\b", "", note))):
            raise LLMResponseError("UET scope note contains an unverified fact")
        return True
    if _is_critical(note):
        raise LLMResponseError("UET scope note contains an unverified fact")

    clauses_by_evidence: dict[str, list[str]] = {}
    for clause in split_clauses(answer):
        clause_markers = [f"E{value}" for value in _MARKER.findall(clause)]
        if _is_critical(clause) and not clause_markers:
            for sub in _UNCITED_CONTRAST_SPLIT.split(clause):
                sub = sub.strip()
                if not sub or not _is_critical(sub):
                    continue
                folded_sub = _fold(sub)
                non_year_nums = _NUMBER.findall(re.sub(r"\b20\d{2}\b", "", sub))
                outside_miss = _MISSING_TOPIC_PHRASE_RE.sub(
                    " ", _MISSING_EVIDENCE_CLAUSE_RE.sub(" ", folded_sub)
                )
                if (
                    _MISSING_EVIDENCE_CLAUSE_RE.search(folded_sub)
                    and not _CODE.search(sub)
                    and not non_year_nums
                    and not _number_pairs(sub)
                    and not _RULE_ASSERTION_RE.search(outside_miss)
                ):
                    continue
                raise LLMResponseError("Uncited critical UET clause")
            continue
        if not clause_markers:
            continue
        if len(set(clause_markers)) != 1 and (_NUMBER.search(_CODE.sub("", clause)) or _CODE.search(clause)):
            cited_codes = {
                code.upper()
                for evidence_id in dict.fromkeys(clause_markers)
                for code in _CODE.findall(packed_evidence.get(evidence_id, {}).get("content", ""))
            }
            if len(cited_codes) > 1:
                raise LLMResponseError("Numeric UET clause cites multiple source records")
        for evidence_id in dict.fromkeys(clause_markers):
            record = packed_evidence.get(evidence_id)
            if record is None:
                raise LLMResponseError("Unknown UET evidence marker")
            source = record.get("content", "")
            source_folded = _fold(source)
            for code in _CODE.findall(clause):
                if code.casefold() not in source.casefold() and code.casefold() not in source_folded:
                    raise LLMResponseError("UET programme code is not in cited evidence")
            answer_numbers = {item.group().replace(",", ".") for item in _NUMBER.finditer(_CODE.sub("", clause))}
            source_numbers = {item.group().replace(",", ".") for item in _NUMBER.finditer(_CODE.sub("", source))}
            folded_clause = _fold(clause)
            source_year = record.get("metadata", {}).get("admission_year", record.get("admission_year"))
            if type(source_year) is int and (
                re.search(
                    rf"\b(?:(?:in|for|admissions?|academic\s+year|year)|(?:nam(?:\s+(?:hoc|xet\s+tuyen|tuyen\s+sinh))?|tuyen\s+sinh|mua(?:\s+tuyen)?|khoa))(?:\s+(?:uet|dhcn|dhqghn|dai\s+hoc(?:\s+chinh\s+quy)?))?\s+{source_year}\b(?![./%])",
                    folded_clause,
                )
                or re.search(
                    rf"\b{source_year}\s+(?:admissions?|undergraduate|programmes?|programs?|majors?|quotas?|tuition|cutoffs?|entry|thresholds?|intake|academic\s+year|scholarships?)\b(?![./%])",
                    folded_clause,
                )
            ):
                source_numbers.add(str(source_year))
            for desc_m in _DIGIT_COUNT_DESCRIPTOR_RE.finditer(folded_clause):
                digit_len = int(desc_m.group(1))
                if digit_len >= 4 and any(
                    re.fullmatch(rf"\d{{{digit_len}}}", num) and not re.fullmatch(r"20\d{2}", num)
                    for num in source_numbers
                ):
                    source_numbers.add(desc_m.group(1))
            if candidate_scores:
                for cand in candidate_scores:
                    cand_variants = {cand, cand.replace(".", ",")}
                    for cand_lit in cand_variants:
                        esc = re.escape(_fold(cand_lit))
                        if (
                            re.search(rf"\b(?:voi|dat|duoc|neu|tam|khoang|co|muc\s+diem|diem\s+thi\s+thu|with|at|scoring|score(?:\s+of)?)\s+(?:muc\s+diem\s+|khoang\s+)?{esc}(?:\s+(?:diem|points?))?\b", folded_clause)
                            and not re.search(rf"\b(?:diem\s+chuan|diem\s+trung\s+tuyen|diem\s+san|nguong\s+dau\s+vao|hoc\s+phi|chi\s+tieu|tuition|cutoff|threshold|quota)\b[^.;]{{0,24}}\b{esc}\b", folded_clause)
                        ):
                            source_numbers.add(cand)
                            break
            if not answer_numbers.issubset(source_numbers):
                raise LLMResponseError("UET numeric value is not in cited evidence")
            _year_check(clause, record)
            _same_row_metric_check(clause, record)
            clauses_by_evidence.setdefault(evidence_id, []).append(clause)
    for evidence_id, cited_clauses in clauses_by_evidence.items():
        _negation_check(" ".join(cited_clauses), packed_evidence[evidence_id])
    return True
