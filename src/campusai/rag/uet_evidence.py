"""Resolve admissions scope and retrieve evidence for the UET answer service."""

import re

from campusai.rag.context import validate_history
from campusai.retrieval.tokenizer_vi import normalized_tokens, tokenize
from campusai.retrieval.uet import retrieve_uet


_YEAR = r"20\d{2}"
_ACADEMIC_YEAR = re.compile(rf"\b({_YEAR})\s*[-–—/]\s*({_YEAR})\b")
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
    year_text = question
    if "tuition" in topics:
        year_text = _ACADEMIC_YEAR.sub(
            lambda match: match[1] if int(match[2]) == int(match[1]) + 1 else match[0],
            question,
        )
    years = {int(value) for value in re.findall(rf"\b{_YEAR}\b", year_text)}
    if len(years) > 1:
        return None, None
    # Topic hints narrow known requests; an unfamiliar paraphrase must still
    # reach the authorized corpus. Multiple topics can also be retrieved together.
    return next(iter(years), selected_year), topics.pop() if len(topics) == 1 else None


def resolve_uet_question(question, history=None, *, selected_year=None):
    turns = validate_history(history)
    folded = " ".join(normalized_tokens(token)[-1] for token in tokenize(question))
    contextual = bool(re.search(r"\b(?:con|nganh (?:do|nay)|nam (?:do|nay)|nhu (?:tren|vay)|thi sao)\b", folded))
    explicit_year = bool(re.search(rf"\b{_YEAR}\b", question))
    year, topic = _scope(question, selected_year)
    if year is None and len(set(re.findall(rf"\b{_YEAR}\b", question))) > 1:
        return question, year, topic, True
    if not contextual:
        return question, year, topic, False
    users = [text for role, text in turns if role == "user"]
    if not users:
        return question, year, topic, True
    # Only user language supplies context. Assistant prose never becomes evidence.
    anchor, anchor_year, anchor_topic, ambiguous = resolve_uet_question(
        users[-1], [{"role": "user", "content": text} for text in users[:-1]])
    if ambiguous:
        return question, year, topic, True
    codes = re.findall(r"\bCN\d+\b", anchor, re.I)
    current_codes = re.findall(r"\bCN\d+\b", question, re.I)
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
