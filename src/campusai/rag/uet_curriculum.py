"""Compare published curriculum entries without inferring programme outcomes."""

from functools import lru_cache
import json
from pathlib import Path
import re

from .course_credits import folded
from .uet_direct import _parse_pipe_fields


@lru_cache(maxsize=1)
def _curricula() -> dict:
    return json.loads((Path(__file__).parent / "data" / "uet_curricula.json").read_text(encoding="utf-8"))


def _tokens(value: str) -> tuple[str, ...]:
    return tuple(re.findall(r"\w+", folded(value)))


def references_curriculum(question, previous_citations):
    """Use a curriculum reference only when it can be resolved to a packaged source."""
    if not re.search(
        r"\b(?:tai lieu|hoc phan|khung hoc|chuong trinh dao tao|dinh huong|curriculum|curricula|syllabus|documents?|tracks?)\b",
        folded(question),
    ):
        return False
    urls = {citation.get("url") for citation in previous_citations}
    return any(edition["url"] in urls for records in _curricula().values() for edition in records)


def asks_what_curriculum_lists(question):
    """Recognise a source-check frame without treating an instruction to write as a lookup."""
    return bool(re.search(
        r"\b(?:(?:tai lieu|khung hoc|chuong trinh(?: dao tao)?)\s+nao(?:\s+\w+){0,3}\s+(?:ghi|liet ke|neu|de cap)|"
        r"(?:which|does (?:either|this|the))\s+(?:curriculum|document|syllabus)(?:\s+\w+){0,3}\s+(?:lists?|mentions?|states?|includes?))\b",
        folded(question),
    ))


def _match_score(labels, focus, question):
    score = 0
    for label in labels:
        tokens = _tokens(label)
        if not tokens:
            continue
        text = f" {' '.join(tokens)} "
        if len(tokens) >= 2 and text in question:
            score = max(score, 8 + len(tokens))
        for phrase in focus:
            if f" {' '.join(phrase)} " in text:
                score = max(score, 2 * len(phrase))
    return score


def programme_curriculum(options, *, question, focus, year, english, catalogue_citation, named_codes=()):
    """Project a bounded set of source labels for the planned options."""
    terms = tuple(tokens for term in focus if (tokens := _tokens(term)))
    question_words = f" {' '.join(_tokens(question))} "
    lines, citations = [], []
    for code, name, row in options:
        citations.append(catalogue_citation(row))
        heading = f"**{name} ({code})** [{len(citations)}]"
        national_code = _parse_pipe_fields(row["content"]).get("mã ngành")
        edition = next(
            (record for record in reversed(_curricula().get(national_code, ())) if record["from_cohort"] <= year),
            None,
        )
        if edition is None:
            note = ("I don't have a verified curriculum applicable to this cohort for this programme."
                    if english else "Mình chưa có chương trình đào tạo đã xác minh áp dụng cho khóa này.")
            lines.append(f"{heading}\n- {note}")
            continue

        ranked_courses = sorted(
            ((_match_score(names, terms, question_words), key, names) for key, names in edition["courses"].items()),
            key=lambda course: (-course[0], course[1]),
        )
        courses = [names[1] if english and len(names) > 1 else names[0]
                   for score, _, names in ranked_courses[:3] if score]
        track = max(edition["tracks"], key=lambda text: _match_score([text], terms, question_words), default="")
        if track and not _match_score([track], terms, question_words):
            track = ""
        excerpt = "\n".join([edition["title"], *courses, *([track] if track else [])])
        citations.append({
            "title": edition["title"], "url": edition["url"], "status": "official", "page": None,
            "excerpt": excerpt,
        })
        cite = f"[{len(citations)}]"
        label = (f"Published curriculum from QH-{edition['from_cohort']}" if english
                 else f"Chương trình công bố từ khóa QH-{edition['from_cohort']}")
        details = []
        if courses:
            details.append(("Courses: " if english else "Học phần: ") + "; ".join(courses) + f" {cite}")
        if track:
            details.append(("Listed track: " if english else "Định hướng: ") + track + f" {cite}")
        if not details:
            details.append(("I couldn't verify a course or track matching the requested focus. " if english
                            else "Mình chưa xác minh được học phần hoặc định hướng khớp tiêu chí bạn hỏi. ") + cite)
        lines.append("\n".join([heading, label + " " + cite, *("- " + detail for detail in details)]))

    if not lines:
        return {
            "status": "insufficient_evidence", "year": year, "topic": "programmes", "citations": [],
            "policy_reason": "career_advisory",
            "answer": ("I couldn't match the requested options to UET's official catalogue for that intake."
                       if english else "Mình chưa đối chiếu được các lựa chọn với danh mục tuyển sinh chính thức của UET cho năm này."),
        }
    missing_codes = set(named_codes).difference(code for code, _, _ in options)
    if missing_codes:
        names = ", ".join(code for code in named_codes if code in missing_codes)
        lines.append((f"I couldn't verify the remaining options in this admissions catalogue: {names}."
                      if english else f"Mình chưa đối chiếu được các lựa chọn còn lại trong danh mục năm này: {names}."))
    note = ("The sources support the listed courses and tracks. They don't establish which programme goes deeper into your specific interest."
            if english else "Các nguồn xác nhận những học phần và định hướng nêu trên. Mình chưa đủ căn cứ để nói ngành nào đi sâu hơn vào đúng chủ đề bạn quan tâm.")
    return {
        "status": "answered", "year": year, "topic": "programmes", "citations": citations,
        "policy_reason": "career_advisory", "answer": "\n\n".join([*lines, note]),
    }
