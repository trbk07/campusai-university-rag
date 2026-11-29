"""Resolve admissions scope and retrieve evidence for the UET answer service."""

import re

from campusai.retrieval.tokenizer_vi import normalized_tokens, tokenize
from campusai.retrieval.uet import retrieve_uet


_YEAR = r"20\d{2}"
_ACADEMIC_YEAR = re.compile(rf"\b({_YEAR})\s*[-–—/]\s*({_YEAR})\b")
_TOPICS = {
    "tuition": r"\b(?:hoc phi|tuition)\b",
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
    if topics == {"tuition"}:
        year_text = _ACADEMIC_YEAR.sub(
            lambda match: match[1] if int(match[2]) == int(match[1]) + 1 else match[0],
            question,
        )
    years = {int(value) for value in re.findall(rf"\b{_YEAR}\b", year_text)}
    if len(years) > 1 or len(topics) != 1:
        return None, None
    return next(iter(years), selected_year), topics.pop()


def collect_uet_evidence(question, bm25, dense, *, selected_year=None):
    year, topic = _scope(question, selected_year)
    if topic is None:
        return {"status": "clarification", "year": year, "topic": topic, "evidence": []}
    evidence = retrieve_uet(question, bm25, dense, year=year, topic=topic)
    return {
        "status": "evidence_ready" if evidence else "insufficient_evidence",
        "year": evidence[0]["metadata"]["admission_year"] if evidence else year,
        "topic": topic,
        "evidence": evidence,
    }
