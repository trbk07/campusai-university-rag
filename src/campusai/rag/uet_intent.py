"""Semantic intent routing, language detection, and corpus-driven entity extraction."""
from __future__ import annotations

from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
import math
import re
import unicodedata


_WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)

# Semantic prototypes for bilingual Vietnamese (accented/unaccented/slang) + English.
# Vector similarity over word n-grams and character 3/4-grams allows typos and paraphrases.
_META_PROTOTYPES: dict[str, tuple[str, ...]] = {
    "greeting": (
        "hi hello hey alo xin chao chao ban chao ad chao bot moi nguoi oi",
        "good morning good afternoon good evening hi there hello assistant",
    ),
    "thanks": (
        "cam on nha cam on nhieu cam on ban ad rat huu ich tuyet voi",
        "thanks thank you thank you so much thx tks appreciate it",
    ),
    "goodbye": (
        "tam biet tam biet bot nhe bai bai hen gap lai chao tam biet",
        "bye goodbye see you see you later good night",
    ),
    "acknowledgment": (
        "ok oke okie oke nhe ok nha ok ban ok ad u um vang da a the a hieu roi ro roi hay qua tuyet voi dung roi nhe",
        "ok okay got it understood i see alright sounds good cool nice great sure",
    ),
    "vague_chat": (
        "cho minh hoi chut hoi ti nhe tu van giup minh voi minh khong biet hoi gi noi chuyen chut di ha la sao gi co oi ban oi",
        "minh dang phan van qua muon hoi mot chut xem sao giup voi dao nay sao roi the nao",
        "can i ask something help me check something i have a question not sure what to ask hey there what",
    ),
    "capability": (
        "bot nay giup minh duoc gi the ban lam duoc gi ho tro nhung gi chuc nang",
        "huong dan su dung campusai co the tra cuu thong tin gi",
        "what can you do how can you help me what features do you have",
    ),
    "affiliation": (
        "day la trang chinh thuc cua truong a khong phai trang chinh thuc cua truong ha",
        "web nay co phai cong tuyen sinh chinh thuc cua uet khong du an sinh vien hay nha truong",
        "trang nay la cua truong hay ben ngoai lam chatbot chinh thuc cua dai hoc cong nghe",
        "is this the official uet admissions website portal unofficial student project",
    ),
    "author": (
        "ai la tac gia tao ra chatbot nay vay ai lam ra con bot nay",
        "chatbot nay do ai phat trien thuc hien viet code thiet ke xay dung",
        "nguoi sang lap sinh vien nao lam tro ly ao campusai",
        "who built developed created programmed made authored this chatbot bot assistant",
    ),
    "private_submission": (
        "gui can cuoc cong dan cccd hoc ba giay to ca nhan cho chatbot luu ho nop ho",
        "upload personal id transcript documents to this bot submit application on my behalf",
    ),
    "outside_scope": (
        "truong dai hoc bach khoa ha noi kinh te quoc dan ngoai thuong buu chinh vien thong fpt hust neu FTU PTIT",
        "tuyen sinh sau dai hoc thac si tien si cao hoc master phd graduate",
        "thoi tiet hom nay bong da nau an viet code bai tap toan",
        "graduate master phd admissions at another university weather forecast",
    ),
}

_TOPIC_PROTOTYPES: dict[str, tuple[str, ...]] = {
    "cutoff": (
        "diem chuan diem trung tuyen nganh lay bao nhieu diem may diem dau vao nam nay",
        "dime chuan nganh khoa hoc may tinh cong nghe thong tin la may diem trung tuyen",
        "co chac do khong diem thi to hop A00 A01 D01 D07 xep hang diem",
        "admission cutoff score benchmark points required for major",
    ),
    "entry_threshold": (
        "nguong bao dam chat luong dau vao diem san toi thieu xet tuyen",
        "entry threshold minimum score requirement floor score",
    ),
    "tuition": (
        "hoc phi mot nam bao nhieu tien chi phi hoc tap dong bao nhieu nam hoc",
        "tuition fee cost per academic year how much to study",
    ),
    "scholarships": (
        "hoc bong chinh sach ho tro tai chinh cho sinh vien moi nhap hoc mien giam hoc phi nghi dinh 179",
        "sinh vien moi nhap hoc duoc ho tro tai chinh gi quy hoc bong khuyen khich hoc tap",
        "financial aid scholarship grant tuition support freshmen",
    ),
    "programmes": (
        "dao tao nhung nganh nao danh sach cac nganh chi tieu so luong tuyen sinh ma nganh",
        "what majors programmes offered admission quota catalogue",
    ),
    "methods": (
        "phuong thuc xet tuyen xet tuyen bang cach nao to hop mon quy doi cong diem ielts toefl sat hsa tsa",
        "admissions methods criteria IELTS conversion bonus points HSA SAT",
    ),
    "enrolment": (
        "ho so nhap hoc can giay to gi minh chung nop o dau studenthub thoi han nhap hoc",
        "enrolment documents required where to submit studenthub deadline",
    ),
    "applications": (
        "cong nop ho so dang ky xet tuyen truc tuyen dkytuyensinh le phi ma truong",
        "online application portal registration fee school code deadline",
    ),
    "contact": (
        "so dien thoai can bo tu van tuyen sinh uet hotline phong dao tao email dia chi lien he",
        "admissions office phone number hotline advisor contact email address UET",
    ),
    "hsa_exam": (
        "lich thi hsa danh gia nang luc dhqghn du kien to chuc bao gio khi nao cau truc de an",
        "HSA exam schedule date structure provisional plan VNU",
    ),
}

_FALLBACK_PROGRAMMES: tuple[tuple[str, str], ...] = (
    ("CN1", "Công nghệ thông tin"),
    ("CN2", "Kỹ thuật máy tính"),
    ("CN3", "Vật lý kỹ thuật"),
    ("CN4", "Cơ kỹ thuật"),
    ("CN5", "Công nghệ kỹ thuật xây dựng"),
    ("CN6", "Công nghệ kỹ thuật cơ điện tử"),
    ("CN7", "Công nghệ hàng không vũ trụ"),
    ("CN8", "Khoa học máy tính"),
    ("CN9", "Kỹ thuật điện tử - viễn thông"),
    ("CN10", "Công nghệ nông nghiệp"),
    ("CN11", "Kỹ thuật điều khiển và tự động hóa"),
    ("CN12", "Trí tuệ nhân tạo"),
    ("CN13", "Kỹ thuật năng lượng"),
    ("CN14", "Hệ thống thông tin"),
    ("CN15", "Mạng máy tính và truyền thông dữ liệu"),
    ("CN16", "Công nghệ sinh học"),
    ("CN17", "Thiết kế công nghiệp và đồ họa"),
    ("CN18", "Công nghệ vật liệu"),
    ("CN19", "Khoa học dữ liệu"),
    ("CN20", "Kỹ thuật robot"),
)

_VI_UNAMBIGUOUS_RE = re.compile(
    r"\b(?:khong|nhung|bao nhieu|nganh|hoc|diem|chuan|tuyen|cua|minh|nha|duoc|"
    r"chao|cam|chac|truot|giup|gi|dau|nao|gio|ad|cntt|khmt|ktmt|khdl|httt|"
    r"ttnt|dtvt|bn|bnh|bnhiu|nam|tam|biet|nhe|vay|tac|gia|sinh|vien|dien|thoai|"
    r"can|bo|tu|van|dime|du|kien|lich|thi|con|phi|chi|tieu|nguong|nhap|ho|so)\b"
)
_EN_STRONG_RE = re.compile(
    r"\b(?:what|which|how|when|where|who|whom|whose|can|could|does|did|is|are|was|were|"
    r"tuition|fee|fees|admission|admissions|score|scores|cutoff|cutoffs|major|majors|"
    r"programme|programmes|program|scholarship|scholarships|requirement|requirements|"
    r"eligible|eligibility|hello|hi|hey|thanks|thank|bye|goodbye|help|author|creator|"
    r"developer|built|developed|created|made|chatbot|assistant|contact|hotline)\b"
)


def fold_text(text: str) -> str:
    """Fold Unicode Vietnamese accents and 'đ' to lowercase ASCII tokens."""
    normalized = unicodedata.normalize("NFD", str(text).casefold()).replace("đ", "d")
    stripped = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return " ".join(_WORD_RE.findall(stripped))


def is_english_query(question: str) -> bool:
    """Detect English queries cleanly without failing on ASCII Vietnamese shorthand."""
    if re.search(r"[^\x00-\x7f]", question):
        return False
    lowered = f" {question.lower()} "
    if _VI_UNAMBIGUOUS_RE.search(lowered):
        return False
    return bool(_EN_STRONG_RE.search(lowered))


def _extract_features(text: str) -> Counter[str]:
    """Build weighted word unigrams, word bigrams, and character 3/4-gram features."""
    folded = fold_text(text)
    words = folded.split()
    feats: Counter[str] = Counter()
    for word in words:
        feats[f"w:{word}"] += 1.6
        padded = f"<{word}>"
        if len(padded) >= 3:
            for n in (3, 4):
                if len(padded) >= n:
                    for i in range(len(padded) - n + 1):
                        feats[f"c{n}:{padded[i:i+n]}"] += 0.7
    for i in range(len(words) - 1):
        feats[f"bg:{words[i]}_{words[i+1]}"] += 2.0
    return feats


class SemanticIntentRouter:
    """TF-IDF cosine intent classifier over bilingual prototypes."""

    def __init__(self, prototypes: dict[str, tuple[str, ...]]) -> None:
        doc_tf: list[tuple[str, Counter[str]]] = []
        df: Counter[str] = Counter()
        for label, texts in prototypes.items():
            combined = " ".join(texts)
            tf = _extract_features(combined)
            doc_tf.append((label, tf))
            for feat in tf:
                df[feat] += 1
        n_docs = len(doc_tf)
        self.idf: dict[str, float] = {
            feat: math.log((n_docs + 1.0) / (freq + 1.0)) + 1.0
            for feat, freq in df.items()
        }
        self.vectors: dict[str, tuple[dict[str, float], float]] = {}
        for label, tf in doc_tf:
            vec = {feat: count * self.idf[feat] for feat, count in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self.vectors[label] = (vec, norm)

    def score_all(self, query: str) -> dict[str, float]:
        q_tf = _extract_features(query)
        q_vec = {feat: count * self.idf.get(feat, 1.0) for feat, count in q_tf.items()}
        q_norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
        scores: dict[str, float] = {}
        for label, (vec, norm) in self.vectors.items():
            dot = sum(val * vec[feat] for feat, val in q_vec.items() if feat in vec)
            scores[label] = dot / (q_norm * norm)
        return scores


@lru_cache(maxsize=1)
def get_intent_router() -> SemanticIntentRouter:
    all_prototypes = {**_META_PROTOTYPES, **_TOPIC_PROTOTYPES}
    return SemanticIntentRouter(all_prototypes)


def classify_semantic_intent(question: str, *, has_programme: bool = False, has_year: bool = False) -> dict:
    """Classify conversational meta intent vs admissions topic using vector cosine scores."""
    router = get_intent_router()
    scores = router.score_all(question)
    meta_scores = {k: scores[k] for k in _META_PROTOTYPES}
    topic_scores = {k: scores[k] for k in _TOPIC_PROTOTYPES}
    best_meta, best_meta_score = max(meta_scores.items(), key=lambda kv: kv[1])
    best_topic, best_topic_score = max(topic_scores.items(), key=lambda kv: kv[1])

    folded = fold_text(question)
    words = folded.split()

    # Author vs admissions staff disambiguation using semantic margins + entity signals:
    # Author queries score clearly higher on creator/chatbot semantics than UET staff/hotline.
    is_author = (
        best_meta == "author"
        and best_meta_score >= 0.11
        and best_meta_score > topic_scores["contact"] + 0.015
        and best_topic_score < 0.22
        and not has_programme
        and not has_year
    )
    if is_author:
        return {"kind": "meta", "intent": "author", "scores": scores}

    if (
        best_meta == "affiliation"
        and best_meta_score >= 0.14
        and best_meta_score > best_topic_score + 0.02
        and re.search(r"\b(?:chinh thuc|cua truong|cua uet|cong thong tin|nha truong|official|affiliated|unofficial)\b", folded)
    ):
        return {"kind": "meta", "intent": "affiliation", "scores": scores}

    # Private document submission & clear out-of-scope domains
    if best_meta == "private_submission" and best_meta_score >= 0.14 and best_meta_score > best_topic_score:
        return {"kind": "meta", "intent": "private_submission", "scores": scores}
    if best_meta == "outside_scope" and best_meta_score >= 0.12 and best_meta_score > best_topic_score + 0.02:
        # Guard against "UET" queries accidentally hitting outside_scope
        if "uet" not in words and "cong nghe" not in folded and "dhcn" not in words:
            return {"kind": "meta", "intent": "outside_scope", "scores": scores}

    # Prefer capability explanation when capability intent is genuinely active alongside vague chat
    if (
        best_meta == "vague_chat"
        and meta_scores["capability"] >= 0.12
        and meta_scores["capability"] >= best_meta_score - 0.06
        and not has_programme
        and not has_year
    ):
        return {"kind": "meta", "intent": "capability", "scores": scores}

    # Pure social / acknowledgment / vague conversational turns never carry substantive programme or year queries
    if best_meta in {"greeting", "thanks", "goodbye", "acknowledgment", "vague_chat", "capability"}:
        if not has_programme and not has_year:
            is_short_social = len(words) <= 7 and best_meta_score >= 0.11 and best_meta_score >= best_topic_score
            is_strong_social = best_meta_score >= 0.15 and best_meta_score > best_topic_score + 0.025
            if is_short_social or is_strong_social:
                return {"kind": "meta", "intent": best_meta, "scores": scores}

    return {"kind": "admissions", "intent": best_topic if best_topic_score >= 0.10 else None, "scores": scores}


def extract_corpus_programmes(items: list[dict] | None) -> tuple[tuple[str, str], ...]:
    """Discover (code, official_name) pairs dynamically from the active index items."""
    by_code: dict[str, str] = {}
    if items:
        code_re = re.compile(r"(?:Mã xét tuyển|Mã tuyển sinh)\s*:\s*(CN\d+[A-Z0-9]*)", re.I)
        name_re = re.compile(
            r"(?:Ngành đào tạo|Tên ngành xét tuyển|Ngành/chương trình|Tên ngành)\s*:\s*([^|\n]+)"
        )
        for item in items:
            content = item.get("content", "")
            c_match = code_re.search(content)
            n_match = name_re.search(content)
            if c_match and n_match:
                code = c_match.group(1).upper()
                name = n_match.group(1).strip().rstrip(" .")
                if code not in by_code or len(name) > len(by_code[code]):
                    by_code[code] = name
    for code, default_name in _FALLBACK_PROGRAMMES:
        by_code.setdefault(code, default_name)
    return tuple(sorted(by_code.items(), key=lambda kv: -len(kv[1])))


def fuzzy_find_programme(query: str, programmes: tuple[tuple[str, str], ...]) -> str:
    """Match a programme name with diacritics-folding and light typo tolerance."""
    folded = fold_text(query)
    if not folded:
        return ""
    tokens = folded.split()
    best_label = ""
    best_score = 0.0
    for _code, label in programmes:
        target = fold_text(label)
        if not target:
            continue
        if re.search(rf"\b{re.escape(target)}\b", folded):
            return "ngành " + label
        t_len = len(target.split())
        if len(tokens) < max(2, t_len - 1):
            continue
        for window in range(max(2, t_len - 1), min(len(tokens), t_len + 1) + 1):
            for idx in range(len(tokens) - window + 1):
                span = " ".join(tokens[idx:idx + window])
                ratio = SequenceMatcher(None, span, target).ratio()
                if ratio >= 0.84 and ratio > best_score:
                    best_score = ratio
                    best_label = label
    return ("ngành " + best_label) if best_label else ""
