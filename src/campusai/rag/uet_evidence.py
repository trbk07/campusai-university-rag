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
    "tuition": r"\b(?:hoc ph[iy]|tuition|tuition fees?|cost)\b",
    "scholarships": r"\b(?:hoc bong|scholarships?)\b",
    "contact": r"\b(?:lien he|so dien thoai|sdt|hotline|email|e mail|tu van|dia chi(?!(?:\s+web|\s+website|\s+dang\s+ky|\s+nop\s+truc\s+tuyen|\s+truy\s+cap)\b)|contacts?|phone)\b",
    "cutoff": r"\b(?:diem chuan|diem trung tuyen|tieu chi phu|tie[- ]break(?:er)?|lay\s+(?:bao\s+nhieu|bn|bnh|may)\s+diem|(?:bao\s+nhieu|bn|bnh|may)\s+diem|diem\s+(?:dau\s+vao|thi|xet)|cutoffs?|admission scores?)\b",
    "entry_threshold": r"\b(?:nguong(?: dau vao| bao dam)?|diem san|entry threshold|minimum score)\b",
    "enrolment": r"\b(?:ho\s+so\s+nhap\s+hoc|thu\s+tuc\s+nhap\s+hoc|xac\s+nhan\s+nhap\s+hoc|minh\s+chung|studenthub|enrol[l]?ment|giay\s+khai\s+sinh|ban\s+chinh|ban\s+sao(?:\s+y)?|giay\s+bao\s+trung\s+tuyen|giay\s+kham\s+suc\s+khoe|nghia\s+vu\s+quan\s+su|(?<!sinh vien moi )(?<!sinh vien )nhap hoc)\b",
    "applications": r"\b(?:cong nop ho so|nop ho so|application portal|dang ky xet tuyen|han dang ky|le phi xet tuyen|(?:toi da|may|bao nhieu)\s+nguyen vong|dia chi\s+(?:web|dang ky|nop truc tuyen))\b",
    "programmes": r"\b(?:nganh nao|cac nganh|danh sach nganh|chi tieu|so luong tuyen sinh|dao tao nhung nganh|co\s+(?:mo\s+|tuyen(?:\s+sinh)?\s+)?(?:dao\s+tao\s+)?(?:nganh|chuong\s+trinh)|programmes?|majors?|quotas?)\b",
    "methods": r"\b(?:(?<!cung\s)phuong thuc|to hop|dieu kien xet tuyen|xet tuyen bang cach nao|dung chung|nguon\s+(?:tuyen|xet\s+tuyen)|admissions methods)\b",
    "dormitory": r"\b(?:ky tuc xa|ktx|noi tru|phong o|dormitory|dorm)\b",
    "student_life": r"\b(?:diem ren luyen|drl|chuyen nganh|song bang|bang kep|hai chuong trinh|thu vien|thuc tap|trao doi sinh vien|quy che dao tao|chuan dau ra)\b",
}
_TOPIC_QUERY = {
    "tuition": "Học phí", "scholarships": "Học bổng", "contact": "Liên hệ",
    "cutoff": "Điểm chuẩn", "entry_threshold": "Ngưỡng đầu vào",
    "enrolment": "Nhập học", "applications": "Đăng ký",
    "programmes": "Danh sách ngành", "methods": "Phương thức xét tuyển",
    "hsa_exam": "Kỳ thi HSA",
    "dormitory": "Ký túc xá", "student_life": "Đời sống sinh viên và quy chế",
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
    (re.compile(r"\bh[oọ]c\s+ph[yýỳỷỹỵ]\b", re.I), "học phí"),
    (re.compile(r"\bdime\s+chuan\b", re.I), "điểm chuẩn"),
    (re.compile(r"\bchi\s+teiu\b", re.I), "chỉ tiêu"),
    (re.compile(r"\b(?:bnhiu|bnh|bn)\b", re.I), "bao nhiêu"),
    (re.compile(r"\b(?:computer science)\b", re.I), "Khoa học máy tính"),
    (re.compile(r"\b(?:computer engineering)\b", re.I), "Kỹ thuật máy tính"),
    (re.compile(r"\b(?:information technology)\b", re.I), "Công nghệ thông tin"),
    (re.compile(r"\b(?:artificial intelligence)\b", re.I), "Trí tuệ nhân tạo"),
    (re.compile(r"\b(?:data science)\b", re.I), "Khoa học dữ liệu"),
    (re.compile(r"\b(?:aerospace engineering|space engineering)\b", re.I), "Kỹ thuật không gian"),
    (re.compile(r"\b(?:information systems)\b", re.I), "Hệ thống thông tin"),
    (re.compile(r"\b(?:robotics engineering|robotics)\b", re.I), "Kỹ thuật Robot"),
    (re.compile(r"\b(?:mechatronics engineering|mechatronics)\b", re.I), "Kỹ thuật cơ điện tử"),
    (re.compile(r"\b(?:control and automation)\b", re.I), "Kỹ thuật điều khiển và tự động hóa"),
    (re.compile(r"\b(?:electronics and telecommunications)\b", re.I), "Kỹ thuật điện tử viễn thông"),
    (re.compile(r"\b(?:biotechnology)\b", re.I), "Công nghệ sinh học"),
    (re.compile(r"\b(?:agricultural technology)\b", re.I), "Công nghệ nông nghiệp"),
    (re.compile(r"\b(?:engineering physics)\b", re.I), "Vật lý kỹ thuật"),
    (re.compile(r"\b(?:engineering mechanics)\b", re.I), "Cơ kỹ thuật"),
    (re.compile(r"\b(?:civil engineering)\b", re.I), "Kỹ thuật xây dựng"),
    (re.compile(r"\b(?:energy engineering)\b", re.I), "Kỹ thuật năng lượng"),
    (re.compile(r"\b(?:materials engineering)\b", re.I), "Kỹ thuật vật liệu"),
    (re.compile(r"\b(?:computer networks)\b", re.I), "Mạng máy tính và truyền thông dữ liệu"),
    (re.compile(r"\b(?:industrial design)\b", re.I), "Thiết kế công nghiệp và đồ họa"),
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
_CORRECTION_CUE = re.compile(
    r"\b(?:lon|nham|nham\s+mat|sua\s+lai|y\s+(?:em|minh|toi)\s+la|"
    r"(?<!quy\s)doi\s+sang(?!\s+(?:[a-z]\d{2}|thang\s+(?:diem\s+)?\d+)\b)|"
    r"chuyen\s+sang|thay\s+bang|(?:khong|ko)\s+phai\s+cn\d+)\b"
)
_MULTI_YEAR_ANAPHORA = re.compile(
    r"\b(?:van\s+(?:hai|2|ba|3|may|nhung)\s+nam\s+(?:do|nay|ay|tren|vua\s+(?:noi|roi|hoi|nhac|ke))|"
    r"(?:ca\s+|dung\s+)?(?:hai|2|ba|3)\s+nam\s+(?:do|nay|ay|tren|vua\s+(?:noi|roi|hoi|nhac|ke))|"
    r"nhung\s+nam\s+(?:do|vua\s+(?:noi|roi|hoi|nhac|ke)))\b"
)
_PREV_YEAR_DEIXIS = re.compile(
    r"\b(?:nam\s+(?:ngoai|truoc)|last\s+year|previous\s+year)\b"
)
_UNBOUNDED_MULTI_YEAR_CUE = re.compile(
    r"\b(?:cac\s+nam\s+(?:gan\s+day|vua\s+qua|truoc(?:\s+day)?)|"
    r"nhung\s+nam\s+(?:gan\s+day|vua\s+qua|truoc)|"
    r"may\s+nam\s+(?:gan\s+day|nay)|"
    r"qua\s+cac\s+nam|nhieu\s+nam(?:\s+gan\s+day)?|"
    r"(?:theo\s+)?tung\s+nam|bien\s+dong\s+(?:qua\s+)?(?:cac\s+)?nam|"
    r"xu\s+huong(?:\s+(?:diem\s+chuan|tuyen\s+sinh))?|"
    r"recent\s+years|over\s+the\s+(?:last\s+|past\s+)?(?:few\s+)?years|multi\s*year)\b"
)
_LATEST_YEAR_CUE = re.compile(
    r"\b(?:moi\s+nhat|hien\s+hanh|gan\s+nhat|latest|most\s+recent)\b"
)
_BOUNDED_YEAR_RANGE = re.compile(
    rf"\b(?:tu(?:\s+nam)?|from|giai\s+doan)\s+({_YEAR})\s*(?:den(?:\s+het)?|toi|cho\s+(?:den|toi)|[-–—/]|to|until|through)\s*(?:nam\s+)?({_YEAR})\b"
)
_OPEN_END_YEAR_RANGE = re.compile(
    rf"\b(?:tu(?:\s+nam)?|from)\s+({_YEAR})\s*(?:den\s+nay|toi\s+nay|tro\s+lai\s+day|to\s+(?:now|present|date))\b"
)
_LABEL_TO_CODE = {
    "công nghệ thông tin": "CN1",
    "cntt định hướng thị trường nhật bản": "CN1",
    "kỹ thuật máy tính": "CN2",
    "vật lý kỹ thuật": "CN3",
    "cơ kỹ thuật": "CN4",
    "kỹ thuật xây dựng": "CN5",
    "kỹ thuật cơ điện tử": "CN6",
    "kỹ thuật không gian": "CN7",
    "khoa học máy tính": "CN8",
    "kỹ thuật điện tử viễn thông": "CN9",
    "công nghệ nông nghiệp": "CN10",
    "kỹ thuật điều khiển và tự động hóa": "CN11",
    "trí tuệ nhân tạo": "CN12",
    "kỹ thuật năng lượng": "CN13",
    "hệ thống thông tin": "CN14",
    "mạng máy tính và truyền thông dữ liệu": "CN15",
    "công nghệ sinh học": "CN21",
    "kỹ thuật robot": "CN17",
    "thiết kế công nghiệp và đồ họa": "CN18",
    "kỹ thuật vật liệu": "CN19",
    "khoa học dữ liệu": "CN20",
}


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
    labelled = bool(re.search(r"\b(?:nam(?: hoc)?|nien khoa|khoa|academic year)\s*$", prefix))
    # A slash is the conventional compact academic-year label. A comparison
    # cue without a label instead denotes two years and must stay ambiguous.
    slash = "/" in match[0] and not re.search(r"\b(?:so sanh|doi chieu|compare)\b", prefix)
    return labelled or slash


def normalize_academic_year_ranges(question):
    """Normalize only a labelled/conventional single academic period."""
    return _ACADEMIC_YEAR.sub(
        lambda match: match[1] if _is_academic_period(question, match) else match[0], question
    )


_NEGATED_ENTITY_SPAN_RE = re.compile(
    r"(?:^|,\s*|\s+)(?:kh[oô]ng\s+ph[aả]i|(?:ko|k)\s+ph[aả]i|kh[oô]ng\s+h[oỏ]i|tr[uừ]\s+ng[aà]nh|not)\s+"
    r"[^,;.!?]+?(?=(?:\s+(?:kh[oô]ng|ko|nh[eé]|nha|v[aậ]y|ch[uứ]|m[aà]|hay|v[aà])\b|[,;.!?]|$))",
    re.I,
)


def _strip_negated_entity_spans(text: str) -> str:
    """Remove explicitly negated entity clauses ('không phải Công nghệ sinh học') before programme extraction."""
    return _NEGATED_ENTITY_SPAN_RE.sub(" ", str(text or "")).strip()


def _extract_programmes(question, items=None):
    """Extract all distinct programmes mentioned in question in order, resolved against corpus."""
    question = _strip_negated_entity_spans(question)
    corpus_pairs = extract_corpus_programmes(items)
    name_to_code = {_fold(label): code.upper() for code, label in corpus_pairs}
    code_to_name = {code.upper(): label for code, label in corpus_pairs}
    for label_key, fallback_code in _LABEL_TO_CODE.items():
        name_to_code.setdefault(_fold(label_key), fallback_code)

    found = []
    seen_codes = set()
    seen_names = set()

    for code in re.findall(r"\bCN\d+\b", question, re.I):
        up = code.upper()
        if up not in seen_codes:
            seen_codes.add(up)
            found.append((up, code_to_name.get(up, up)))
    if re.search(r"\bIT\b", question) and "CN1" not in seen_codes:
        seen_codes.add("CN1")
        found.append(("CN1", code_to_name.get("CN1", "Công nghệ thông tin")))

    expanded = normalize_student_query(question)
    folded = _fold(expanded)
    candidates = []
    for key, label in _KNOWN_PROGRAMMES:
        fk = _fold(key)
        for m in re.finditer(rf"\b{re.escape(fk)}\b", folded):
            candidates.append((m.start(), m.end(), name_to_code.get(_fold(label), name_to_code.get(fk, "")), label))
    # Prefer longest non-overlapping spans at each start position
    candidates.sort(key=lambda c: (c[0], -(c[1] - c[0])))
    used_spans = []
    for start, end, code, label in candidates:
        if any(not (end <= us or start >= ue) for us, ue in used_spans):
            continue
        used_spans.append((start, end))
        fl = _fold(label)
        if code and code not in seen_codes:
            seen_codes.add(code)
            seen_names.add(fl)
            found.append((code, label))
        elif not code and fl not in seen_names:
            seen_names.add(fl)
            found.append(("", label))

    if not found and (items is not None or len(folded.split()) >= 2):
        fuzzy = fuzzy_find_programme(expanded, corpus_pairs)
        if fuzzy:
            clean = re.sub(r"^ngành\s+", "", fuzzy, flags=re.I)
            found.append((name_to_code.get(_fold(clean), ""), clean))
    return found


def _programme_subject(question, items=None):
    question = _strip_negated_entity_spans(question)
    codes = re.findall(r"\bCN\d+\b", question, re.I)
    if codes:
        return " ".join(dict.fromkeys(code.upper() for code in codes))
    progs = _extract_programmes(question, items=items)
    if len(progs) == 1:
        return "ngành " + progs[0][1]
    if len(progs) > 1:
        coded = [c for c, _ in progs if c]
        if len(coded) == len(progs):
            return " ".join(coded)
        return "ngành " + ", ".join(lbl for _, lbl in progs)
    expanded = normalize_student_query(question)
    # Keep only the named programme, never earlier factual prose or amounts.
    match = re.search(
        r"\bng[àa]nh\s+(?!(?:đó|do|này|nay|ấy|ay|nào|nao|gì|gi|vừa\s+nãy|vua\s+nay|ban\s+nãy|ban\s+nay|lúc\s+nãy|luc\s+nay|vừa\s+rồi|vua\s+roi|trên|tren|kia|"
        r"đào\s+tạo|dao\s+tao|học|hoc|tuyển\s+sinh|tuyen\s+sinh|mới|moi|khác|khac|đại\s+học|dai\s+hoc|chính\s+quy|chinh\s+quy|phù\s+hợp|phu\s+hop|kèm|kem|và|va)\b)([^?.!;\n]+)",
        expanded,
        re.I,
    )
    if match:
        name = re.split(r"\b(?:năm|theo|bằng|có|là|được|thì|với|đạt|lấy|một|tại|ở)\b|[,/:]", match[1], maxsplit=1, flags=re.I)[0].strip()
        folded_name = _fold(name)
        if name and len(name.split()) <= 5 and not re.search(r"\b(?:truong|dai\s+hoc|he\s+dai\s+hoc|uet|vnu|dhcn|dhqghn|cong\s+nghe\b(?!\s+(?:thong\s+tin|nong\s+nghiep|sinh\s+hoc|vat\s+lieu|hang\s+khong)))\b", folded_name):
            return "ngành " + name
    return ""


def _needs_programme(question, topic, subject):
    if topic == "cutoff" and not subject:
        folded = _fold(question)
        if re.search(
            r"\b(?:\d{2}(?:[.,]\d{1,2})?\s*diem|(?:muc\s+diem|diem(?:\s+(?:tam|khoang|dat))?)\s+\d{2}(?:[.,]\d{1,2})?)\b",
            folded,
        ) and re.search(
            r"\b(?:cua|co\s+hoi|trung\s+tuyen|vao\s+(?:duoc|dc|uet)|do\b|dau\b|ngam|chon|phu\s+hop)\b",
            folded,
        ):
            return False
        return not re.search(r"\b(?:cac nganh|tat ca|danh sach|toan bo)\b", folded)
    return False


def asks_institution_code(folded: str) -> bool:
    """Identify an institution-level identifier request in normalized text."""
    if re.search(
        r"\b(?:(?:ma|k[yi] hieu) (?:cua )?(?:truong|co so|uet|dhcn)|school code|institution code)\b",
        folded,
    ):
        return True
    return all(re.search(pattern, folded) for pattern in (
        r"\b(?:uet|dhcn|truong)\b",
        r"\b(?:nguyen vong|dang ky xet tuyen)\b",
        r"\b(?:ma|k[yi] hieu) (?:nao|gi)\b",
    )) and not re.search(r"\b(?:nganh|chuong trinh|to hop|cn\d+)\b", folded)


_THRESHOLD_LABEL = r"(?:diem san|nguong(?: (?:dau vao|nop(?: ho so)?|bao dam chat luong dau vao))?)"
_CUTOFF_LABEL = r"(?:diem chuan|diem trung tuyen)"
_DISTINCT_SCORE_METRICS = re.compile(
    rf"\b(?:{_THRESHOLD_LABEL}\b[^?.!]{{0,50}}?\b(?:va|voi|khac|so voi)\s+{_CUTOFF_LABEL}|"
    rf"{_CUTOFF_LABEL}\b[^?.!]{{0,50}}?\b(?:va|voi|khac|so voi)\s+{_THRESHOLD_LABEL})\b"
)


def _detected_topics(question):
    expanded = normalize_student_query(question)
    folded = _fold(expanded)
    topics = {
        topic for topic, pattern in _TOPICS.items() if re.search(pattern, folded)
    }
    institution_code = asks_institution_code(folded)
    if institution_code:
        topics.add("applications")
    if "tuition" in topics and "enrolment" in topics:
        # A date modifier on a fee question does not ask for enrolment procedures.
        without_fee_period = re.sub(r"\b(?:dot|mua|luc)\s+nhap\s+hoc\b", "", folded)
        if not re.search(_TOPICS["enrolment"], without_fee_period):
            topics.discard("enrolment")
    if "enrolment" in topics:
        topics.discard("methods")
        if re.search(r"\b(?:nop(?:\s+truc\s+tuyen)?\s+(?:o|qua|tai)\s+dau|dia chi dang ky)\b", folded):
            topics.add("applications")
    if "entry_threshold" in topics:
        if not (re.search(r"\bhsa\b", folded) and re.search(r"\b(?:quy\s+doi|bang\s+tra|a00)\b", folded)):
            topics.discard("methods")
        if not _DISTINCT_SCORE_METRICS.search(folded) and (
            re.search(r"\b(?:co phai|khac|phan biet)\b.{0,24}\b(?:diem chuan|diem trung tuyen)\b", folded)
            or re.search(r"\bnguong\b", folded)
        ):
            topics.discard("cutoff")
    if "tuition" in topics and re.search(r"\bhoc phi\b", folded) and not re.search(
        r"\b(?:diem chuan|diem trung tuyen|diem dau vao|tieu chi phu|tie[- ]break(?:er)?)\b", folded
    ):
        topics.discard("cutoff")
    if "cutoff" in topics and re.search(r"\bdiem\s+(?:ielts|toefl|hsa|sat|tsa)\b", folded) and not re.search(
        r"\b(?:diem chuan|diem trung tuyen|lay\s+(?:bao\s+nhieu|bn|may)\s+diem|co\s+chac\s+(?:do|dau))\b", folded
    ):
        topics.discard("cutoff")
    if topics == {"methods", "programmes"} and re.search(r"\bto hop [a-z]\d{2}\b", folded):
        topics.discard("programmes")
    if "programmes" in topics and _METHOD.search(expanded) and re.search(r"\b(?:xet tuyen|phuong thuc)\b", folded):
        topics.discard("programmes")
    if re.search(r"\b\d{2}(?:[.,]\d{1,2})?\s*diem\b", folded) and re.search(
        r"\b(?:cua|co\s+hoi|vao\s+(?:duoc|dc|uet)|trung\s+tuyen|phu\s+hop|ngam|chon)\b", folded
    ) and not re.search(r"\bchi\s+tieu\b", folded):
        topics.add("cutoff")
        topics.discard("programmes")
    if re.search(r"\b(?:ielts|toefl|hsa|sat)\b", folded) and re.search(
        r"\b(?:quy doi|bang tra|a00|cong diem|diem cong|conversion|bonus|dung chung)\b", folded
    ):
        topics.add("methods")
        if re.search(r"\bhsa\b", folded) and re.search(r"\b(?:quy doi|bang tra|a00)\b", folded) and not re.search(r"\b(?:nguong\s+dau\s+vao\s+la|diem\s+san\s+la|phan\s+biet)\b", folded):
            topics.discard("entry_threshold")
    if "applications" in topics and _METHOD.search(expanded) and not institution_code and not re.search(
        r"\b(?:cong nop ho so|dia chi dang ky|application portal|le phi)\b", folded
    ):
        topics.discard("applications")
        if not topics:
            topics.add("methods")
    if re.search(r"\bhsa\b", folded) and re.search(
        r"\b(?:lich thi|ky thi|bai thi|dinh huong|du kien|to chuc|exam|schedule|outlook)\b", folded
    ) and (
        "cutoff" in topics
        or not re.search(r"\b(?:minh chung|xet tuyen|phuong thuc|dung chung|quy doi|cong diem)\b", folded)
    ):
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


def _available_official_years(items=None) -> list[int]:
    """Return sorted descending official admission years present in corpus items."""
    if not items:
        return [2026]
    official = sorted(
        {
            int(item["metadata"]["admission_year"])
            for item in items
            if item.get("metadata", {}).get("admission_year")
            and item.get("metadata", {}).get("status", "official") == "official"
        },
        reverse=True,
    )
    if official:
        return official
    any_years = sorted(
        {
            int(item["metadata"]["admission_year"])
            for item in items
            if item.get("metadata", {}).get("admission_year")
        },
        reverse=True,
    )
    return any_years or [2026]


def latest_official_year(items=None) -> int:
    """Return the latest official admission year present in corpus items (no hardcoding)."""
    return _available_official_years(items)[0]


def _strip_excluded_years(question: str) -> str:
    excluded_spans = []
    for match in _ACADEMIC_YEAR.finditer(question):
        folded_prefix = " ".join(normalized_tokens(token)[-1] for token in tokenize(question[:match.start()]))
        if _YEAR_EXCLUSION.search(folded_prefix[-80:]):
            excluded_spans.append(match.span())
    for match in re.finditer(rf"\b{_YEAR}\b", question):
        if any(s <= match.start() and match.end() <= e for s, e in excluded_spans):
            continue
        folded_prefix = " ".join(normalized_tokens(token)[-1] for token in tokenize(question[:match.start()]))
        if _YEAR_EXCLUSION.search(folded_prefix[-80:]):
            excluded_spans.append(match.span())
    cleaned = question
    for start, end in sorted(set(excluded_spans), reverse=True):
        cleaned = cleaned[:start] + " " + cleaned[end:]
    return normalize_academic_year_ranges(cleaned)


def _detect_explicit_year_range(question: str, *, items=None) -> tuple[list[int], bool]:
    """Return (expanded_years, is_range_expression) for explicit bounded/open year ranges."""
    normalized = _strip_excluded_years(question)
    folded = _fold(normalized)
    expanded: list[int] = []
    is_range = False
    for m in _BOUNDED_YEAR_RANGE.finditer(folded):
        y0, y1 = int(m[1]), int(m[2])
        if y0 <= y1 and (y1 - y0) <= 10:
            is_range = True
            for yr in range(y0, y1 + 1):
                if yr not in expanded:
                    expanded.append(yr)
    for m in _OPEN_END_YEAR_RANGE.finditer(folded):
        y0 = int(m[1])
        y1 = latest_official_year(items)
        if y0 <= y1 and (y1 - y0) <= 10:
            is_range = True
            for yr in range(y0, y1 + 1):
                if yr not in expanded:
                    expanded.append(yr)
    for m in _ACADEMIC_YEAR.finditer(normalized):
        prefix = _fold(normalized[:m.start()])
        if re.search(r"\b(?:nam hoc|nien khoa|academic year)\s*$", prefix):
            continue
        y0, y1 = int(m[1]), int(m[2])
        if 2 <= (y1 - y0) <= 10:
            is_range = True
            for yr in range(y0, y1 + 1):
                if yr not in expanded:
                    expanded.append(yr)
    return expanded, is_range


def _requested_years(question):
    """Return explicitly mentioned non-excluded admission years (preserving contract)."""
    return {int(value) for value in re.findall(rf"\b{_YEAR}\b", _strip_excluded_years(question))}


def requested_academic_period(question):
    periods = [
        (int(match[1]), int(match[2]))
        for match in _ACADEMIC_YEAR.finditer(question)
        if _is_academic_period(question, match)
    ]
    if len(periods) == 1:
        return periods[0]
    if periods:
        return None
    years = _requested_years(question)
    if len(years) != 1:
        return None
    year = next(iter(years))
    return next(((int(match[1]), int(match[2])) for match in _ACADEMIC_YEAR.finditer(question)
                 if int(match[1]) == year and _is_academic_period(question, match)), None)


def _extract_year_order(question: str, *, expand_ranges: bool = False, items=None) -> list[int]:
    """Extract requested years preserving first-seen order, optionally expanding explicit ranges."""
    normalized = _strip_excluded_years(question)
    seen, ordered = set(), []
    if expand_ranges:
        range_years, _ = _detect_explicit_year_range(question, items=items)
        for yr in range_years:
            if yr not in seen:
                seen.add(yr)
                ordered.append(yr)
    for val in re.findall(rf"\b{_YEAR}\b", normalized):
        yr = int(val)
        if yr not in seen:
            seen.add(yr)
            ordered.append(yr)
    return ordered


def _resolve_multi_years(question, users, *, items=None) -> list[int]:
    """Return multiple target years for named programmes, ranges, recent-years trends, multi-topic, or anaphoric continuation."""
    _, is_range = _detect_explicit_year_range(question, items=items)
    ordered = _extract_year_order(question, expand_ranges=True, items=items)
    if len(ordered) > 1:
        if _programme_subject(question, items=items) or len(_detected_topics(question)) >= 2:
            return ordered
        return []
    folded = _fold(question)
    if not ordered and _UNBOUNDED_MULTI_YEAR_CUE.search(folded):
        if _programme_subject(question, items=items) or _detected_topics(question):
            avail = _available_official_years(items)[:3]
            if len(avail) >= 2:
                return sorted(avail)
            latest = latest_official_year(items)
            return [latest - 2, latest - 1, latest]
    if not ordered and users and (_MULTI_YEAR_ANAPHORA.search(folded) or (
        _CORRECTION_CUE.search(folded) and bool(_programme_subject(question, items=items))
    )):
        for prev in reversed(users[-2:]):
            prev_multi = _resolve_multi_years(prev, [], items=items)
            if len(prev_multi) > 1:
                return prev_multi
    return []


def _infer_temporal_mode(question, multi_years, year, *, items=None) -> str:
    _, is_range = _detect_explicit_year_range(question, items=items)
    folded = _fold(question)
    if is_range and len(multi_years) > 1:
        return "year_range"
    if len(multi_years) > 1 or (not _extract_year_order(question, expand_ranges=False, items=items) and _UNBOUNDED_MULTI_YEAR_CUE.search(folded)):
        return "multi_year"
    if not _extract_year_order(question, expand_ranges=False, items=items) and _LATEST_YEAR_CUE.search(folded):
        return "latest_available"
    if year is not None:
        return "single_year"
    return "unspecified"


_SCORE_REVISION_START = re.compile(r"^(?:(?:a|em|minh|toi|t|the|vay)\s+)*(?:con|neu|sua|chinh|doi|tang|giam|cap nhat)\b")
_SCORE_VALUE = re.compile(r"(?<!\w)(?<!\d[.,])\d{2,3}(?:[.,]\d{1,2})?(?!\w|[.,]\d)")
_PREFERENCE_VALUE = re.compile(r"\b(?:nv|nguyện\s+vọng|nguyen\s+vong|ng\s+v[oọ]ng)\s*(?:(?:thứ|thu|số|so)\s+)?[:=]?\s*(\d{1,2})(?!\w|[.,]\d)", re.I)
_BONUS_VALUE = re.compile(r"\b(?:điểm\s+cộng|diem\s+cong|bonus\s+points?)\s*(?:(?:của|cua)\s+(?:em|mình|minh|tôi|toi)\s*)?(?:là\s+|la\s+|[:=]\s*)?(\d{1,2}(?:[.,]\d{1,2})?)(?!\d|[.,]\d)", re.I)
_SCORE_SCALE = re.compile(
    r"/\s*(?:30|150)\b|\b(?:tr[eê]n\s+(?:thang\s+)?|thang\s+)(?:(?:điểm|diem)\s+)?(?:30|150)\b",
    re.I,
)
_CUTOFF_SCOPE = re.compile(r"\b(?:diem (?:chuan|trung tuyen|xet)|tieu chi phu|cutoff)\b")
_UNCONVERTED_SCORE = re.compile(r"/\s*150\b|\b(?:(?:thang|tren)\s+(?:diem\s+)?150|diem\s+goc|chua\s+quy\s+doi)\b")
_SCORE_COMPARISON = re.compile(r"\b(?:so|khác(?:\s+gì)?|khac(?:\s+gi)?)\s+(?:với|voi)\b", re.I)
_SCORE_TOPICS = {"cutoff", "entry_threshold", "programmes"}


def candidate_bonus_field(question):
    """Capture a single explicitly labelled bonus, never infer it from the total."""
    matches = list(_BONUS_VALUE.finditer(question))
    return matches[0] if len(matches) == 1 else None


def candidate_preference_field(question):
    """Return one unambiguous, explicitly labelled preference rank."""
    matches = list(_PREFERENCE_VALUE.finditer(question))
    return matches[0] if len(matches) == 1 and int(matches[0].group(1)) > 0 else None


def _score_revision_values(question):
    return _SCORE_VALUE.findall(_SCORE_SCALE.sub("", _BONUS_VALUE.sub("", _PREFERENCE_VALUE.sub("", question))))


def _score_revision_turn(question, folded, preference, bonus):
    return bool(
        _SCORE_REVISION_START.search(folded)
        or _CUTOFF_SCOPE.search(folded)
        or (preference and re.match(r"^giu\b", folded))
        or (bonus and question.startswith(bonus.group(0)))
    )


def _score_programme_key(subject, items):
    if re.fullmatch(r"CN\d+", subject):
        return subject
    name = _fold(re.sub(r"^ngành\s+", "", subject, flags=re.I))
    codes = {code for code, label in extract_corpus_programmes(items) if _fold(label) == name and code}
    return next(iter(codes)) if len(codes) == 1 else name


def _unconverted_score(question, folded):
    return bool(_UNCONVERTED_SCORE.search(question) or _UNCONVERTED_SCORE.search(folded))


def resolve_admissions_score_revision(question, history, *, items=None):
    """Resolve an explicitly revised score from an identifiable recent score task."""
    if not history or _requested_years(question):
        return None
    current = _fold(question).strip()
    current_bonus = candidate_bonus_field(question)
    current_nv = candidate_preference_field(question)
    if not _score_revision_turn(question, current, current_nv, current_bonus):
        return None
    # An explicitly named score scale is separate from an amount followed by a unit.
    without_scale = re.split(r"[;!?\n]|\.(?!\d)", _SCORE_SCALE.sub("", question))
    if any(re.search(r"\d\s*(?:trieu|nghin|dong|tuoi|phan tram|nguoi|tin chi|ngay|thang|nam|mon)\b",
                     _fold(clause)) for clause in without_scale):
        return None
    if _detected_topics(question) - _SCORE_TOPICS:
        return None
    if re.search(r"\b(?:chi tieu|so luong tuyen sinh|ma (?:nganh|truong)|danh sach nganh)\b", current):
        return None
    if current_bonus is None and (_BONUS_VALUE.search(question) or re.search(r"\bdiem cong khong phai\b", current)):
        return None
    if current_nv is None and _PREFERENCE_VALUE.search(question):
        return None
    compared_score = None
    primary, *comparison = _SCORE_COMPARISON.split(question, maxsplit=1)
    values = _score_revision_values(primary)
    if comparison:
        comparison_values = _score_revision_values(comparison[0])
        if comparison_values and (len(comparison_values) != 1 or not values or not _CUTOFF_SCOPE.search(current)):
            return None
        if comparison_values:
            compared_score = comparison_values[0]
    if len(values) > 1 or (not values and current_bonus is None and current_nv is None):
        return None
    value = values[0] if values else None
    carried_nv = current_nv.group(1) if current_nv else None
    carried_bonus = current_bonus.group(1) if current_bonus else None
    subject = _programme_subject(question, items=items)
    if subject and len(_extract_programmes(question, items=items)) > 1:
        return None
    method = _METHOD.findall(question)
    if len(method) > 1:
        return None
    has_unconverted_score = _unconverted_score(question, current)
    confirmed_comparison = compared_score is None
    for role, anchor in reversed(validate_history(history)[-8:]):
        if role != "user":
            continue
        anchor_text = _fold(anchor)
        years = _requested_years(anchor)
        anchor_subject = _programme_subject(anchor, items=items)
        nv = candidate_preference_field(anchor)
        bonus = candidate_bonus_field(anchor)
        if (
            len(years) == 1 and not subject and not anchor_subject
            and _SCORE_REVISION_START.search(current)
            and not method and re.search(r"\bhsa\b", anchor_text)
            and re.search(r"\bquy doi\b|\ba00\b", anchor_text)
        ):
            if value and not (current_nv or current_bonus):
                return f"Điểm HSA {value} quy đổi A00 năm {next(iter(years))} là bao nhiêu?"
            return None
        if not _score_revision_turn(anchor, anchor_text, nv, bonus) or _detected_topics(anchor) - _SCORE_TOPICS:
            break
        if len(years) > 1 or (anchor_subject and len(_extract_programmes(anchor, items=items)) > 1):
            break
        if anchor_subject:
            if subject and _score_programme_key(subject, items) != _score_programme_key(anchor_subject, items):
                break
            subject = anchor_subject
        if (nv is None and _PREFERENCE_VALUE.search(anchor)) or (bonus is None and _BONUS_VALUE.search(anchor)):
            break
        if not carried_nv and nv:
            carried_nv = nv.group(1)
        if carried_bonus is None and bonus:
            carried_bonus = bonus.group(1)
        anchor_methods = _METHOD.findall(anchor)
        if len(anchor_methods) > 1 or (method and anchor_methods and _fold(method[0]) != _fold(anchor_methods[0])):
            break
        method = method or anchor_methods
        if not confirmed_comparison and not _unconverted_score(anchor, anchor_text):
            prior_primary = _SCORE_COMPARISON.split(anchor, maxsplit=1)[0]
            prior_values = _score_revision_values(prior_primary)
            if len(prior_values) == 1 and (nv or _CUTOFF_SCOPE.search(anchor_text)):
                confirmed_comparison = float(prior_values[0].replace(",", ".")) == float(compared_score.replace(",", "."))
                if not confirmed_comparison:
                    break
        if value is None and (nv or bonus or _CUTOFF_SCOPE.search(anchor_text)):
            prior_scores = _score_revision_values(anchor)
            if len(prior_scores) > 1:
                break
            if prior_scores and re.search(r"\bdiem xet\b", anchor_text):
                value = prior_scores[0]
                has_unconverted_score = _unconverted_score(anchor, anchor_text)
        if not years:
            continue
        if not anchor_subject or not subject or value is None or has_unconverted_score or not confirmed_comparison:
            break
        if not 10 <= float(value.replace(",", ".")) <= 30:
            break
        if method and method[0].upper() not in {"THPT"}:
            break
        preference = f", nguyện vọng {carried_nv}" if carried_nv else ""
        bonus_detail = f", điểm cộng {carried_bonus}" if carried_bonus is not None else ""
        method_text = " " + method[0] if method else ""
        year = next(iter(years))
        comparison_note = f" So với điểm xét tuyển trước đó là {compared_score}/30." if compared_score else ""
        return (
            f"{subject} năm {year}, điểm xét tuyển{method_text} {value}/30{preference}{bonus_detail}: "
            f"có đỗ không theo mốc điểm chuẩn và tiêu chí phụ?{comparison_note}"
        )
    return None


def resolve_uet_question(question, history=None, *, selected_year=None, items=None):
    # Preserve up to four recent user turns and skip pure off-topic/banter turns
    # while keeping substantive & deictic admissions turns bounded to the last two.
    all_users = [text for role, text in validate_history(history) if role == "user"][-4:]
    admissions_users = [
        text for text in all_users
        if (
            _programme_subject(text, items=items)
            or _requested_years(text)
            or _detected_topics(text)
            or re.search(r"\b(?:nganh|nam|mua|diem|hoc\s+phi|chi\s+tieu|xet\s+tuyen|nhap\s+hoc|con\s+(?:nganh|nam|ve)|thi\s+sao)\b", _fold(text))
        )
    ]
    users = (admissions_users[-2:] if admissions_users else all_users[-2:])
    return resolve_user_referents(question, users, selected_year=selected_year, items=items)


def resolve_user_referents(question, users, *, selected_year=None, items=None):
    """Resolve missing year/programme/method from at most two prior users."""
    users = users[-2:]
    folded = " ".join(normalized_tokens(token)[-1] for token in tokenize(question))
    year, topic = _scope(question, selected_year)
    explicit_year = bool(_requested_years(question))
    latest = latest_official_year(items)
    multi_years = _resolve_multi_years(question, users, items=items)
    current_subject = _programme_subject(question, items=items)
    local_subject = bool(current_subject)
    subject_deixis = bool(re.search(r"\b(?:nganh|cai|ban)\s+(?:do|day|nay|ay|luc\s+nay|ban\s+nay|vua\s+nay)\b", folded)) and not local_subject
    prev_year_deixis = bool(_PREV_YEAR_DEIXIS.search(folded)) and not explicit_year
    period_deixis = prev_year_deixis or (bool(re.search(r"\b(?:nam|mua)\s+(?:do|day|ay)\b", folded) or (users and re.search(r"\b(?:nam|mua)\s+nay\b", folded))) and not explicit_year)
    enrol_doc_followup = bool(
        users
        and re.search(
            r"\b(?:giay\s+khai\s+sinh|hoc\s+ba|cccd|can\s+cuoc|ban\s+chinh|ban\s+sao|ban\s+nao|giay\s+bao\s+trung\s+tuyen|"
            r"giay\s+chung\s+nhan\s+tot\s+nghiep|giay\s+kham\s+suc\s+khoe|anh\s+the|nghia\s+vu\s+quan\s+su|truc\s+tuyen|truc\s+tiep)\b",
            folded,
        )
        and not explicit_year
    )
    discourse_deixis = bool(re.search(r"(?:(?<!\bthoi\s)\bdiem\s+do\b|\b(?:quy\s+dinh\s+do|cung\s+phuong\s+thuc|van\s+(?:nganh|bang|nam|nhu)|nhu\s+(?:tren|vay)|thi\s+sao|quay\s+lai|luc\s+nay|ban\s+nay|vua\s+noi|link\s+(?:vua\s+noi|chinh\s+thuc)|trich\s+dan\s+(?:kia|do|vua\s+roi)|ve\s+(?:dau|sau))\b)", folded))
    correction_followup = bool(_CORRECTION_CUE.search(folded) or _MULTI_YEAR_ANAPHORA.search(folded))
    leading_continuation = bool(re.match(r"^\s*(?:the(?:\s+con)?|con|vay(?:\s+con)?|how\s+about|what\s+about)\b", folded))
    current_is_scoped = explicit_year and (topic is not None or local_subject)
    contextual = subject_deixis or period_deixis or discourse_deixis or correction_followup or enrol_doc_followup or (
        leading_continuation and not current_is_scoped)
    if len(multi_years) > 1:
        topics_here = _detected_topics(question)
        topic = topic or (next(iter(topics_here)) if len(topics_here) == 1 else None)
        year = next((y for y in sorted(multi_years, reverse=True) if y <= latest), multi_years[-1])
    elif not explicit_year and _LATEST_YEAR_CUE.search(folded):
        year = latest
    if year is None and len(_requested_years(question)) > 1:
        if multi_years:
            topics_here = _detected_topics(question)
            topic = topic or (next(iter(topics_here)) if len(topics_here) == 1 else None)
            # Prefer latest non-future season as primary scalar year while keeping multi_years intact.
            year = next((y for y in sorted(multi_years, reverse=True) if y <= latest), multi_years[-1])
        else:
            return question, year, topic, True
    short_clarification = False
    if not contextual and users and len(folded.split()) <= 5 and topic is None and (
        (local_subject and not explicit_year) or (explicit_year and not local_subject)
    ):
        prev_anchor, _, prev_topic, prev_ambiguous = resolve_user_referents(
            users[-1], users[:-1], selected_year=selected_year, items=items)
        if prev_ambiguous or (
            prev_topic in {"cutoff", "tuition", "entry_threshold", "programmes", "scholarships", None}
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
    if ambiguous and not local_subject and not multi_years:
        return question, year, topic, True
    anchor_subject = _programme_subject(anchor, items=items)
    codes = re.findall(r"\bCN\d+\b", anchor_subject, re.I)
    # Handle explicit programme replacement in multi-programme context (e.g. "à ko phải CN8, thay bằng CN2, vẫn bảng đó").
    replace_m = re.search(
        r"\b(?:khong|ko)\s+phai\s+(cn\d+)\b.*?\b(?:thay\s+bang|doi\s+sang|ma\s+la)\s+(cn\d+)\b",
        folded,
    )
    if replace_m and codes:
        old_c = replace_m.group(1).upper()
        new_c = replace_m.group(2).upper()
        kept_codes = [c.upper() for c in dict.fromkeys(c.upper() for c in codes) if c.upper() != old_c]
        if new_c not in kept_codes:
            kept_codes.append(new_c)
        if kept_codes:
            current_subject = ", ".join(kept_codes)
            local_subject = True
    plural_referent = bool(
        re.search(
            r"\b(?:hai|2|ba|3|ca\s+hai|ca\s+2|cac|nhung|may)\s+nganh(?:\s+(?:do|nay|ay|vua\s+roi|vua\s+nay|tren))?\b",
            folded,
        )
    )
    if len(set(code.upper() for code in codes)) > 1 and not local_subject and not correction_followup:
        if plural_referent:
            subject = anchor_subject
        else:
            return question, year, topic, True
    if not (len(set(code.upper() for code in codes)) > 1 and plural_referent and not local_subject):
        subject = current_subject or anchor_subject
    if subject_deixis and not subject:
        return question, year, topic, True
    if len(multi_years) > 1:
        year = next((y for y in sorted(multi_years, reverse=True) if y <= latest), multi_years[-1])
    elif prev_year_deixis:
        base_yr = anchor_year if anchor_year is not None else (selected_year if selected_year is not None else latest)
        year = base_yr - 1
    elif not explicit_year and anchor_year is not None and not _LATEST_YEAR_CUE.search(folded):
        year = anchor_year
    method = _METHOD.findall(question) or _METHOD.findall(anchor)
    cohort_m = re.search(r"\b(?:K\d{2}|QH-\d{4})\b", question, re.I) or re.search(r"\b(?:K\d{2}|QH-\d{4})\b", anchor, re.I)
    cohort_ctx = cohort_m.group(0).upper() if cohort_m else ""
    stage_m = re.search(
        r"\b(?:nhập học trực tuyến|nhập học trực tiếp|hồ sơ nhập học|xác nhận nhập học|minh chứng đăng ký xét tuyển|"
        r"nhap hoc truc tuyen|nhap hoc truc tiep|ho so nhap hoc|xac nhan nhap hoc|minh chung dang ky xet tuyen)\b",
        question,
        re.I,
    ) or re.search(
        r"\b(?:nhập học trực tuyến|nhập học trực tiếp|hồ sơ nhập học|xác nhận nhập học|minh chứng đăng ký xét tuyển|"
        r"nhap hoc truc tuyen|nhap hoc truc tiep|ho so nhap hoc|xac nhan nhap hoc|minh chung dang ky xet tuyen)\b",
        anchor,
        re.I,
    )
    stage_ctx = stage_m.group(0) if stage_m else ""
    topic = topic or anchor_topic
    topic_label = _TOPIC_QUERY.get(topic) or " ".join(
        _TOPIC_QUERY[t] for t in sorted(_detected_topics(anchor)) if t in _TOPIC_QUERY
    )
    year_ctx = f"năm {year}" if prev_year_deixis and year is not None else ""
    context = " / ".join(filter(None, [subject, cohort_ctx, stage_ctx, year_ctx, " ".join(dict.fromkeys(method)), topic_label]))
    return question + "\nNgữ cảnh từ người hỏi: " + context, year, topic, _needs_programme(question, topic, subject)


_QUALITATIVE_DETAIL_RE = re.compile(
    r"\b(?:it|nhe|nhieu|nang\s+ve|trong\s+so|yeu\s+cau\s+it)\b.{0,28}\b(?:toan|ly|vat\s+ly|hoa|code|lap\s+trinh|thuc\s+hanh|ly\s+thuyet|mon)\b|"
    r"\b(?:kho\s+khong|mon\s+hoc|khung\s+chuong\s+trinh|chuong\s+trinh\s+(?:dao\s+tao|chi\s+tiet)|de\s+cuong|"
    r"tin\s+chi|hoc\s+phan|khoi\s+luong\s+hoc|(?:ti|ty)\s+le\s+(?:sinh\s+vien\s+.{0,18})?(?:co\s+)?viec\s+lam|kkht|vay\s+von|mien\s+giam)\b"
)


def is_qualitative_detail_query(query: str) -> bool:
    """Return True when the query asks about fine-grained curriculum/policy details outside aggregate tables."""
    return bool(_QUALITATIVE_DETAIL_RE.search(_fold(query)))


def collect_uet_evidence(question, bm25, dense, *, selected_year=None, history=None, resolved=None):
    items = bm25.items if bm25 is not None else (dense.items if dense is not None else None)
    prior_users = [text for role, text in validate_history(history) if role == "user"][-2:]
    query, year, topic, clarify = (
        resolved if resolved is not None
        else resolve_uet_question(question, history, selected_year=selected_year, items=items)
    )
    if clarify:
        return {
            "status": "clarification",
            "year": year,
            "topic": topic,
            "years": [year] if year is not None else [],
            "missing_years": [],
            "temporal_mode": "unspecified",
            "year_status": "official",
            "year_conflict": None,
            "evidence": [],
        }
    search_query = normalize_student_query(_strip_negated_entity_spans(query))
    progs = _extract_programmes(query, items=items)
    subject = _programme_subject(query, items=items)
    multi_years = _resolve_multi_years(question, prior_users, items=items)
    latest_official = latest_official_year(items)
    explicit_req = _extract_year_order(question, expand_ranges=True, items=items)
    year_conflict = None
    if selected_year is not None:
        if explicit_req and selected_year not in explicit_req:
            year_conflict = {
                "selected_year": int(selected_year),
                "requested_years": [int(y) for y in explicit_req],
            }
        elif not explicit_req and multi_years and len(multi_years) > 1:
            year_conflict = {
                "selected_year": int(selected_year),
                "requested_years": [int(y) for y in multi_years],
            }
        elif not explicit_req and _LATEST_YEAR_CUE.search(_fold(question)) and int(selected_year) != latest_official:
            year_conflict = {
                "selected_year": int(selected_year),
                "requested_years": [int(latest_official)],
            }
    broad_programmes = (
        topic == "programmes"
        and not subject
        and not re.search(r"\bCN\d+\b", query, re.I)
        and not _METHOD.search(query)
        and not is_qualitative_detail_query(query)
    )
    broad_tuition = (topic == "tuition" and not subject and not re.search(r"\bCN\d+\b", query, re.I))
    missing_years = []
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
    elif broad_tuition and bm25 is not None:
        evidence = retrieve_uet(search_query, bm25, dense, year=year, topic="tuition", top_k=24)
        target_year = evidence[0]["metadata"]["admission_year"] if evidence else year
        tuition_rows = [
            item for item in bm25.items
            if item["metadata"].get("status") == "official"
            and item["metadata"].get("topic") == "tuition"
            and (target_year is None or item["metadata"].get("admission_year") == target_year)
        ]
        seen = {item["chunk_id"] for item in evidence}
        evidence = evidence + [item for item in tuition_rows if item["chunk_id"] not in seen]
        evidence = evidence[:24]
    else:
        topics = _detected_topics(query)
        prog_codes = [c for c, _ in progs if c]
        code_suffix = (
            f" {' '.join(prog_codes)}"
            if prog_codes and len(prog_codes) <= 3 and not re.search(r"\bCN\d+\b", search_query, re.I)
            else ""
        )
        scoped_query = f"{search_query}{code_suffix}"
        retrieval_query = (
            f"{_TOPIC_QUERY[topic]} {scoped_query}"
            if topic in _TOPIC_QUERY and _fold(_TOPIC_QUERY[topic]) not in _fold(scoped_query)
            else scoped_query
        )
        pools = []
        if len(multi_years) > 1:
            # Retrieve each requested year separately so one season cannot crowd out the other.
            if "hsa_exam" in topics and len(topics) >= 2:
                # Cross-status multi-topic: e.g., provisional 2027 HSA + official 2026 cutoff.
                other_years = [y for y in multi_years if y <= latest_official] or [year]
                pools.append(retrieve_uet("Kỳ thi HSA dự kiến", bm25, dense, year=max(multi_years), topic="hsa_exam", top_k=4))
                for sub_topic in sorted(topics - {"hsa_exam"}):
                    for yr in other_years:
                        sub_q = " ".join(filter(None, [subject, _TOPIC_QUERY.get(sub_topic, ""), search_query]))
                        hits = retrieve_uet(sub_q, bm25, dense, year=yr, topic=sub_topic, top_k=6)
                        if hits:
                            pools.append(hits)
            else:
                per_year_k = max(5, min(8, 24 // len(multi_years)))
                for yr in multi_years:
                    hits = retrieve_uet(retrieval_query, bm25, dense, year=yr, topic=topic, top_k=per_year_k)
                    if any(row.get("metadata", {}).get("admission_year") == yr for row in hits):
                        pools.append(hits)
                    else:
                        missing_years.append(yr)
        else:
            overview_k = (
                14 if (not subject and not progs and topic in {"cutoff", "entry_threshold", "methods", "scholarships"}) else 8
            )
            evidence = retrieve_uet(retrieval_query, bm25, dense, year=year, topic=topic, top_k=overview_k)
            if (
                not _requested_years(question)
                and year is not None
                and topic in {"contact", "enrolment", "applications", "methods", "scholarships"}
                and not any(row.get("metadata", {}).get("topic") == topic for row in evidence)
            ):
                fallback_hits = retrieve_uet(retrieval_query, bm25, dense, year=None, topic=topic, top_k=overview_k)
                if any(row.get("metadata", {}).get("topic") == topic for row in fallback_hits):
                    evidence = fallback_hits
            pools.append(evidence)

        # Ensure multi-programme comparisons (e.g. CNTT vs KHMT) retrieve all named programmes equally.
        if len(progs) > 1 and topic in {"cutoff", "tuition", "entry_threshold", "programmes"}:
            target_years = multi_years if len(multi_years) > 1 else ([year] if year is not None else [None])
            for yr in target_years:
                if yr in missing_years:
                    continue
                for code, label in progs:
                    prog_q = " ".join(filter(None, [_TOPIC_QUERY.get(topic, ""), code, label]))
                    hits = retrieve_uet(prog_q, bm25, dense, year=yr, topic=topic, top_k=4)
                    if hits:
                        pools.append(hits)

        extra_topics = list(sorted(topics)) if len(topics) >= 2 else []
        folded = _fold(search_query)
        if not extra_topics and re.search(r"\b(?:chac(?: chan)?|cam ket|co\s+(?:do|dau))\b", folded) and subject:
            extra_topics = ["cutoff", "entry_threshold", "methods"]
        if (extra_topics and len(multi_years) <= 1) or (
            topic == "methods" and _METHOD.search(search_query)
            and (re.search(r"\b(?:phuong thuc|cach nao)\b", folded) or "hsa" in folded)
        ):
            target_year = (pools[0][0]["metadata"]["admission_year"] if pools and pools[0] else year)
            prog_codes_str = " ".join(code for code, _ in progs if code)
            extra_pools = []
            prov_year = next(
                (int(row["metadata"]["admission_year"]) for row in (items or [])
                 if row.get("metadata", {}).get("status") == "provisional"
                 and row.get("metadata", {}).get("topic") == "hsa_exam"
                 and row.get("metadata", {}).get("admission_year")),
                latest_official + 1,
            )
            for sub_topic in extra_topics[:4]:
                sub_q = " ".join(filter(None, [prog_codes_str or subject, _TOPIC_QUERY.get(sub_topic, ""), search_query]))
                sub_yr = prov_year if sub_topic == "hsa_exam" else target_year
                hits = retrieve_uet(sub_q, bm25, dense, year=sub_yr, topic=sub_topic, top_k=5)
                if (
                    not _requested_years(question)
                    and sub_yr is not None
                    and sub_topic in {"contact", "enrolment", "applications", "methods", "scholarships"}
                    and not any(r.get("metadata", {}).get("topic") == sub_topic for r in hits)
                ):
                    hits = retrieve_uet(sub_q, bm25, dense, year=None, topic=sub_topic, top_k=5)
                if hits:
                    extra_pools.append(hits)
            if topic == "methods" and _METHOD.search(search_query):
                extra_pools.append(retrieve_uet("2.2. Phương thức tuyển sinh THPT HSA SAT IELTS cộng điểm", bm25, dense, year=year, topic="methods", top_k=6))
                if "hsa" in folded:
                    extra_pools.append(retrieve_uet("Ngưỡng bảo đảm chất lượng đầu vào tất cả các ngành", bm25, dense, year=year, topic="entry_threshold", top_k=4))
            if extra_pools:
                pools = extra_pools + pools

        merged, seen = [], set()
        max_len = max((len(pool) for pool in pools), default=0)
        for idx in range(max_len):
            for pool in pools:
                if idx < len(pool):
                    item = pool[idx]
                    if item["chunk_id"] not in seen:
                        seen.add(item["chunk_id"])
                        merged.append(item)
        evidence_cap = min(28, max(16, len(multi_years) * 6)) if len(multi_years) > 1 else 16
        evidence = merged[:evidence_cap]

    resolved_years = multi_years or (
        [evidence[0]["metadata"]["admission_year"]]
        if evidence and evidence[0].get("metadata", {}).get("admission_year")
        else ([year] if year is not None else [])
    )
    temporal_mode = _infer_temporal_mode(question, multi_years, resolved_years[0] if resolved_years else year, items=items)
    ev_statuses = {row.get("metadata", {}).get("status", "official") for row in evidence if row.get("metadata")}
    if "provisional" in ev_statuses and "official" in ev_statuses:
        year_status = "mixed"
    elif "provisional" in ev_statuses or (year is not None and year > latest_official and not evidence):
        year_status = "provisional"
    elif resolved_years and max(resolved_years) < latest_official:
        year_status = "historical"
    else:
        year_status = "official"
    return {
        "status": "evidence_ready" if evidence else "insufficient_evidence",
        "year": evidence[0]["metadata"]["admission_year"] if evidence else year,
        "topic": topic,
        "years": multi_years or ([year] if year is not None else []),
        "missing_years": missing_years,
        "temporal_mode": temporal_mode,
        "year_status": year_status,
        "year_conflict": year_conflict,
        "programmes": progs,
        "evidence": evidence,
    }
