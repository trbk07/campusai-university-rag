"""Verified VNU-UET visual media & official campus overview retrieval."""
from __future__ import annotations

from functools import lru_cache
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

_CONFIG_DIR = Path(__file__).resolve().parents[3] / "configs"
_PACKAGE_DATA_DIR = Path(__file__).resolve().with_name("data")


def _resolve_catalog_path(filename: str) -> Path:
    repo_candidate = _CONFIG_DIR / filename
    if repo_candidate.exists():
        return repo_candidate
    return _PACKAGE_DATA_DIR / filename


_MEDIA_CATALOG_PATH = _resolve_catalog_path("uet_media_catalog.json")
_OVERVIEW_CATALOG_PATH = _resolve_catalog_path("uet_campus_overview.json")

ALLOWED_MEDIA_HOSTS: frozenset[str] = frozenset({
    "uet.vnu.edu.vn",
    "tuyensinh.uet.vnu.edu.vn",
    "fit.uet.vnu.edu.vn",
    "fet.uet.vnu.edu.vn",
    "fema.uet.vnu.edu.vn",
    "vnu.edu.vn",
    "www.vnu.edu.vn",
    "2679558515.e.cdneverest.net",
    "2489013871.e.cdneverest.net",
})

_EXPLICIT_VISUAL_RE = re.compile(
    r"\b(?:hinh\s+anh|xem\s+anh|co\s+anh\s+khong|anh\s+(?:cua|ve|truong|khuon\s+vien|khoa|clb|ktx|lab|phong)|"
    r"trong\s+(?:nhu\s+)?the\s+nao|nhin\s+(?:ra\s+sao|the\s+nao)|kham\s+pha|review|"
    r"photos?|pictures?|images?|show\s+me|look\s+like)\b"
)
_CAMPUS_LIFE_EXPLORE_RE = re.compile(
    r"\b(?:khuon\s+vien|co\s+so\s+vat\s+chat|toa\s+nha\s+e3|nha\s+g2|giang\s+duong|"
    r"hoa\s+lac|xuan\s+thuy|cau\s+lac\s+bo|clb|doi\s+song\s+sinh\s+vien|hoat\s+dong\s+sinh\s+vien|"
    r"phong\s+thi\s+nghiem|nhom\s+nghien\s+cuu|lab\b|robotics|ngay\s+hoi\s+viec\s+lam|job\s+fair|"
    r"chao\s+tan|ky\s+tuc\s+xa|ktx|doan\s+thanh\s+nien|hoi\s+sinh\s+vien|"
    r"gioi\s+thieu\s+(?:ve\s+)?(?:truong|uet|khoa|vien|nganh)|"
    r"tim\s+hieu\s+(?:ve\s+)?(?:truong|uet|khoa|vien|co\s+so|clb)|"
    r"khoa\s+(?:cntt|cong\s+nghe\s+thong\s+tin|dien\s+tu\s+vien\s+thong|co\s+hoc|vat\s+ly)|"
    r"vien\s+(?:tri\s+tue\s+nhan\s+tao|cong\s+nghe\s+hang\s+khong)|"
    r"campus|dormitory|dorm|clubs?|student\s+life|facilities|research\s+labs?)\b"
)
_DRY_METRIC_ONLY_RE = re.compile(
    r"\b(?:diem\s+chuan|diem\s+trung\s+tuyen|hoc\s+phi|chi\s+tieu|diem\s+san|nguong|ielts|sat|hsa|"
    r"ho\s+so\s+nhap\s+hoc|hotline|so\s+dien\s+thoai|kiem\s+thu\s+giao\s+dien)\b"
)
_CATEGORY_CUES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("dormitory", re.compile(r"\b(?:ky\s+tuc\s+xa|ktx|noi\s+tru|my\s+dinh|dormitory|dorm)\b")),
    ("campus_hoalac", re.compile(r"\b(?:hoa\s+lac|uet\s+xanh|khuon\s+vien|co\s+so\s+vat\s+chat)\b")),
    ("campus_xuanthuy", re.compile(r"\b(?:xuan\s+thuy|toa\s+nha\s+e3|nha\s+g2|giang\s+duong|khuon\s+vien|nhap\s+hoc)\b")),
    ("clubs_events", re.compile(r"\b(?:clb|cau\s+lac\s+bo|robotics|chao\s+tan|doi\s+song\s+sinh\s+vien|hoat\s+dong|clubs?|student\s+life)\b")),
    ("career_events", re.compile(r"\b(?:job\s+fair|ngay\s+hoi\s+viec\s+lam|thuc\s+tap|doanh\s+nghiep|career)\b")),
    ("labs_research", re.compile(r"\b(?:lab|phong\s+thi\s+nghiem|phong\s+nghien\s+cuu|trung\s+tam\s+nghien\s+cuu|vien\s+tri\s+tue\s+nhan\s+tao|nghien\s+cuu|micro|nano|tin\s+hieu|he\s+thong\s+nhung|cong\s+nghe\s+tri\s+thuc|an\s+toan\s+thong\s+tin|cvpr|da\s+robot|nasa|ban\s+dan|research)\b")),
    ("leadership_faculty", re.compile(r"\b(?:hieu\s+truong|pho\s+hieu\s+truong|ban\s+giam\s+hieu|hoi\s+dong\s+truong|co\s+cau\s+to\s+chuc|lanh\s+dao|can\s+bo(?!\s+tu\s+van)|thay\s+co|giang\s+vien|nha\s+giao|giao\s+su|pho\s+giao\s+su|ban\s+chu\s+nhiem|rector|vice\s+rector|leadership|lecturers?|professors?)\b")),
    ("faculty_fit", re.compile(r"\b(?:khoa\s+cntt|cong\s+nghe\s+thong\s+tin|fit|khoa\s+hoc\s+may\s+tinh|khoa\s+hoc\s+du\s+lieu|tri\s+tue\s+nhan\s+tao|he\s+thong\s+thong\s+tin|mang\s+may\s+tinh|cn1|cn8|cn12|cn14|cn15|cn20)\b")),
    ("faculty_fet", re.compile(r"\b(?:khoa\s+dien\s+tu|dien\s+tu\s+vien\s+thong|fet|dtvt|vi\s+mach|ban\s+dan|ky\s+thuat\s+may\s+tinh|cn2|cn9)\b")),
    ("faculty_fema", re.compile(r"\b(?:co\s+hoc\s+ky\s+thuat|tu\s+dong\s+hoa|fema|co\s+dien\s+tu|co\s+ky\s+thuat|robot|cn4|cn6|cn11|cn17)\b")),
    ("faculty_fepn", re.compile(r"\b(?:vat\s+ly\s+ky\s+thuat|cong\s+nghe\s+nano|fepn|ky\s+thuat\s+vat\s+lieu|cn3|cn19)\b")),
    ("faculty_sae", re.compile(r"\b(?:hang\s+khong\s+vu\s+tru|ky\s+thuat\s+khong\s+gian|sae|cn7)\b")),
    ("faculty_biotech", re.compile(r"\b(?:cong\s+nghe\s+sinh\s+hoc|cn21)\b")),
)
_MAJOR_EXPLORE_CUES_RE = re.compile(
    r"\b(?:hoc\s+(?:ve\s+(?:cai\s+)?)?gi|hoc\s+the\s+nao|moi\s+truong|co\s+hoi\s+viec\s+lam|ra\s+truong|co\s+vui\s+khong|"
    r"dac\s+biet|co\s+gi\s+hay|trong\s+the\s+nao|nhu\s+the\s+nao|xin\s+viec)\b"
)
_PROGRAMME_VISUAL_FALLBACK: dict[str, tuple[str, ...]] = {
    "faculty_fema": ("labs_research", "clubs_events"),
    "faculty_fepn": ("faculty_fet", "labs_research"),
}


def _fold(text: str) -> str:
    norm = unicodedata.normalize("NFD", str(text or "").casefold()).replace("đ", "d")
    stripped = "".join(ch for ch in norm if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[^\W_]+", stripped))


def is_verified_media_url(url: str) -> bool:
    if not isinstance(url, str):
        return False
    cleaned = url.strip()
    if not cleaned or any(ch.isspace() or ch in '<>"\'' for ch in cleaned):
        return False
    parsed = urlsplit(cleaned)
    return parsed.scheme == "https" and parsed.netloc.lower() in ALLOWED_MEDIA_HOSTS and bool(parsed.path)


@lru_cache(maxsize=4)
def _load_json_items(path_str: str, mtime_ns: int) -> tuple[dict, ...]:
    path = Path(path_str)
    if not path.exists():
        return ()
    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items") if isinstance(data, dict) else None
    if not isinstance(items, list):
        return ()
    return tuple(item for item in items if isinstance(item, dict))


def load_media_catalog() -> tuple[dict, ...]:
    if not _MEDIA_CATALOG_PATH.exists():
        return ()
    items = _load_json_items(str(_MEDIA_CATALOG_PATH), _MEDIA_CATALOG_PATH.stat().st_mtime_ns)
    return tuple(item for item in items if is_verified_media_url(item.get("image_url", "")))


def load_campus_overview() -> tuple[dict, ...]:
    if not _OVERVIEW_CATALOG_PATH.exists():
        return ()
    return _load_json_items(str(_OVERVIEW_CATALOG_PATH), _OVERVIEW_CATALOG_PATH.stat().st_mtime_ns)


def _combined_context_text(question: str, history: list | None = None) -> str:
    recent_users = [
        str(turn.get("content", "")).strip()
        for turn in (history or [])
        if isinstance(turn, dict) and turn.get("role") == "user" and str(turn.get("content", "")).strip()
    ][-2:]
    return " ".join([question, *recent_users]) if recent_users else question


def needs_visual_media(
    question: str,
    *,
    history: list | None = None,
    topic: str | None = None,
    policy_reason: str | None = None,
    status: str = "answered",
) -> bool:
    """Return True only when real verified UET images materially enrich the reply."""
    if status != "answered" or policy_reason in {
        "author", "affiliation", "prediction", "private_submission",
        "outside_scope", "greeting", "thanks", "goodbye", "acknowledgment",
        "vague_clarify", "future_coverage", "source_conflict",
    }:
        return False
    folded_q = _fold(question)
    if not folded_q or "kiem thu giao dien" in folded_q:
        return False
    explicit_visual = bool(_EXPLICIT_VISUAL_RE.search(folded_q))
    explore = bool(_CAMPUS_LIFE_EXPLORE_RE.search(folded_q))
    if explicit_visual or explore:
        return True
    if _MAJOR_EXPLORE_CUES_RE.search(folded_q) and any(pat.search(folded_q) for _, pat in _CATEGORY_CUES):
        return True
    if _DRY_METRIC_ONLY_RE.search(folded_q):
        return False
    # Handle short follow-ups like "cho xem ảnh đi" / "trông thế nào" referencing a prior UET topic
    if len(folded_q.split()) <= 8 and history:
        ctx_folded = _fold(_combined_context_text(question, history))
        if _EXPLICIT_VISUAL_RE.search(folded_q) or _CAMPUS_LIFE_EXPLORE_RE.search(ctx_folded):
            return bool(_EXPLICIT_VISUAL_RE.search(folded_q))
    return False


_GENERIC_TOKENS = frozenset({
    "uet", "vnu", "dhcn", "dhqghn", "truong", "dai", "hoc", "cong", "nghe",
    "sinh", "vien", "nhung", "cac", "the", "nao", "cho", "minh", "xem", "anh",
    "hinh", "gioi", "thieu", "tim", "hieu", "cua", "tai", "voi", "hay", "di", "nhe", "a",
})

def _score_entry(entry: dict, folded_query: str, query_tokens: set[str], boosted_categories: set[str]) -> float:
    title_f = _fold(entry.get("title", ""))
    cap_f = _fold(entry.get("caption", ""))
    kw_list = [_fold(k) for k in entry.get("keywords", []) if k]
    summary_f = _fold(entry.get("summary", ""))

    entry_tokens = set(title_f.split()) | set(cap_f.split()) | set(summary_f.split())
    for kw in kw_list:
        entry_tokens.update(kw.split())

    meaningful_q = query_tokens - _GENERIC_TOKENS
    overlap = len(meaningful_q & entry_tokens)
    score = overlap * 1.8
    for kw in kw_list:
        if len(kw) >= 3 and kw in folded_query and kw not in _GENERIC_TOKENS:
            score += 4.0
    if entry.get("category") in boosted_categories:
        score += 5.5
    if any(tok in title_f.split() for tok in meaningful_q if len(tok) >= 3):
        score += 2.2
    # Prefer concrete named lab directories & central centers when asking specifically about labs
    if "labs_research" in boosted_categories and any(
        hint in title_f for hint in ("bo mon", "trong diem", "trung tam", "vien tri tue", "tin hieu")
    ):
        score += 3.5
    return score


def _is_broad_school_request(folded_eff: str, boosted: set[str]) -> bool:
    return not boosted and any(
        k in folded_eff for k in ("uet", "cong nghe", "truong", "khuon vien", "co so", "xem anh", "hinh anh")
    )


def _expand_visual_categories(cats: set[str]) -> set[str]:
    expanded = set(cats)
    for cat in list(cats):
        if cat in _PROGRAMME_VISUAL_FALLBACK:
            expanded.update(_PROGRAMME_VISUAL_FALLBACK[cat])
    return expanded


def _entity_supported_by_turn(entry: dict, folded_q: str, folded_ans: str) -> bool:
    """Prevent attaching major/campus photos unrelated to the entities actually discussed this turn."""
    cat = str(entry.get("category") or "")
    combined = f"{folded_q} {folded_ans}".strip()
    if cat == "dormitory" and "hoa lac" in combined and "my dinh" not in combined:
        return False
    if cat.startswith("faculty_"):
        title_f = _fold(entry.get("title", ""))
        kws = [_fold(k) for k in entry.get("keywords", []) if len(_fold(k)) >= 3 and _fold(k) not in _GENERIC_TOKENS]
        # Require explicit match in question or current answer text for specific major/faculty images.
        has_kw_match = any(kw in combined for kw in kws)
        codes = re.findall(r"\bcn\d+\b", title_f)
        has_code_match = any(c in combined for c in codes)
        return has_kw_match or has_code_match
    return True


_CONFERENCE_EVENT_RE = re.compile(
    r"\b(?:hoi\s+nghi|hoi\s+thao|xuc\s+tien\s+dau\s+tu|le\s+ky\s+ket|toa\s+dam|dien\s+dan|"
    r"le\s+trao|khai\s+giang|trao\s+giai|conference|symposium|summit|workshop|ceremony)\b"
)
_LAB_EQUIP_QUERY_RE = re.compile(
    r"\b(?:thiet\s+bi(?:\s+trong)?\s+lab|anh\s+thiet\s+bi|may\s+moc\s+trong\s+lab|"
    r"thiet\s+bi\s+phong\s+thi\s+nghiem|lab\s+equipment|equipment\s+in\s+(?:the\s+)?lab)\b"
)
_LAB_EQUIP_CAPTION_RE = re.compile(
    r"\b(?:thiet\s+bi|may\s+do|phong\s+sach|cleanroom|wafer|oscilloscope|vi\s+mach\s+thu\s+nghiem|"
    r"canh\s+tay\s+robot|bo\s+thi\s+nghiem|he\s+thong\s+do|equipment|apparatus)\b"
)
_COUNT_WORDS = {
    "1": 1, "mot": 1, "one": 1,
    "2": 2, "hai": 2, "two": 2,
    "3": 3, "ba": 3, "three": 3,
    "4": 4, "bon": 4, "four": 4,
    "5": 5, "nam": 5, "five": 5,
}
_REQUESTED_COUNT_RE = re.compile(
    r"\b(?:dung\s+)?(1|2|3|4|5|mot|hai|ba|bon|nam|one|two|three|four|five)\s+"
    r"(?:tam\s+|buc\s+)?(?:anh|hinh(?:\s+anh|\s+minh\s+hoa)?|photos?|pictures?|images?)\b"
)
_NEGATED_TERM_RE = re.compile(
    r"\b(?:khong|ko)\s+(?:can\s+|lay\s+|xem\s+)?(?:hinh\s+|anh\s+)?([a-z0-9]+(?:\s+[a-z0-9]+){0,2})\s+nua\b"
    r"|\b(?:khong\s+can|loai|(?<!lac\s)bo|dung\s+lay|khong\s+lay|tru)\s+(?:hinh\s+|anh\s+)?(hoi\s+nghi|hoi\s+thao|su\s+kien|robot(?:ics)?|xuan\s+thuy|hoa\s+lac)\b"
)
_CLUB_ENTITY_RE = re.compile(
    r"\b(?:clb|cau\s+lac\s+bo)\s+([a-z0-9]+(?:\s+[a-z0-9]+){0,2}?)(?=\s+(?:uet|vnu|dhcn|cua|co|o|tai|nhu|the|nao|gi|hay|thu|vui|la|khong|ko|cho|de|va|hoat|xin)\b|$)"
)
_LAB_ENTITY_RE = re.compile(
    r"\b(?:lab|phong\s+thi\s+nghiem|phong\s+nghien\s+cuu)\s+(?:nghien\s+cuu\s+)?([a-z0-9]+(?:\s+[a-z0-9]+){0,3}?)(?=\s+(?:uet|vnu|nao|gi|hay|thu|vui|cho|cua|o|tai|khong|ko|minh|can|va|hoac)\b|$)"
)
_NON_ENTITY_STOPWORDS = frozenset({
    "gi", "nao", "hay", "thu", "vi", "vui", "khong", "ko", "nhi", "nhe", "nha",
    "sinh", "vien", "uet", "vnu", "dhcn", "cua", "o", "tai", "co", "duoc", "giup",
    "clb", "lab", "cau", "lac", "bo", "phong", "thi", "nghiem",
    "lien", "quan", "khac", "nay", "do", "ay", "truong", "nganh", "khoa", "noi", "bat", "tai",
})


def parse_media_constraints(question: str) -> dict:
    """Extract per-request image count, exclusions, campus filters, asset type, and specific entity constraints."""
    folded = _fold(question)
    req_count: int | None = None
    m_cnt = _REQUESTED_COUNT_RE.search(folded)
    if m_cnt:
        req_count = _COUNT_WORDS.get(m_cnt.group(1))

    excluded_terms: set[str] = set()
    exclude_conference = False
    for m_neg in _NEGATED_TERM_RE.finditer(folded):
        term = (m_neg.group(1) or m_neg.group(2) or "").strip()
        if not term:
            continue
        if any(k in term for k in ("hoi nghi", "hoi thao", "su kien", "conference")):
            exclude_conference = True
        excluded_terms.add(term)
        for tok in term.split():
            if len(tok) >= 3 and tok not in _GENERIC_TOKENS:
                excluded_terms.add(tok)

    required_asset_type = "lab_equipment" if _LAB_EQUIP_QUERY_RE.search(folded) else None
    if required_asset_type == "lab_equipment":
        exclude_conference = True

    required_campuses: set[str] = set()
    only_hoalac = bool(re.search(r"\bchi\s+(?:giu|lay|xem|anh)\b.{0,24}\bhoa\s+lac\b", folded))
    only_xuanthuy = bool(re.search(r"\bchi\s+(?:giu|lay|xem|anh)\b.{0,24}\bxuan\s+thuy\b", folded))
    if only_hoalac:
        required_campuses = {"campus_hoalac"}
    elif only_xuanthuy:
        required_campuses = {"campus_xuanthuy"}
    else:
        if "hoa lac" in folded and "hoa lac" not in excluded_terms:
            required_campuses.add("campus_hoalac")
        if "xuan thuy" in folded and "xuan thuy" not in excluded_terms:
            required_campuses.add("campus_xuanthuy")

    required_club = ""
    m_club = _CLUB_ENTITY_RE.search(folded)
    if m_club:
        cand = m_club.group(1).strip()
        cand_toks = [t for t in cand.split() if t not in _GENERIC_TOKENS and t not in _NON_ENTITY_STOPWORDS]
        if cand_toks:
            required_club = " ".join(cand_toks)

    required_lab = ""
    m_lab = _LAB_ENTITY_RE.search(folded)
    if m_lab:
        cand = m_lab.group(1).strip()
        cand_toks = [t for t in cand.split() if t not in _GENERIC_TOKENS and t not in _NON_ENTITY_STOPWORDS]
        if cand_toks:
            required_lab = " ".join(cand_toks)

    # Detect explicit quoted article title (e.g. "Gặp nhau ở CLB Robotics, cùng tạo nên SenseAble")
    quoted_phrases = [
        _fold(q) for q in re.findall(r'[“"]([^”"]{6,120})[”"]', question) if _fold(q)
    ]

    return {
        "requested_count": req_count,
        "excluded_terms": excluded_terms,
        "exclude_conference": exclude_conference,
        "required_asset_type": required_asset_type,
        "required_campuses": required_campuses,
        "required_club": required_club,
        "required_lab": required_lab,
        "quoted_phrases": quoted_phrases,
    }


def _infer_asset_metadata(entry: dict) -> dict:
    """Return normalized per-image metadata without treating article titles as verified equipment captions."""
    title_f = _fold(entry.get("title", ""))
    cap_f = _fold(entry.get("caption", ""))
    src_title_f = _fold(entry.get("source_title", "")) or title_f
    explicit_verified = entry.get("caption_verified")
    caption_verified = bool(explicit_verified) if explicit_verified is not None else bool(cap_f and cap_f != src_title_f)
    explicit_type = str(entry.get("asset_type") or "").strip().lower()
    if explicit_type:
        asset_type = explicit_type
    elif _CONFERENCE_EVENT_RE.search(f"{title_f} {cap_f}"):
        asset_type = "conference_event"
    elif caption_verified and _LAB_EQUIP_CAPTION_RE.search(cap_f):
        asset_type = "lab_equipment"
    elif entry.get("category") in {"campus_hoalac", "campus_xuanthuy"}:
        asset_type = "campus"
    elif entry.get("category") == "clubs_events":
        asset_type = "student_club"
    elif entry.get("category") == "career_events":
        asset_type = "career_event"
    else:
        asset_type = "article_photo"
    campus = str(entry.get("campus") or "").strip().lower()
    if not campus:
        if entry.get("category") == "campus_hoalac":
            campus = "Hòa Lạc"
        elif entry.get("category") == "campus_xuanthuy":
            campus = "144 Xuân Thủy"
    return {
        "asset_type": asset_type,
        "caption_verified": caption_verified,
        "campus": campus,
    }


def _matches_media_constraints(entry: dict, constraints: dict) -> bool:
    """Filter candidate images/articles BEFORE ranking so wrong entities or excluded types never leak."""
    title_f = _fold(entry.get("title", ""))
    cap_f = _fold(entry.get("caption", ""))
    sum_f = _fold(entry.get("summary", ""))
    kw_f = " ".join(_fold(k) for k in entry.get("keywords", []) if k)
    blob = f"{title_f} {cap_f} {sum_f} {kw_f}".strip()
    meta = _infer_asset_metadata(entry)

    # Hard exclusion check (e.g. "không robot nữa", "không cần hình hội nghị")
    if constraints["exclude_conference"] and meta["asset_type"] == "conference_event":
        return False
    for ex in constraints["excluded_terms"]:
        if len(ex) >= 3 and re.search(rf"\b{re.escape(ex)}\w*\b", blob):
            return False

    # Required campus filter ("Chỉ giữ ảnh ở Hòa Lạc thôi")
    req_campuses = constraints["required_campuses"]
    if req_campuses and entry.get("category") in {"campus_hoalac", "campus_xuanthuy", "dormitory"}:
        if entry.get("category") not in req_campuses:
            return False

    # Required lab-equipment filter: only verified lab-equipment assets pass!
    if constraints["required_asset_type"] == "lab_equipment":
        if meta["asset_type"] != "lab_equipment" or not meta["caption_verified"]:
            return False

    # Specific quoted article filter (e.g. "từ bài UET 'Gặp nhau ở CLB Robotics, cùng tạo nên SenseAble'")
    quoted = constraints["quoted_phrases"]
    if quoted:
        if not any(q in title_f or q in _fold(entry.get("source_title", "")) or (len(q.split()) >= 3 and sum(1 for t in q.split() if len(t) >= 3 and t in title_f) >= max(2, len([t for t in q.split() if len(t) >= 3]) // 2)) for q in quoted):
            return False

    # Specific club entity filter (e.g. "CLB nhiếp ảnh" must not match Robotics!)
    req_club = constraints["required_club"]
    if req_club:
        club_tokens = [t for t in req_club.split() if len(t) >= 2 and t not in _GENERIC_TOKENS]
        if club_tokens and not any(re.search(rf"\b{re.escape(t)}\w*\b", blob) for t in club_tokens):
            return False

    # Specific lab entity filter (e.g. "thị giác máy tính" or "bán dẫn")
    req_lab = constraints["required_lab"]
    if req_lab:
        lab_tokens = [t for t in req_lab.split() if len(t) >= 2 and t not in _GENERIC_TOKENS]
        if lab_tokens and not any(re.search(rf"\b{re.escape(t)}\w*\b", blob) for t in lab_tokens):
            return False

    return True


def retrieve_uet_media(
    question: str,
    *,
    history: list | None = None,
    answer_text: str = "",
    requested_categories: list[str] | tuple[str, ...] | None = None,
    limit: int = 5,
) -> list[dict]:
    """Retrieve verified, deduplicated UET images with per-image entity/constraint filtering and count limits."""
    catalog = load_media_catalog()
    if not catalog or limit <= 0:
        return []
    constraints = parse_media_constraints(question)
    effective_limit = min(limit, constraints["requested_count"]) if constraints["requested_count"] else limit

    folded_q = _fold(question)
    folded_ans = _fold(answer_text[:500])
    own_cats = {cat for cat, pat in _CATEGORY_CUES if pat.search(folded_q)}
    # Never carry prior user context when user negated a topic ("không robot nữa") or named a new entity/campus.
    use_context = (
        bool(history)
        and bool(_EXPLICIT_VISUAL_RE.search(folded_q))
        and len(folded_q.split()) <= 8
        and not own_cats
        and not constraints["excluded_terms"]
        and not constraints["required_club"]
        and not constraints["required_lab"]
        and not constraints["required_campuses"]
    )
    effective_text = _combined_context_text(question, history) if use_context else question
    folded_eff = _fold(f"{effective_text} {answer_text[:280]}")
    q_tokens = {tok for tok in folded_eff.split() if len(tok) >= 2}
    detected_cats = {cat for cat, pat in _CATEGORY_CUES if pat.search(folded_eff)}
    explicit_cats = {str(c) for c in (requested_categories or ()) if c}
    if constraints["required_campuses"] and "dormitory" not in explicit_cats and not re.search(r"\b(?:ky\s+tuc\s+xa|ktx|dormitory|dorm)\b", folded_q):
        boosted = set(constraints["required_campuses"])
    else:
        boosted = _expand_visual_categories(explicit_cats or detected_cats)
    if boosted == {"leadership_faculty"} and not _EXPLICIT_VISUAL_RE.search(folded_q):
        return []

    scored: list[tuple[float, dict, dict]] = []
    for item in catalog:
        if boosted and item.get("category") not in boosted and not constraints["quoted_phrases"]:
            continue
        if not _entity_supported_by_turn(item, folded_q, folded_ans):
            continue
        if not _matches_media_constraints(item, constraints):
            continue
        meta = _infer_asset_metadata(item)
        score = _score_entry(item, folded_eff, q_tokens, boosted)
        if explicit_cats and item.get("category") in boosted:
            score += 3.0
        if constraints["quoted_phrases"]:
            score += 6.0
        if meta["caption_verified"]:
            score += 1.5
        min_score = 2.0 if constraints["quoted_phrases"] else (3.0 if explicit_cats else (4.0 if boosted else 2.2))
        if score >= min_score:
            scored.append((score, item, meta))

    broad_showcase = (
        _is_broad_school_request(folded_eff, boosted)
        and len(scored) < effective_limit
        and not constraints["excluded_terms"]
        and not constraints["required_club"]
        and not constraints["required_lab"]
        and not constraints["required_asset_type"]
        and not constraints["quoted_phrases"]
    )
    if broad_showcase:
        preferred_cats = ("campus_xuanthuy", "campus_hoalac", "clubs_events", "career_events", "labs_research")
        existing_ids = {pair[1].get("id") for pair in scored}
        for cat in preferred_cats:
            for item in catalog:
                if item.get("category") == cat and item.get("id") not in existing_ids and _matches_media_constraints(item, constraints):
                    scored.append((2.0, item, _infer_asset_metadata(item)))
                    existing_ids.add(item.get("id"))
                    break

    scored.sort(key=lambda pair: (-pair[0], pair[1].get("id", "")))

    # When multiple specific campuses are requested (e.g. "2 ảnh Xuân Thủy và Hòa Lạc"), guarantee balanced selection per campus!
    if len(constraints["required_campuses"]) >= 2 and effective_limit >= 2:
        balanced: list[tuple[float, dict, dict]] = []
        used_ids: set[str] = set()
        for c_cat in ("campus_xuanthuy", "campus_hoalac"):
            if c_cat not in constraints["required_campuses"]:
                continue
            match_one = next((t for t in scored if t[1].get("category") == c_cat and t[1].get("id") not in used_ids), None)
            if match_one:
                balanced.append(match_one)
                used_ids.add(match_one[1].get("id", ""))
        for t in scored:
            if t[1].get("id") not in used_ids:
                balanced.append(t)
        scored = balanced

    selected: list[dict] = []
    seen_stems: set[str] = set()
    per_source: dict[str, int] = {}
    max_per_src = 1 if (broad_showcase or len(boosted) >= 2 or len(constraints["required_campuses"]) >= 2) else 2
    for _, item, meta in scored:
        img_url = item["image_url"]
        stem = re.sub(r"(?:-\d+x\d+|-scaled)(?=\.[a-z0-9]+$)", "", img_url, flags=re.I)
        src_url = item.get("source_url", "")
        if stem in seen_stems or per_source.get(src_url, 0) >= max_per_src:
            continue
        seen_stems.add(stem)
        per_source[src_url] = per_source.get(src_url, 0) + 1
        cap_out = item.get("caption") or item.get("title") or ""
        if meta["campus"] and _fold(meta["campus"]) not in _fold(cap_out):
            cap_out = f"[{meta['campus']}] {cap_out}"
        selected.append({
            "id": item.get("id"),
            "category": item.get("category"),
            "title": item.get("title"),
            "caption": cap_out,
            "image_url": img_url,
            "source_url": src_url,
            "source_title": item.get("source_title") or item.get("title"),
            "asset_type": meta["asset_type"],
            "campus": meta["campus"],
            "caption_verified": meta["caption_verified"],
            "width": item.get("width"),
            "height": item.get("height"),
        })
        if len(selected) >= effective_limit:
            break
    return selected


def search_campus_overview(
    question: str,
    *,
    history: list | None = None,
    requested_categories: list[str] | tuple[str, ...] | None = None,
    limit: int = 4,
) -> list[dict]:
    """Return verified official VNU-UET overview articles with entity & exclusion filtering."""
    items = load_campus_overview()
    if not items or limit <= 0:
        return []
    constraints = parse_media_constraints(question)
    folded_q = _fold(question)
    own_cats = {cat for cat, pat in _CATEGORY_CUES if pat.search(folded_q)}
    ctx_eff = _combined_context_text(question, history)
    folded_ctx = _fold(ctx_eff)
    # Detect Hòa Lạc vs Mỹ Đình location constraint so asking KTX during a Hòa Lạc discussion never silently returns KTX Mỹ Đình.
    ktx_in_hoalac = (
        re.search(r"\b(?:ky\s+tuc\s+xa|ktx|noi\s+tru|dormitory|dorm)\b", folded_q)
        and "hoa lac" in folded_ctx
        and "my dinh" not in folded_q
    )
    if ktx_in_hoalac:
        return []
    use_ctx = (
        bool(history)
        and (not own_cats or len(folded_q.split()) <= 5)
        and not constraints["excluded_terms"]
        and not constraints["required_club"]
        and not constraints["required_lab"]
        and not constraints["required_campuses"]
    )
    eff = ctx_eff if use_ctx else question
    folded_eff = _fold(eff)
    q_tokens = {tok for tok in folded_eff.split() if len(tok) >= 2}
    detected_cats = {cat for cat, pat in _CATEGORY_CUES if pat.search(folded_eff)}
    if constraints["required_campuses"]:
        boosted = set(constraints["required_campuses"])
    else:
        boosted = _expand_visual_categories({str(c) for c in (requested_categories or ()) if c} or detected_cats)
    scored = []
    for item in items:
        if not _matches_media_constraints(item, constraints):
            continue
        score = _score_entry(item, folded_eff, q_tokens, boosted)
        if constraints["quoted_phrases"]:
            score += 5.0
        if score >= 2.2:
            scored.append((score, item))
    if (
        _is_broad_school_request(folded_eff, boosted)
        and len(scored) < limit
        and not constraints["excluded_terms"]
        and not constraints["required_club"]
        and not constraints["required_lab"]
    ):
        existing_ids = {pair[1].get("id") for pair in scored}
        for cat in ("campus_xuanthuy", "campus_hoalac", "clubs_events", "labs_research"):
            for item in items:
                if item.get("category") == cat and item.get("id") not in existing_ids and _matches_media_constraints(item, constraints):
                    scored.append((2.0, item))
                    existing_ids.add(item.get("id"))
                    break
    scored.sort(key=lambda pair: (-pair[0], pair[1].get("id", "")))
    if boosted:
        in_boost = [pair for pair in scored if pair[1].get("category") in boosted]
        if in_boost:
            scored = in_boost
    if len(boosted) >= 2:
        selected, seen_ids, seen_cats = [], set(), set()
        for _, item in scored:
            cat = item.get("category")
            if cat in boosted and cat not in seen_cats:
                selected.append(item)
                seen_ids.add(item.get("id"))
                seen_cats.add(cat)
                if len(selected) >= limit:
                    return selected
        for _, item in scored:
            if item.get("id") not in seen_ids:
                selected.append(item)
                seen_ids.add(item.get("id"))
                if len(selected) >= limit:
                    break
        return selected
    return [pair[1] for pair in scored[:limit]]
