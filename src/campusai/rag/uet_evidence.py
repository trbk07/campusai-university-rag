"""Resolve admissions scope and retrieve evidence for the UET answer service."""

import re

from campusai.rag.context import validate_history
from campusai.rag.uet_intent import (
    classify_semantic_intent,
    extract_corpus_programmes,
    fuzzy_find_programme,
)
from campusai.retrieval.tokenizer_vi import normalized_tokens, tokenize
from campusai.retrieval.uet import retrieve_uet


_YEAR = r"20\d{2}"
_ACADEMIC_YEAR = re.compile(rf"\b({_YEAR})\s*[-–—/]\s*({_YEAR})\b")
_YEAR_EXCLUSION = re.compile(
    r"\b(?:dung\s+(?:lay|dung)|khong\s+(?:lay|phai|dung)|thay\s+the|"
    r"instead\s+of|rather\s+than|not)\b(?:\s+muc)?\s*$"
)
_TOPICS = {
    "tuition": r"\b(?:hoc phi|tuition|tuition fees?|cost)\b",
    "scholarships": r"\b(?:hoc bong|scholarships?)\b",
    "contact": r"\b(?:lien he|so dien thoai|sdt|hotline|email|e mail|tu van|dia chi|contacts?|phone)\b",
    "cutoff": r"\b(?:diem chuan|diem trung tuyen|lay\s+(?:bao\s+nhieu|bn|bnh|may)\s+diem|(?:bao\s+nhieu|bn|bnh|may)\s+diem|diem\s+(?:dau\s+vao|thi|xet)|cutoffs?|admission scores?)\b",
    "entry_threshold": r"\b(?:nguong(?: dau vao| bao dam)?|diem san|entry threshold|minimum score)\b",
    "enrolment": r"\b(?:ho\s+so\s+nhap\s+hoc|thu\s+tuc\s+nhap\s+hoc|minh\s+chung|studenthub|enrol[l]?ment|(?<!sinh vien moi )(?<!sinh vien )nhap hoc)\b",
    "applications": r"\b(?:cong nop ho so|nop ho so|application portal|dang ky xet tuyen truoc|han dang ky|ma truong|ma co so|le phi xet tuyen)\b",
    "programmes": r"\b(?:nganh nao|cac nganh|danh sach nganh|chi tieu|so luong tuyen sinh|dao tao nhung nganh|programmes?|majors?|quotas?)\b",
    "methods": r"\b(?:phuong thuc|to hop|dieu kien xet tuyen|xet tuyen bang cach nao|dung chung|admissions methods)\b",
}
_TOPIC_QUERY = {
    "tuition": "Học phí", "scholarships": "Học bổng", "contact": "Liên hệ",
    "cutoff": "Điểm chuẩn", "entry_threshold": "Ngưỡng đầu vào",
    "enrolment": "Nhập học", "applications": "Đăng ký",
    "programmes": "Danh sách ngành", "methods": "Phương thức xét tuyển",
    "hsa_exam": "Kỳ thi HSA",
}
_METHOD = re.compile(
    r"\b(?:SAT|HSA|TSA|THPT|V-SAT|IELTS|TOEFL|xét tuyển thẳng|ưu tiên xét tuyển|đánh giá năng lực)\b", re.I
)
_SHORTHAND_REPLACEMENTS = (
    (re.compile(r"\bcntt\b", re.I), "Công nghệ thông tin"),
    (re.compile(r"\bkhmt\b", re.I), "Khoa học máy tính"),
    (re.compile(r"\bktmt\b", re.I), "Kỹ thuật máy tính"),
    (re.compile(r"\bkhdl\b", re.I), "Khoa học dữ liệu"),
    (re.compile(r"\bhttt\b", re.I), "Hệ thống thông tin"),
    (re.compile(r"\bttnt\b", re.I), "Trí tuệ nhân tạo"),
    # Expand only uppercase AI or AI immediately following domain context cues; never Vietnamese pronoun "Ai" ("who?").
    (re.compile(r"(?<!\w)AI(?!\w)"), "Trí tuệ nhân tạo"),
    (re.compile(r"\b(ngành|môn|thế|còn|về|với|học phí|điểm)\s+ai\b", re.I), r"\1 Trí tuệ nhân tạo"),
    (re.compile(r"\bdtvt\b|\bđtvt\b", re.I), "Kỹ thuật điện tử viễn thông"),
    (re.compile(r"\b(?:bnhiu|bnh|bn)\b", re.I), "bao nhiêu"),
    (re.compile(r"\b(?:computer science)\b", re.I), "Khoa học máy tính"),
    (re.compile(r"\b(?:information technology)\b", re.I), "Công nghệ thông tin"),
    (re.compile(r"\b(?:artificial intelligence)\b", re.I), "Trí tuệ nhân tạo"),
    (re.compile(r"\b(?:data science)\b", re.I), "Khoa học dữ liệu"),
)
_KNOWN_PROGRAMMES = (
    ("công nghệ thông tin định hướng thị trường nhật bản", "CNTT định hướng thị trường Nhật Bản"),
    ("công nghệ thông tin", "Công nghệ thông tin"),
    ("khoa học máy tính", "Khoa học máy tính"),
    ("kỹ thuật máy tính", "Kỹ thuật máy tính"),
    ("trí tuệ nhân tạo", "Trí tuệ nhân tạo"),
    ("hệ thống thông tin", "Hệ thống thông tin"),
    ("mạng máy tính và truyền thông dữ liệu", "Mạng máy tính và truyền thông dữ liệu"),
    ("khoa học dữ liệu", "Khoa học dữ liệu"),
    ("kỹ thuật điện tử viễn thông", "Kỹ thuật điện tử viễn thông"),
    ("điện tử viễn thông", "Kỹ thuật điện tử viễn thông"),
    ("kỹ thuật điều khiển và tự động hóa", "Kỹ thuật điều khiển và tự động hóa"),
    ("tự động hóa", "Kỹ thuật điều khiển và tự động hóa"),
    ("kỹ thuật robot", "Kỹ thuật Robot"),
    ("cơ điện tử", "Kỹ thuật cơ điện tử"),
    ("kỹ thuật xây dựng", "Kỹ thuật xây dựng"),
    ("vật lý kỹ thuật", "Vật lý kỹ thuật"),
    ("cơ kỹ thuật", "Cơ kỹ thuật"),
    ("kỹ thuật năng lượng", "Kỹ thuật năng lượng"),
    ("kỹ thuật vật liệu", "Kỹ thuật vật liệu"),
    ("kỹ thuật không gian", "Kỹ thuật không gian"),
    ("công nghệ nông nghiệp", "Công nghệ nông nghiệp"),
    ("công nghệ sinh học", "Công nghệ sinh học"),
    ("thiết kế công nghiệp và đồ họa", "Thiết kế công nghiệp và đồ họa"),
)
_LEADING_GREETING = re.compile(
    r"^\s*(?:hello|hi|hey|alo|ch[aà]o|xin ch[aà]o|ad ơi|ad|bạn ơi|cho (?:mình|em|tôi) hỏi)(?:\s+(?:ad|bạn|admin|bot|ơi))?[\s,!.:;-]+",
    re.I,
)


def _fold(text):
    return " ".join(normalized_tokens(token)[-1] for token in tokenize(text))


def normalize_student_query(question: str) -> str:
    """Strip conversational greeting wrappers and expand common UET shorthand for retrieval."""
    cleaned = _LEADING_GREETING.sub("", question.strip()) or question.strip()
    for pattern, replacement in _SHORTHAND_REPLACEMENTS:
        cleaned = pattern.sub(replacement, cleaned)
    return cleaned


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


def _programme_subject(question, items=None):
    codes = re.findall(r"\bCN\d+\b", question, re.I)
    if codes:
        return " ".join(dict.fromkeys(code.upper() for code in codes))
    expanded = normalize_student_query(question)
    # Keep only the named programme, never earlier factual prose or amounts.
    match = re.search(
        r"\bngành\s+(?!(?:đó|này|ấy|nào|gì)\b)([^?.!;\n]+)", expanded, re.I
    )
    if match:
        name = re.split(r"\b(?:năm|theo|bằng|có|là|được|thì|với|đạt|lấy|một)\b|[,/:]", match[1], maxsplit=1, flags=re.I)[0].strip()
        if name:
            return "ngành " + name
    folded = _fold(expanded)
    for key, label in _KNOWN_PROGRAMMES:
        if re.search(rf"\b{re.escape(_fold(key))}\b", folded):
            return "ngành " + label
    if items is not None or len(folded.split()) >= 2:
        fuzzy = fuzzy_find_programme(expanded, extract_corpus_programmes(items))
        if fuzzy:
            return fuzzy
    return ""


def _needs_programme(question, topic, subject):
    return (topic == "cutoff" and not subject
            and not re.search(r"\b(?:cac nganh|tat ca|danh sach|toan bo)\b", _fold(question)))


def _detected_topics(question):
    expanded = normalize_student_query(question)
    folded = _fold(expanded)
    topics = {
        topic for topic, pattern in _TOPICS.items() if re.search(pattern, folded)
    }
    if "enrolment" in topics:
        topics.discard("methods")
    if "entry_threshold" in topics:
        topics.discard("methods")
        if re.search(r"\b(?:co phai|khac|phan biet)\b.{0,24}\b(?:diem chuan|diem trung tuyen)\b", folded):
            topics.discard("cutoff")
        if re.search(r"\bnguong\b", folded):
            topics.discard("cutoff")
    if "tuition" in topics and re.search(r"\bhoc phi\b", folded):
        topics.discard("cutoff")
    if "cutoff" in topics and re.search(r"\bdiem\s+(?:ielts|toefl|hsa|sat|tsa)\b", folded) and not re.search(
        r"\b(?:diem chuan|diem trung tuyen|lay\s+(?:bao\s+nhieu|bn|may)\s+diem|co\s+chac\s+(?:do|dau))\b", folded
    ):
        topics.discard("cutoff")
    if topics == {"methods", "programmes"} and re.search(r"\bto hop [a-z]\d{2}\b", folded):
        topics.discard("programmes")
    if "programmes" in topics and _METHOD.search(expanded) and re.search(r"\b(?:xet tuyen|phuong thuc)\b", folded):
        topics.discard("programmes")
    if not topics and re.search(r"\b(?:ielts|toefl)\b", folded) and re.search(
        r"\b(?:quy doi|cong diem|diem cong|conversion|bonus|dung chung)\b", folded
    ):
        topics.add("methods")
    if "applications" in topics and _METHOD.search(expanded) and not re.search(
        r"\b(?:cong nop ho so|dia chi dang ky|application portal|ma truong|ma co so|le phi)\b", folded
    ):
        topics.discard("applications")
        if not topics:
            topics.add("methods")
    if re.search(r"\bhsa\b", folded) and re.search(
        r"\b(?:lich thi|ky thi|bai thi|dinh huong|du kien|to chuc|exam|schedule|outlook)\b", folded
    ) and not re.search(r"\b(?:minh chung|xet tuyen|phuong thuc|dung chung|quy doi|cong diem)\b", folded):
        topics.add("hsa_exam")
    if not topics and len(folded.split()) >= 5 and not re.match(
        r"^\s*(?:the(?:\s+con)?|con|vay(?:\s+con)?|how\s+about|what\s+about)\b", folded
    ):
        # Semantic fallback for typos ("dime chuan") and novel paraphrases ("ho tro tai chinh")
        has_prog = bool(_programme_subject(expanded))
        has_yr = bool(re.search(rf"\b{_YEAR}\b", folded))
        sem = classify_semantic_intent(expanded, has_programme=has_prog, has_year=has_yr)
        if sem["kind"] == "admissions" and sem["intent"]:
            topic_scores = {k: sem["scores"][k] for k in (
                "cutoff", "entry_threshold", "tuition", "scholarships",
                "programmes", "methods", "enrolment", "applications", "contact", "hsa_exam",
            )}
            ordered = sorted(topic_scores.items(), key=lambda kv: -kv[1])
            best_t, best_s = ordered[0]
            second_s = ordered[1][1]
            if best_s >= 0.16 and (best_s - second_s >= 0.03 or best_s >= 0.24):
                topics.add(best_t)
    return topics


def _scope(question, selected_year):
    topics = _detected_topics(question)
    years = _requested_years(question)
    if len(years) > 1:
        return None, None
    # Topic hints narrow known requests; an unfamiliar paraphrase must still
    # reach the authorized corpus. Multiple topics can also be retrieved together.
    return next(iter(years), selected_year), next(iter(topics)) if len(topics) == 1 else None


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


def resolve_uet_question(question, history=None, *, selected_year=None, items=None):
    # Slice before recursion, so an arbitrarily long follow-up chain cannot
    # recover a third user's slots. Assistant output supplies no referents.
    users = [text for role, text in validate_history(history) if role == "user"][-2:]
    return resolve_user_referents(question, users, selected_year=selected_year, items=items)


def resolve_user_referents(question, users, *, selected_year=None, items=None):
    """Resolve missing year/programme/method from at most two prior users."""
    users = users[-2:]
    folded = " ".join(normalized_tokens(token)[-1] for token in tokenize(question))
    year, topic = _scope(question, selected_year)
    explicit_year = bool(_requested_years(question))
    current_subject = _programme_subject(question, items=items)
    local_subject = bool(current_subject)
    subject_deixis = bool(re.search(r"\bnganh (?:do|nay|ay)\b", folded)) and not local_subject
    period_deixis = bool(re.search(r"\b(?:nam|mua) (?:do|nay|ay)\b", folded)) and not explicit_year
    discourse_deixis = bool(re.search(r"(?:(?<!\bthoi\s)\bdiem do\b|\b(?:quy dinh do|nhu (?:tren|vay)|thi sao)\b)", folded))
    leading_continuation = bool(re.match(r"^\s*(?:the(?:\s+con)?|con|vay(?:\s+con)?|how\s+about|what\s+about)\b", folded))
    current_is_scoped = explicit_year and (topic is not None or local_subject)
    contextual = subject_deixis or period_deixis or discourse_deixis or (
        leading_continuation and not current_is_scoped)
    if year is None and len(_requested_years(question)) > 1:
        return question, year, topic, True
    short_clarification = False
    if not contextual and users and len(folded.split()) <= 5 and topic is None and (
        (local_subject and not explicit_year) or (explicit_year and not local_subject)
    ):
        prev_anchor, _, prev_topic, prev_ambiguous = resolve_user_referents(
            users[-1], users[:-1], selected_year=selected_year, items=items)
        if prev_ambiguous or (
            prev_topic in {"cutoff", "tuition", "entry_threshold"}
            and not _programme_subject(prev_anchor, items=items)
            and local_subject
        ):
            short_clarification = True
    if not contextual and not short_clarification:
        return question, year, topic, _needs_programme(question, topic, current_subject)
    if not users:
        if (not (subject_deixis or period_deixis or discourse_deixis)
                and local_subject and
                (topic is not None or year is not None or selected_year is not None)):
            return question, year, topic, False
        return question, year, topic, True
    anchor, anchor_year, anchor_topic, ambiguous = resolve_user_referents(users[-1], users[:-1], items=items)
    if ambiguous and not local_subject:
        return question, year, topic, True
    anchor_subject = _programme_subject(anchor, items=items)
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


def collect_uet_evidence(question, bm25, dense, *, selected_year=None, history=None, resolved=None):
    items = bm25.items if bm25 is not None else (dense.items if dense is not None else None)
    query, year, topic, clarify = (
        resolved if resolved is not None
        else resolve_uet_question(question, history, selected_year=selected_year, items=items)
    )
    if clarify:
        return {"status": "clarification", "year": year, "topic": topic, "evidence": []}
    search_query = normalize_student_query(query)
    subject = _programme_subject(query, items=items)
    broad_programmes = (
        topic == "programmes"
        and not subject
        and not re.search(r"\bCN\d+\b", query, re.I)
        and not _METHOD.search(query)
    )
    if broad_programmes:
        evidence = retrieve_uet(search_query, bm25, dense, year=year, topic=topic, top_k=24)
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
        topics = _detected_topics(query)
        retrieval_query = (
            f"{_TOPIC_QUERY[topic]} {search_query}"
            if topic in _TOPIC_QUERY and _fold(_TOPIC_QUERY[topic]) not in _fold(search_query)
            else search_query
        )
        evidence = retrieve_uet(retrieval_query, bm25, dense, year=year, topic=topic)
        extra_topics = list(sorted(topics)) if len(topics) >= 2 else []
        folded = _fold(search_query)
        if not extra_topics and re.search(r"\b(?:chac(?: chan)?|cam ket|co\s+(?:do|dau))\b", folded) and subject:
            extra_topics = ["cutoff", "entry_threshold", "methods"]
        if extra_topics or (topic == "methods" and _METHOD.search(search_query) and re.search(r"\b(?:phuong thuc|cach nao)\b", folded)):
            pools = [evidence]
            target_year = evidence[0]["metadata"]["admission_year"] if evidence else year
            for sub_topic in extra_topics[:3]:
                sub_ids = {
                    item["chunk_id"] for item in bm25.items
                    if item["metadata"].get("status") == "official"
                    and item["metadata"].get("topic") == sub_topic
                    and (target_year is None or item["metadata"].get("admission_year") == target_year)
                }
                if sub_ids:
                    sub_q = " ".join(filter(None, [subject, _TOPIC_QUERY.get(sub_topic, ""), search_query]))
                    by_chunk = {item["chunk_id"]: item for item in bm25.items}
                    hits = [by_chunk[cid] for cid, _ in bm25.search(sub_q, 4, eligible_ids=sub_ids) if cid in by_chunk]
                    if hits:
                        pools.append(hits)
            if topic == "methods" and _METHOD.search(search_query):
                pools.append(retrieve_uet("2.2. Phương thức tuyển sinh THPT HSA SAT IELTS cộng điểm", bm25, dense, year=year, topic="methods", top_k=4))
            merged, seen = [], set()
            max_len = max((len(pool) for pool in pools), default=0)
            for idx in range(max_len):
                for pool in pools:
                    if idx < len(pool):
                        item = pool[idx]
                        if item["chunk_id"] not in seen:
                            seen.add(item["chunk_id"])
                            merged.append(item)
            evidence = merged[:12]
    return {
        "status": "evidence_ready" if evidence else "insufficient_evidence",
        "year": evidence[0]["metadata"]["admission_year"] if evidence else year,
        "topic": topic,
        "evidence": evidence,
    }
