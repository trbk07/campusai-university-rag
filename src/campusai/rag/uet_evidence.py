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
_TOPIC_QUERY = {
    "tuition": "Học phí", "scholarships": "Học bổng", "contact": "Liên hệ",
    "cutoff": "Điểm chuẩn", "entry_threshold": "Ngưỡng đầu vào",
    "enrolment": "Nhập học", "applications": "Đăng ký",
    "programmes": "Danh sách ngành", "methods": "Phương thức xét tuyển",
    "hsa_exam": "Kỳ thi HSA",
}
_METHOD = re.compile(
    r"\b(?:SAT|HSA|TSA|THPT|V-SAT|xét tuyển thẳng|ưu tiên xét tuyển|đánh giá năng lực)\b", re.I
)


def _fold(text):
    return " ".join(normalized_tokens(token)[-1] for token in tokenize(text))


def _is_academic_period(question, match):
    if int(match[2]) != int(match[1]) + 1:
        return False
    prefix = _fold(question[:match.start()])
    labelled = bool(re.search(r"\b(?:nam hoc|nien khoa|khoa|academic year)\s*$", prefix))
    # A slash is the conventional compact academic-year label. A comparison
    # cue without a label instead denotes two years and must stay ambiguous.
    slash = "/" in match[0] and not re.search(r"\b(?:so sanh|doi chieu|compare)\b", prefix)
    return labelled or slash


def normalize_academic_year_ranges(question):
    """Normalize only a labelled/conventional single academic period."""
    return _ACADEMIC_YEAR.sub(
        lambda match: match[1] if _is_academic_period(question, match) else match[0], question
    )


def _programme_subject(question):
    codes = re.findall(r"\bCN\d+\b", question, re.I)
    if codes:
        return " ".join(dict.fromkeys(code.upper() for code in codes))
    # Keep only the named programme, never earlier factual prose or amounts.
    match = re.search(
        r"\bngành\s+(?!(?:đó|này|ấy|nào|gì)\b)([^?.!;\n]+)", question, re.I
    )
    if not match:
        return ""
    name = re.split(r"\b(?:năm|theo|bằng|có|là|được|thì|với|đạt)\b|[,/:]", match[1], maxsplit=1, flags=re.I)[0].strip()
    return "ngành " + name if name else ""


def _needs_programme(question, topic, subject):
    return (topic == "cutoff" and not subject
            and not re.search(r"\b(?:cac nganh|tat ca|danh sach|toan bo)\b", _fold(question)))


def _scope(question, selected_year):
    # Fold each token independently so original and folded tokens stay in order.
    folded = " ".join(normalized_tokens(token)[-1] for token in tokenize(question))
    topics = {
        topic for topic, pattern in _TOPICS.items() if re.search(pattern, folded)
    }
    if "enrolment" in topics:
        topics.discard("methods")
    if "entry_threshold" in topics:
        topics.discard("methods")
        if re.search(r"\b(?:co phai|khac|phan biet)\b.{0,24}\b(?:diem chuan|diem trung tuyen)\b", folded):
            topics.discard("cutoff")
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
    for start, end in reversed(excluded_spans):
        question = question[:start] + " " + question[end:]
    return {int(value) for value in re.findall(rf"\b{_YEAR}\b", normalize_academic_year_ranges(question))}


def requested_academic_period(question):
    years = _requested_years(question)
    if len(years) != 1:
        return None
    year = next(iter(years))
    return next(((int(match[1]), int(match[2])) for match in _ACADEMIC_YEAR.finditer(question)
                 if int(match[1]) == year and _is_academic_period(question, match)), None)


def resolve_uet_question(question, history=None, *, selected_year=None):
    # Slice before recursion, so an arbitrarily long follow-up chain cannot
    # recover a third user's slots. Assistant output supplies no referents.
    users = [text for role, text in validate_history(history) if role == "user"][-2:]
    return resolve_user_referents(question, users, selected_year=selected_year)


def resolve_user_referents(question, users, *, selected_year=None):
    """Resolve missing year/programme/method from at most two prior users."""
    users = users[-2:]
    folded = " ".join(normalized_tokens(token)[-1] for token in tokenize(question))
    year, topic = _scope(question, selected_year)
    explicit_year = bool(_requested_years(question))
    current_subject = _programme_subject(question)
    local_subject = bool(current_subject)
    subject_deixis = bool(re.search(r"\bnganh (?:do|nay|ay)\b", folded)) and not local_subject
    period_deixis = bool(re.search(r"\b(?:nam|mua) (?:do|nay|ay)\b", folded)) and not explicit_year
    discourse_deixis = bool(re.search(r"(?:(?<!\bthoi\s)\bdiem do\b|\b(?:quy dinh do|nhu (?:tren|vay)|thi sao)\b)", folded))
    leading_continuation = bool(re.match(r"^\s*(?:the\s+)?con\b", folded))
    current_is_scoped = explicit_year and (topic is not None or local_subject)
    contextual = subject_deixis or period_deixis or discourse_deixis or (
        leading_continuation and not current_is_scoped)
    if year is None and len(_requested_years(question)) > 1:
        return question, year, topic, True
    if not contextual:
        return question, year, topic, _needs_programme(question, topic, current_subject)
    if not users:
        if (not (subject_deixis or period_deixis or discourse_deixis)
                and local_subject and
                (topic is not None or year is not None or selected_year is not None)):
            return question, year, topic, False
        return question, year, topic, True
    anchor, anchor_year, anchor_topic, ambiguous = resolve_user_referents(users[-1], users[:-1])
    if ambiguous and not local_subject:
        return question, year, topic, True
    anchor_subject = _programme_subject(anchor)
    codes = re.findall(r"\bCN\d+\b", anchor_subject, re.I)
    if len(set(code.upper() for code in codes)) > 1 and not local_subject:
        return question, year, topic, True
    subject = current_subject or anchor_subject
    if subject_deixis and not subject:
        return question, year, topic, True
    if not explicit_year and anchor_year is not None:
        year = anchor_year
    method = _METHOD.findall(question) or _METHOD.findall(anchor)
    topic = topic or anchor_topic
    context = " / ".join(filter(None, [subject, " ".join(dict.fromkeys(method)), _TOPIC_QUERY.get(topic)]))
    return question + "\nNgữ cảnh từ người hỏi: " + context, year, topic, _needs_programme(question, topic, subject)


def collect_uet_evidence(question, bm25, dense, *, selected_year=None, history=None):
    query, year, topic, clarify = resolve_uet_question(question, history, selected_year=selected_year)
    if clarify:
        return {"status": "clarification", "year": year, "topic": topic, "evidence": []}
    broad_programmes = (
        topic == "programmes"
        and not _programme_subject(query)
        and not re.search(r"\bCN\d+\b", query, re.I)
        and not _METHOD.search(query)
    )
    if broad_programmes:
        evidence = retrieve_uet(query, bm25, dense, year=year, topic=topic, top_k=24)
        # Keep official programme-list rows first so broad catalogue questions
        # do not truncate to a partial scholarship subset.
        target_year = evidence[0]["metadata"]["admission_year"] if evidence else year
        programme_rows = [
            item for item in bm25.items
            if item["metadata"].get("status") == "official"
            and item["metadata"].get("topic") == "programmes"
            and (target_year is None or item["metadata"].get("admission_year") == target_year)
        ]
        seen = {item["chunk_id"] for item in programme_rows}
        evidence = programme_rows + [item for item in evidence if item["chunk_id"] not in seen]
        evidence = evidence[:24]
    else:
        evidence = retrieve_uet(query, bm25, dense, year=year, topic=topic)
    return {
        "status": "evidence_ready" if evidence else "insufficient_evidence",
        "year": evidence[0]["metadata"]["admission_year"] if evidence else year,
        "topic": topic,
        "evidence": evidence,
    }
