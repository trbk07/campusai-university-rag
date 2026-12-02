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


def retrieve_uet_media(
    question: str,
    *,
    history: list | None = None,
    answer_text: str = "",
    requested_categories: list[str] | tuple[str, ...] | None = None,
    limit: int = 5,
) -> list[dict]:
    """Retrieve verified, deduplicated UET images matched semantically to query without cross-turn bleed."""
    catalog = load_media_catalog()
    if not catalog or limit <= 0:
        return []
    folded_q = _fold(question)
    folded_ans = _fold(answer_text[:500])
    own_cats = {cat for cat, pat in _CATEGORY_CUES if pat.search(folded_q)}
    # Only carry prior user context for pure short visual follow-ups ("cho xem ảnh đi") with zero new entities.
    use_context = bool(history) and bool(_EXPLICIT_VISUAL_RE.search(folded_q)) and len(folded_q.split()) <= 8 and not own_cats
    effective_text = _combined_context_text(question, history) if use_context else question
    folded_eff = _fold(f"{effective_text} {answer_text[:280]}")
    q_tokens = {tok for tok in folded_eff.split() if len(tok) >= 2}
    detected_cats = {cat for cat, pat in _CATEGORY_CUES if pat.search(folded_eff)}
    explicit_cats = {str(c) for c in (requested_categories or ()) if c}
    boosted = _expand_visual_categories(explicit_cats or detected_cats)
    if boosted == {"leadership_faculty"} and not _EXPLICIT_VISUAL_RE.search(folded_q):
        return []

    scored: list[tuple[float, dict]] = []
    for item in catalog:
        if boosted and item.get("category") not in boosted:
            continue
        if not _entity_supported_by_turn(item, folded_q, folded_ans):
            continue
        score = _score_entry(item, folded_eff, q_tokens, boosted)
        if explicit_cats and item.get("category") in boosted:
            score += 3.0
        min_score = 3.0 if explicit_cats else (4.0 if boosted else 2.2)
        if score >= min_score:
            scored.append((score, item))

    broad_showcase = _is_broad_school_request(folded_eff, boosted) and len(scored) < limit
    if broad_showcase:
        preferred_cats = ("campus_xuanthuy", "campus_hoalac", "clubs_events", "career_events", "labs_research")
        existing_ids = {pair[1].get("id") for pair in scored}
        for cat in preferred_cats:
            for item in catalog:
                if item.get("category") == cat and item.get("id") not in existing_ids:
                    scored.append((2.0, item))
                    existing_ids.add(item.get("id"))
                    break

    scored.sort(key=lambda pair: (-pair[0], pair[1].get("id", "")))
    selected: list[dict] = []
    seen_stems: set[str] = set()
    per_source: dict[str, int] = {}
    max_per_src = 1 if (broad_showcase or len(boosted) >= 2) else 2
    for _, item in scored:
        img_url = item["image_url"]
        stem = re.sub(r"(?:-\d+x\d+|-scaled)(?=\.[a-z0-9]+$)", "", img_url, flags=re.I)
        src_url = item.get("source_url", "")
        if stem in seen_stems or per_source.get(src_url, 0) >= max_per_src:
            continue
        seen_stems.add(stem)
        per_source[src_url] = per_source.get(src_url, 0) + 1
        selected.append({
            "id": item.get("id"),
            "category": item.get("category"),
            "title": item.get("title"),
            "caption": item.get("caption"),
            "image_url": img_url,
            "source_url": src_url,
            "source_title": item.get("source_title") or item.get("title"),
            "width": item.get("width"),
            "height": item.get("height"),
        })
        if len(selected) >= limit:
            break
    return selected


def search_campus_overview(
    question: str,
    *,
    history: list | None = None,
    requested_categories: list[str] | tuple[str, ...] | None = None,
    limit: int = 4,
) -> list[dict]:
    """Return verified official VNU-UET overview articles for campus/club/lab/faculty exploration."""
    items = load_campus_overview()
    if not items or limit <= 0:
        return []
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
    use_ctx = bool(history) and (not own_cats or len(folded_q.split()) <= 5)
    eff = ctx_eff if use_ctx else question
    folded_eff = _fold(eff)
    q_tokens = {tok for tok in folded_eff.split() if len(tok) >= 2}
    detected_cats = {cat for cat, pat in _CATEGORY_CUES if pat.search(folded_eff)}
    boosted = _expand_visual_categories({str(c) for c in (requested_categories or ()) if c} or detected_cats)
    scored = []
    for item in items:
        score = _score_entry(item, folded_eff, q_tokens, boosted)
        if score >= 2.2:
            scored.append((score, item))
    if _is_broad_school_request(folded_eff, boosted) and len(scored) < limit:
        existing_ids = {pair[1].get("id") for pair in scored}
        for cat in ("campus_xuanthuy", "campus_hoalac", "clubs_events", "labs_research"):
            for item in items:
                if item.get("category") == cat and item.get("id") not in existing_ids:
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
