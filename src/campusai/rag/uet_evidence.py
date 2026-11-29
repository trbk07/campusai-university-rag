"""Resolve admissions scope and retrieve evidence for the UET answer service."""

import re

from campusai.rag.context import validate_history
from campusai.retrieval.tokenizer_vi import normalized_tokens, tokenize
from campusai.retrieval.uet import retrieve_uet


_YEAR = r"20\d{2}"
_ACADEMIC_YEAR = re.compile(rf"\b({_YEAR})\s*[-–—/]\s*({_YEAR})\b")
_YEAR_EXCLUSION = re.compile(
    r"\b(?:dung\s+(?:lay|dung)|khong\s+(?:lay|phai|dung)|thay\s+the|"
    r"instead\s+of|rather\s+than|not)\b(?:\s+muc)?\s*$"
)
_TOPICS = {
    "tuition": r"\b(?:hoc phi|tuition)\b",
    "scholarships": r"\b(?:hoc bong|scholarships?)\b",
    "contact": r"\b(?:lien he|so dien thoai|email|e mail|contacts?)\b",
    "cutoff": r"\b(?:diem chuan|diem trung tuyen|cutoffs?)\b",
    "entry_threshold": r"\b(?:nguong(?: dau vao| bao dam)?|diem san|entry threshold)\b",
    "enrolment": r"\b(?:nhap hoc|minh chung|studenthub|enrol[l]?ment)\b",
    "applications": r"\b(?:dang ky|cong nop ho so|application portal)\b",
    "programmes": r"\b(?:nganh nao|cac nganh|danh sach nganh|chi tieu|programmes?)\b",
    "methods": r"\b(?:phuong thuc|to hop|dieu kien xet tuyen|admissions methods)\b",
}


def _scope(question, selected_year):
    # Fold each token independently so original and folded tokens stay in order.
    folded = " ".join(normalized_tokens(token)[-1] for token in tokenize(question))
    topics = {
        topic for topic, pattern in _TOPICS.items() if re.search(pattern, folded)
    }
    if "enrolment" in topics:
        topics.discard("methods")
    if topics == {"methods", "programmes"} and re.search(r"\bto hop [a-z]\d{2}\b", folded):
        topics.discard("programmes")
    if not topics and re.search(r"\b(?:ielts|toefl)\b", folded) and re.search(
        r"\b(?:quy doi|cong diem|diem cong|conversion|bonus)\b", folded
    ):
        topics.add("methods")
    if (not topics and re.search(r"\bhsa\b", folded)
            and re.search(r"\b(?:ky thi|bai thi|dinh huong|exam|outlook)\b", folded)):
        topics.add("hsa_exam")
    years = _requested_years(question)
    if len(years) > 1:
        return None, None
    # Topic hints narrow known requests; an unfamiliar paraphrase must still
    # reach the authorized corpus. Multiple topics can also be retrieved together.
    return next(iter(years), selected_year), topics.pop() if len(topics) == 1 else None


def _requested_years(question):
    excluded_spans = []
    for match in _ACADEMIC_YEAR.finditer(question):
        # Match the exclusion cue against the original prefix after accent
        # folding. Periods and punctuation do not change the target year.
        folded_prefix = " ".join(normalized_tokens(token)[-1] for token in tokenize(question[:match.start()]))
        if _YEAR_EXCLUSION.search(folded_prefix[-80:]):
            excluded_spans.append(match.span())
    years = set()
    for match in re.finditer(rf"\b{_YEAR}\b", question):
        if any(start <= match.start() < end for start, end in excluded_spans):
            continue
        period = next((item for item in _ACADEMIC_YEAR.finditer(question)
                       if item.start() <= match.start() < item.end()), None)
        if period and int(period[2]) == int(period[1]) + 1:
            # An academic-year label is one period. Retrieval indexes the
            # starting academic year and must not turn 2027-28 into 2028.
            if match.start() == period.start():
                years.add(int(period[1]))
            continue
        years.add(int(match[0]))
    return years


def requested_academic_period(question):
    years = _requested_years(question)
    if len(years) != 1:
        return None
    year = next(iter(years))
    return next(((int(match[1]), int(match[2])) for match in _ACADEMIC_YEAR.finditer(question)
                 if int(match[1]) == year and int(match[2]) == year + 1), None)


def resolve_uet_question(question, history=None, *, selected_year=None):
    turns = validate_history(history)
    folded = " ".join(normalized_tokens(token)[-1] for token in tokenize(question))
    year, topic = _scope(question, selected_year)
    explicit_year = bool(_requested_years(question))
    current_codes = re.findall(r"\bCN\d+\b", question, re.I)
    local_subject = bool(current_codes or re.search(
        r"\bnganh\s+(?:cong nghe|khoa hoc|ky thuat|mang|he thong|tri tue)\b", folded
    ))
    subject_deixis = bool(re.search(r"\bnganh (?:do|nay|ay)\b", folded)) and not local_subject
    period_deixis = bool(re.search(r"\b(?:nam|mua) (?:do|nay|ay)\b", folded)) and not explicit_year
    discourse_deixis = bool(re.search(r"\b(?:diem do|quy dinh do|nhu (?:tren|vay)|thi sao)\b", folded))
    leading_continuation = bool(re.match(r"^\s*(?:the\s+)?con\b", folded))
    current_is_scoped = explicit_year and (topic is not None or local_subject)
    contextual = subject_deixis or period_deixis or discourse_deixis or (
        leading_continuation and not current_is_scoped)
    if year is None and len(_requested_years(question)) > 1:
        return question, year, topic, True
    if not contextual:
        return question, year, topic, False
    users = [text for role, text in turns if role == "user"]
    if not users:
        if (not (subject_deixis or period_deixis or discourse_deixis)
                and local_subject and
                (year is not None or selected_year is not None)):
            return question, year, topic, False
        return question, year, topic, True
    # Only user language supplies context. Assistant prose never becomes evidence.
    anchor, anchor_year, anchor_topic, ambiguous = resolve_uet_question(
        users[-1], [{"role": "user", "content": text} for text in users[:-1]])
    if ambiguous:
        return question, year, topic, True
    codes = re.findall(r"\bCN\d+\b", anchor, re.I)
    if len(set(code.upper() for code in codes)) > 1 and not current_codes:
        return question, year, topic, True
    new_named_programme = bool(re.search(r"\bnganh (?!do\b|nay\b)\w+", folded))
    if new_named_programme:
        anchor = ""
    elif current_codes:
        anchor = re.sub(r"\bCN\d+\b", "", anchor, flags=re.I)
    anchor = re.sub(rf"\b{_YEAR}\b", "", anchor)
    if not explicit_year and anchor_year is not None:
        year = anchor_year
    return question + "\nNgữ cảnh từ người hỏi: " + anchor, year, topic or anchor_topic, False


def collect_uet_evidence(question, bm25, dense, *, selected_year=None, history=None):
    query, year, topic, clarify = resolve_uet_question(question, history, selected_year=selected_year)
    if clarify:
        return {"status": "clarification", "year": year, "topic": topic, "evidence": []}
    evidence = retrieve_uet(query, bm25, dense, year=year, topic=topic)
    return {
        "status": "evidence_ready" if evidence else "insufficient_evidence",
        "year": evidence[0]["metadata"]["admission_year"] if evidence else year,
        "topic": topic,
        "evidence": evidence,
    }
