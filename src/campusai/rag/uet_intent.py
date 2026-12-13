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
        "day la trang web chinh thuc cua truong a khong phai trang chinh thuc cua truong ha",
        "web nay co phai cong tuyen sinh chinh thuc cua uet khong du an sinh vien hay nha truong",
        "trang nay chatbot nay la cua truong hay ben ngoai lam cong thong tin dai hoc cong nghe",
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
    "banter": (
        "haha dua ti thoi troll ban chut cho vui ke chuyen cuoi di noi chuyen man len",
        "bot thong minh ghe tra loi dinh qua xin xo hay qua gioi that cute ngoan muot qua",
        "hom nay met moi qua lo qua stress on thi so rot dai hoc buon qua hoi hop run cam cap an ui",
        "he lo bro oi nay ranh hong ne choi vui an com chua hom nay an gi ngon ngu ngon nha",
        "tell me a joke just kidding you are smart funny awesome stressed tired worried",
    ),
    "campus_explore": (
        "khuon vien co so vat chat toa nha e3 nha g2 hoa lac xuan thuy giang duong xem anh truong",
        "cau lac bo clb doi song sinh vien hoat dong sinh vien chao tan doan hoi ngay hoi viec lam job fair",
        "phong thi nghiem lab nhom nghien cuu khoa cntt dien tu vien thong co hoc ky thuat hang khong vu tru",
        "ky tuc xa my dinh doi song noi tru hinh anh truong dai hoc cong nghe uet review kham pha",
        "campus facilities student life clubs research labs faculty overview photos pictures dormitory",
    ),
    "outside_scope": (
        "truong dai hoc bach khoa ha noi kinh te quoc dan ngoai thuong buu chinh vien thong fpt hust neu FTU PTIT",
        "tuyen sinh sau dai hoc thac si tien si cao hoc master phd graduate",
        "thoi tiet hom nay troi co mua khong troi nang nhiet do du bao thoi tiet ha noi",
        "gia vang hom nay bao nhieu ty gia ngoai te do la gia xang chung khoan xo so bong da world cup",
        "gold price stock market exchange rate lottery football match movie recipe",
        "graduate master phd admissions at another university weather forecast error 404",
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
        "hoc bong chinh sach ho tro tai chinh mien giam hoc phi nghi dinh 179 quy hoc bong khuyen khich hoc tap",
        "ho tro tai chinh sinh vien moi nhap hoc hoc bong chinh phu nghi dinh",
        "financial aid scholarship grant tuition support",
    ),
    "programmes": (
        "dao tao nhung nganh nao danh sach cac nganh chi tieu so luong tuyen sinh ma nganh",
        "tuyen tat ca bao nhieu nganh may nganh dai hoc chinh quy dia diem dao tao co so hoc tap o dau de an tuyen sinh",
        "what majors programmes offered admission quota catalogue",
    ),
    "methods": (
        "phuong thuc xet tuyen tuyen thang hsg hoc sinh gioi xet tuyen bang cach nao to hop mon quy doi cong diem ielts toefl sat hsa",
        "admissions methods criteria IELTS TOEFL SAT HSA scores conversion bonus points",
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
        "lich thi hsa danh gia nang luc dhqghn phuong an thi du kien to chuc bao gio khi nao cau truc de an",
        "HSA exam schedule date structure provisional plan VNU",
    ),
}

_FALLBACK_PROGRAMMES: tuple[tuple[str, str], ...] = (
    ("CN1", "Công nghệ thông tin"),
    ("CN2", "Kỹ thuật máy tính"),
    ("CN3", "Vật lý kỹ thuật"),
    ("CN4", "Cơ kỹ thuật"),
    ("CN5", "Kỹ thuật xây dựng"),
    ("CN6", "Kỹ thuật cơ điện tử"),
    ("CN7", "Kỹ thuật không gian"),
    ("CN8", "Khoa học máy tính"),
    ("CN9", "Kỹ thuật điện tử - viễn thông"),
    ("CN10", "Công nghệ nông nghiệp"),
    ("CN11", "Kỹ thuật điều khiển và tự động hóa"),
    ("CN12", "Trí tuệ nhân tạo"),
    ("CN13", "Kỹ thuật năng lượng"),
    ("CN14", "Hệ thống thông tin"),
    ("CN15", "Mạng máy tính và truyền thông dữ liệu"),
    ("CN17", "Kỹ thuật Robot"),
    ("CN18", "Thiết kế công nghiệp và Đồ họa"),
    ("CN19", "Kỹ thuật vật liệu"),
    ("CN20", "Khoa học dữ liệu"),
    ("CN21", "Công nghệ sinh học"),
)

_VI_UNAMBIGUOUS_RE = re.compile(
    r"\b(?:khong|ko|k0|nhung|bao nhieu|nhieu|nhiu|nganh|diem|chuan|tuyen|xet|cua|minh|nha|duoc|"
    r"chao|cam|chac|truot|giup|gi|dau|nao|gio|ad|cntt|khmt|ktmt|khdl|httt|"
    r"ttnt|dtvt|bn|bnh|bnhiu|dime|nguong|nhap|vay|nhe|thpt|dhcn|dhqghn|hsg|thi|"
    r"nam\s+20\d{2}|co\s+(?:xet|nhan|tinh|dung|lay|ap\s+dung|thi|hoc|diem)|"
    r"hoc\s+(?:phi|bong|ba|sinh|luc|nganh)|dai\s+hoc|"
    r"can bo|tu van|hoc phi|chi tieu|du kien|lich thi|ho so|tac gia|sinh vien|dien thoai|tam biet)\b"
)
_EN_INTERROGATIVE_FRAME_RE = re.compile(
    r"^\s*(?:what|which|how|when|where|who|can|could|does|do|did|is|are|was|were|will|would|tell|please|explain)\b"
)
_VI_CLAUSE_GUARD_RE = re.compile(
    r"\b(?:(?<!hang\s)khong(?!\s+gian\b)|ko|k0|bao nhieu|nhieu|nhiu|may\s+(?:diem|nganh|nam)|nao|gi|cua|minh|em|toi|duoc|cho|hoi|giup|"
    r"(?<!nhat\s)ban(?!\s+dan\b)|(?<!thi\s)truong|thi(?!\s+truong\b)|"
    r"nam\s+20\d{2}|nam\s+nay|hoc phi|diem chuan|chi tieu|xet tuyen|tuyen sinh|the nao|ra sao|nha|nhe|vay)\b"
)
_VI_NON_MAJOR_IN_SPAN_RE = re.compile(
    r"\b(?:nay|nao|gi|bao nhieu|nhieu|nhiu|may(?!\s+tinh\b)|diem|hoc phi|chi tieu|diem chuan|nguong|"
    r"xet tuyen|tuyen sinh|co|la|duoc|(?<!hang\s)khong(?!\s+gian\b)|ko|k0|lay|nop|"
    r"thi(?!\s+truong\b)|nhap hoc|ho so|the nao|ra sao|o dau|nam\s+20\d{2}|nam\s+nay|"
    r"nha|nhe|vay|em|minh|toi|cho|hoi|giup|cua|tai|o)\b"
)
_EN_STRONG_RE = re.compile(
    r"\b(?:what|which|how|when|where|who|whom|whose|can|could|does|did|is|are|was|were|"
    r"tuition|fee|fees|admission|admissions|score|scores|cutoff|cutoffs|major|majors|"
    r"programme|programmes|program|scholarship|scholarships|requirement|requirements|"
    r"eligible|eligibility|hello|hi|hey|thanks|thank|bye|goodbye|help|author|creator|"
    r"developer|built|developed|created|made|chatbot|assistant|contact|hotline|"
    r"explain|use|uses|using|valid|validity|convert|conversion|bonus|apply|applicable|"
    r"undergraduate|academic|year|please|offer|offers|annual|tell|about|"
    r"quotas?|seats?|thresholds?|entry|documents?|enrol?lments?|methods?|certificates?|deadlines?|"
    r"accepts?|takes?|recogni[sz]es?|many|much|have|needs?|requires?|provides?|"
    r"i\s+(?:want|need|would|will|won't|don't|do\s+not)|for\s+(?:me|us))\b"
)


_SMART_PUNCT_TRANS = str.maketrans({
    "’": "'",
    "‘": "'",
    "ʼ": "'",
    "`": "'",
    "“": '"',
    "”": '"',
    "„": '"',
    "–": "-",
    "—": "-",
    "−": "-",
    "\u00a0": " ",
})
_VI_DIACRITIC_RE = re.compile(
    r"[àáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵđ]",
    re.IGNORECASE,
)


def normalize_smart_punctuation(text: str) -> str:
    """Normalize typographic apostrophes, quotes, dashes, and NBSP to plain ASCII punctuation."""
    return str(text).translate(_SMART_PUNCT_TRANS)


def fold_text(text: str) -> str:
    """Fold Unicode Vietnamese accents and 'đ' to lowercase ASCII tokens."""
    normalized = unicodedata.normalize("NFD", str(text).casefold()).replace("đ", "d")
    stripped = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return " ".join(_WORD_RE.findall(stripped))


def _strip_embedded_vi_programme_spans(text: str) -> str:
    """Remove embedded Vietnamese major-name spans like 'ngành ... (CN1)' or 'ngành <major>' before language checks."""
    stripped = re.sub(
        r"\bng[àa]nh\s+[^?.!,;()]{1,140}\(\s*CN\d+[A-Z0-9]*\s*\)",
        " ",
        text,
        flags=re.IGNORECASE,
    )

    def _replace_uncoded_major(match: re.Match[str]) -> str:
        folded_span = fold_text(match.group(1))
        if not folded_span:
            return match.group(0)
        if _VI_CLAUSE_GUARD_RE.search(folded_span) or _VI_NON_MAJOR_IN_SPAN_RE.search(folded_span):
            return match.group(0)
        if re.fullmatch(r"cn\d+[a-z0-9]*", folded_span) or len(folded_span.split()) >= 2:
            return " "
        return match.group(0)

    return re.sub(
        r"\bng[àa]nh\s+([^?.!,;()]{1,140}?)(?=\s+(?:in|for|at|with|this|next|from|on|by|during)\b|\s*[?.!,;]|$)",
        _replace_uncoded_major,
        stripped,
        flags=re.IGNORECASE,
    )


def is_english_query(question: str) -> bool:
    """Detect English queries cleanly without failing on smart typography or ASCII Vietnamese shorthand."""
    plain = unicodedata.normalize("NFC", normalize_smart_punctuation(question))
    lowered = f" {plain.lower()} "
    if _VI_DIACRITIC_RE.search(plain):
        stripped_plain = _strip_embedded_vi_programme_spans(plain)
        folded_lower = f" {fold_text(stripped_plain)} "
        if _VI_CLAUSE_GUARD_RE.search(folded_lower):
            return False
        if not _VI_DIACRITIC_RE.search(stripped_plain) and not _VI_UNAMBIGUOUS_RE.search(folded_lower):
            return bool(_EN_INTERROGATIVE_FRAME_RE.match(plain.lower()) and len(_EN_STRONG_RE.findall(lowered)) >= 2)
        if (
            _EN_INTERROGATIVE_FRAME_RE.match(plain.lower())
            and len(_EN_STRONG_RE.findall(lowered)) >= 3
        ):
            return True
        return False
    if _VI_UNAMBIGUOUS_RE.search(lowered):
        return False
    return bool(_EN_STRONG_RE.search(lowered))


def clear_turn_language(text: str) -> str | None:
    """Use existing language cues, leaving ambiguous short turns to the planner."""
    plain = normalize_smart_punctuation(text)
    if is_english_query(plain):
        return "en"
    if _VI_DIACRITIC_RE.search(plain) or _VI_UNAMBIGUOUS_RE.search(plain.lower()):
        return "vi"
    return None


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


_AFFILIATION_SUBJECT_RE = re.compile(
    r"\b(?:campus\s*ai|dich\s+vu|trang(?:\s+web)?|web(?:site)?|cong\s+thong\s+tin|portal|chat\s*bot|bot|"
    r"tro\s+ly|du\s+an|he\s+thong|site|app|assistant|project|ben\s+ngoai|sinh\s+vien|"
    r"affiliated|unofficial|day\s+(?:la|co\s+phai)|is\s+this|are\s+you)\b"
)
_PORTAL_BOT_REFERENT_RE = re.compile(
    r"\b(?:campus\s*ai|dich\s+vu|trang(?:\s+(?:web|nay|chinh\s+thuc|chu|cua\s+truong))?|web(?:site)?(?:\s+(?:nay|chinh\s+thuc))?|cong\s+thong\s+tin(?:\s+nay)?|"
    r"cong\s+chinh\s+thuc|"
    r"chat\s*bot|bot\b|tro\s+ly(?:\s+(?:ao|nay))?|du\s+an\s+sinh\s+vien|unofficial|"
    r"this\s+(?:website|site|portal|chatbot|bot|assistant)|cua\s+truong\s+hay\s+ben\s+ngoai)\b"
)
_DATA_ANNOUNCEMENT_REFERENT_RE = re.compile(
    r"\b(?:so\s+lieu|diem\s+(?:chuan|san|trung\s+tuyen)|hoc\s+phi|chi\s+tieu|thong\s+bao|"
    r"lich\s+thi|de\s+an|ke\s+hoach|ket\s+qua|quy\s+che|chinh\s+sach|chuong\s+trinh)\b"
)
_ADMISSIONS_METRIC_RE = re.compile(
    r"\b(?:diem\s+chuan|diem\s+trung\s+tuyen|hoc\s+phi|chi\s+tieu|nguong|diem\s+san|"
    r"hoc\s+bong|ielts|toefl|sat|hsa|ho\s+so\s+nhap\s+hoc|ma\s+nganh|ma\s+truong)\b"
)
_PROGRAMME_CODE_RE = re.compile(r"\bcn\d+\b")
_ADMISSIONS_PROCESS_CUE_RE = re.compile(
    r"\b(?:tuyen sinh|xet tuyen|du tuyen|nhap hoc|ho so tuyen sinh|phuong thuc tuyen|nguyen vong|"
    r"tuyen thang|trung tuyen|dkytuyensinh|studenthub|"
    r"admissions?|cutoffs?|tuition|scholarships?|quotas?|enrol?lments?|"
    r"(?:school|university|programme|program) code|application (?:portal|deadline|fee))\b"
)
_ADMISSIONS_ARTIFACT_RE = re.compile(
    r"\b(?:lich\s+thi|de\s+an|phuong\s+an|ke\s+hoach|thong\s+bao|diem\s+chuan|"
    r"chi\s+tieu|ket\s+qua|quy\s+che|ban\s+hanh)\b"
)
_CONVERSATIONAL_OPENER_RE = re.compile(
    r"^\s*(?:tien(?:\s+cho)?|cho(?:\s+(?:minh|em|toi))?|ad\s+oi|ban\s+oi|xin\s+hoi)"
    r"(?:\s+(?:minh|em|toi))?(?:\s+(?:hoi|xin\s+hoi))?\s+"
)
_OOS_TOPIC_CUES_RE = re.compile(
    r"\b(?:gia\s+vang|chung\s+khoan|ty\s+gia|ngoai\s+te|xo\s+so|gia\s+xang|bitcoin|crypto|"
    r"thoi\s+tiet|du\s+bao\s+thoi\s+tiet|troi\s+co\s+mua\s+khong|bong\s+da|world\s+cup|"
    r"loi\s+404|gold\s+price|stock\s+market|exchange\s+rate|weather\s+forecast|how\s+to\s+cook)\b"
)
_TASK_REFUSAL_CUE_RE = re.compile(
    r"\b(?:viet\s+(?:(?:cho|ho|giup)\s+(?:minh|em|toi|t|anh|chi)\s+)?(?:full\s+)?(?:code|chuong\s+trinh|bai\s+tap|van|essay|web(?:site)?|app)|"
    r"code\s+(?:cho|ho|giup)|"
    r"lam\s+ho\s+bai(?:\s+tap)?|giai\s+ho\s+bai|tao\s+(?:anh|hinh)|ve\s+anh|"
    r"write\s+(?:me\s+)?(?:full\s+)?(?:code|a\s+program|an\s+essay)|generate\s+(?:image|picture|code)|do\s+my\s+homework)\b"
)
_CAREER_ADVISORY_CUE_RE = re.compile(
    r"\b(?:ra\s+(?:truong\s+)?lam\s+gi|lam\s+(?:nghe|viec|vi\s+tri)\s+(?:gi|nao)|dinh\s+huong\s+nghe\s+nghiep|"
    r"nghe\s+nghiep|lo\s+trinh\s+hoc|co\s+hoi\s+nghe\s+nghiep|tuong\s+lai\s+nganh|"
    r"(?:bi\s+)?ai\s+thay\s+the|thay\s+the\s+het|cai\s+nao\s+ngon\s+hon|ngon\s+hon|"
    r"thich\s+(?:lam\s+|phat\s+trien\s+|thiet\s+ke\s+)?(?:san\s+pham|game|lap\s+trinh|ai|du\s+lieu|robot|web|app|phan\s+mem)|"
    r"(?:khong|ko|chua)\s+gioi\s+toan|yeu\s+toan|"
    r"so\s+(?:toan|code|lap\s+trinh|hoc\s+toan|khong\s+theo\s+duoc|bi\s+duoi)|"
    r"(?:co\s+|xin\s+)?loi\s+khuyen(?:\s+gi)?|tu\s+van\s+(?:chon\s+nganh|dinh\s+huong|nghe)|"
    r"nen\s+(?:hoc|chon)\s+(?:nganh|cn\d+)|chon\s+nganh|phu\s+hop\s+voi\s+nganh|chuyen\s+nganh\s+nao|career\s+path|job\s+prospects)\b"
)
_STUDY_TOOL_CUE_RE = re.compile(
    r"\b(?:laptops?|macbooks?|macos|windows|linux|he dieu hanh|may tinh xach tay|cau hinh (?:may|toi thieu)|"
    r"(?:cai|dung|tai|chon|can) phan mem|phan mem (?:gi|nao|de|hoc|lap trinh|tot nhat)|"
    r"software(?! engineering\b))\b"
)
_PROGRAMME_CURRICULUM_CUE_RE = re.compile(r"\bhoc (?:nhung )?(?:mon )?(?:gi|nao)\b")
_GENERAL_KNOWLEDGE_CUE_RE = re.compile(
    r"(?:^\s*(?:(?:tinh|cho\s+(?:minh|em|toi)\s+hoi|do\s+ban)\s+(?:giup|ho|minh|xem)?\s*)?"
    r"[-+]?\d+(?:[.,]\d+)?(?:\s*[+\-*/×÷^=]\s*[-+]?\d*(?:[.,]\d+)?)+"
    r"(?:\s*(?:(?:ra|duoc|ket\s+qua|bang|la)\s+)?(?:may|bao\s+nhieu|gi)?(?:\s*(?:the|vay|nhi|nhe|nha|a|oi|ban|voi|giup|minh|ad|bro))*)?\s*\??\s*$|"
    r"\b(?:co\s+may\s+(?:chan|mat|canh|ngay|thang)|(?:la\s+gi|viet\s+tat\s+cua\s+gi|giai\s+thich\s+(?:thuat\s+toan|khai\s+niem)|how\s+does\s+\w+\s+work)\b))"
)
_NON_UNDERGRAD_UET_RE = re.compile(
    r"\b(?:(?:tien\s+phong|gia\s+(?:phong|thue))\s*(?:ky\s+tuc\s+xa|ktx)|"
    r"(?:ky\s+tuc\s+xa|ktx)\s+.*\b(?:bao\s+nhieu|may\s+trieu|tien\s+phong)\b|"
    r"vua\s+hoc\s+vua\s+lam|vua\s+lam\s+vua\s+hoc|lien\s+thong|dao\s+tao\s+tu\s+xa|tu\s+xa|"
    r"van\s+bang\s+(?:2|hai)|tai\s+chuc|cao\s+hoc|thac\s+si|tien\s+si|sau\s+dai\s+hoc|nghien\s+cuu\s+sinh|"
    r"part\s*time|distance\s+learning|second\s+degree|master|phd|graduate\s+admissions?)\b"
)
_BANTER_CUE_RE = re.compile(
    r"\b(?:thong\s+minh|dinh\s+qua|xinh|ngoan|cute|gioi\s+(?:qua|ghe|that)|hay\s+(?:qua|ghe)|"
    r"muot\s+(?:du|qua|ghe|the)|ai\s+hay\s+nguoi|nguoi\s+that|go\s+phim|buon\s+ngu|"
    r"troll|dua\s+(?:thoi|ti|chut)|gion\s+(?:thoi|ti|chut)|choc\s+thoi|ke\s+chuyen\s+cuoi|chuyen\s+dua|tau\s+hai|man\s+(?:qua|len)|"
    r"ngao|bot\s+ga|stress|ap\s+luc|met\s+(?:moi|qua|ghe)|buon\s+(?:qua|ghe)|hoi\s+hop|"
    r"so\s+(?:truot|rot)|lo\s+(?:qua|lang)|thay\s+lo|(?:khong|ko)\s+du\s+gioi|tu\s+ti|an\s+com\s+chua|hom\s+nay\s+an\s+gi|2\s+2\s+bang\s+may|"
    r"nguoi\s+ngoai\s+hanh\s+tinh|dep\s+trai|xinh\s+gai|"
    r"ngu\s+ngon|chao\s+buoi\s+toi|bro\b|bestie\b|"
    r"dong\s+vien|co\s+vu|tiep\s+suc|chuc\s+(?:minh|em|toi)\s+thi|"
    r"joke|kidding|funny|awesome|stressed|worried|tired|smart\s+bot)\b"
)
_CAMPUS_EXPLORE_RE = re.compile(
    r"\b(?:khuon\s+vien|co\s+so\s+vat\s+chat|toa\s+nha\s+e3|nha\s+g2|giang\s+duong|"
    r"cau\s+lac\s+bo|clb|doi\s+song\s+sinh\s+vien|hoat\s+dong\s+sinh\s+vien|"
    r"phong\s+thi\s+nghiem|phong\s+nghien\s+cuu|nhom\s+nghien\s+cuu|trung\s+tam\s+nghien\s+cuu|lab\b|robotics|ngay\s+hoi\s+viec\s+lam|job\s+fair|"
    r"chao\s+tan|ky\s+tuc\s+xa|ktx|doan\s+thanh\s+nien|hoi\s+sinh\s+vien|"
    r"hieu\s+truong|pho\s+hieu\s+truong|ban\s+giam\s+hieu|hoi\s+dong\s+truong|co\s+cau\s+to\s+chuc|lanh\s+dao|"
    r"thay\s+co|giang\s+vien|nha\s+giao|giao\s+su|pho\s+giao\s+su|ban\s+chu\s+nhiem|vien\s+tri\s+tue\s+nhan\s+tao|"
    r"can\s+bo(?!\s+tu\s+van)|"
    r"hinh\s+anh|xem\s+anh|co\s+anh|anh\s+(?:chup\s+toa\s+nao|cai\s+lab|thiet\s+bi|minh\s+hoa)|chu\s+thich\s+goc|review\s+(?:truong|uet|hoa\s+lac)|kham\s+pha|"
    r"gioi\s+thieu\s+(?:ve\s+)?(?:truong|uet|khoa|vien)|tim\s+hieu\s+(?:ve\s+)?(?:truong|uet|khoa|vien))\b"
)
_AUTHOR_CUE_RE = re.compile(
    r"\b(?:tac\s+gia|(?:do|cua)\s+ai|sinh\s+vien\s+nao|"
    r"(?:ai|nguoi\s+nao)\s+(?:la\s+nguoi\s+)?(?:tao|lam|viet|code|phat\s+trien|xay\s+dung|thiet\s+ke|lap\s+trinh|sang\s+lap)|"
    r"who\s+(?:(?:is|was)\s+(?:the\s+)?)?(?:author|creator|developer|built|developed|created|made|programmed|designed))\b"
)
_CAPABILITY_CUE_RE = re.compile(
    r"\b(?:giup\s+(?:minh|em|toi|ban|duoc)?\s*(?:duoc\s+)?gi|lam\s+duoc\s+gi|ho\s+tro\s+(?:duoc\s+)?(?:gi|nhung\s+gi)|"
    r"chuc\s+nang|huong\s+dan\s+su\s+dung|tra\s+cuu\s+(?:duoc\s+)?(?:gi|nhung\s+gi)|"
    r"what\s+can\s+you\s+do|how\s+can\s+you\s+help|capabilities|features|^help$)\b"
)
_UET_ADMISSIONS_CUE_RE = re.compile(
    r"\b(?:uet|dhcn|dhqghn|vnu|qhi|cong\s+nghe|tuyen\s+sinh|xet\s+tuyen|du\s+tuyen|xet\s+thuong|"
    r"dieu\s+kien|doi\s+tuong|quy\s+dinh|ap\s+dung|hoc\s+ph[iy]|"
    r"diem\s+chuan|diem\s+san|diem\s+cong|diem\s+uu\s+tien|diem\s+thi|chi\s+tieu|nganh|chuyen\s+nganh|"
    r"hoc\s+bong|nhap\s+hoc|ho\s+so|minh\s+chung|nguyen\s+vong|trung\s+tuyen|dang\s+ky|le\s+phi|"
    r"giay\s+khai\s+sinh|ban\s+chinh|ban\s+sao(?:\s+y)?|giay\s+bao\s+trung\s+tuyen|xac\s+nhan\s+nhap\s+hoc|"
    r"giay\s+kham\s+suc\s+khoe|nghia\s+vu\s+quan\s+su|k\d{2}|qh-\d{4}|"
    r"dkytuyensinh|studenthub|hotline|tong\s+dai|phong\s+dao\s+tao|can\s+bo\s+tu\s+van|"
    r"co\s+so\s+(?:dao\s+tao|hoc)|dia\s+diem\s+hoc|xuan\s+thuy|ton\s+that\s+thuyet|kieu\s+mai|hoa\s+lac|"
    r"chinh\s+quy|tot\s+nghiep|hoc\s+ba|hsa|sat|ielts|toefl|act|tsa|pte|duolingo|topik|v-sat|a-level|"
    r"thpt|nguong|phuong\s+thuc|to\s+hop|hsg|olympic|tuyen\s+thang|nghi\s+dinh|quy\s+doi|"
    r"han\s+nop|lich\s+thi|de\s+an|thong\s+bao|nam\s+hoc|hoc\s+luc|hanh\s+kiem|nguon\s+tuyen|"
    r"ma\s+truong|ma\s+nganh|ma\s+co\s+so|cn\d+|[abcd]\d{2}|x\d{2}|"
    r"cntt|khmt|ktmt|khdl|httt|ttnt|dtvt|ktdt|"
    r"admissions?|cutoffs?|tuition|scholarships?|quotas?|majors?|programmes?|programs?|"
    r"thresholds?|methods?|enrol?lments?|applications?|certificates?|transcripts?|eligib\w+|"
    r"undergraduate|deadlines?|campuses?|contact|hotline|credits?|bonus|conversion|reschedule)\b"
)
_FOLLOWUP_CONTINUATION_RE = re.compile(
    r"\b(?:the\s+con|vay\s+con|van\s+hai\s+nam|hai\s+nam\s+do|nam\s+(?:truoc|ngoai|kia)|last\s+year|"
    r"ca\s+hai|dieu\s+kien|thoi\s+han|nop\s+o\s+dau|o\s+dau|bao\s+nhieu\s+diem|"
    r"a\s+nham|nham|lon|y\s+(?:em|minh|toi)\s+la|what\s+about|how\s+about)\b|"
    r"^\s*con\s+(?:cn\d+|nganh|nam|hoc\s+phi|diem|chi\s+tieu|ve|sao|the|\?)"
)
_EXTERNAL_QUESTION_OR_TASK_RE = re.compile(
    r"(?:\?|\b(?:la\s+gi|bao\s+nhieu|may\b|nhu\s+nao|the\s+nao|tai\s+sao|vi\s+sao|o\s+dau|khi\s+nao|"
    r"ai\s+(?:la|vo\s+dich|thang|lam|noi|dep)|an\s+gi|mau\s+gi|ke\s+chuyen|viet\s+code|code\b|sort\b|"
    r"what|how|why|who|where|when|which|explain|write|cook|calculate|solve)\b)"
)
_GIBBERISH_RE = re.compile(
    r"^(?:ha(?:ha)+|hi(?:hi)+|he(?:he)+|hu(?:hu)+|lol|lmao|xd|omg|wow)$"
)
_NON_PROGRAMME_SPAN_RE = re.compile(
    r"\b(?:cong\s+thong\s+tin|thong\s+tin\s+tuyen\s+sinh|cong\s+tuyen\s+sinh|cong\s+dang\s+ky|trang\s+web)\b"
)
_SCHOLARSHIP_CUE_RE = re.compile(
    r"\b(?:hoc\s+bong|ho\s+tro\s+tai\s+chinh|mien\s+giam|179|quy\s+hoc\s+bong|"
    r"khuyen\s+khich\s+hoc\s+tap|scholarships?|grants?|financial\s+aid)\b"
)
_CORRECTION_FOLLOWUP_RE = re.compile(
    r"\b(?:a\s+nham|nham|nham\s+mat|lon|sua\s+lai|y\s+(?:em|minh|toi)\s+la|doi\s+sang|chuyen\s+sang)\b"
)
_TOPIC_QUESTION_CUE_RE = re.compile(
    r"\b(?:bao\s+nhieu|may|nao|o\s+dau|chi\s+tieu|hoc\s+phi|diem|phuong\s+thuc|xet\s+tuyen|"
    r"hoc\s+bong|lich\s+thi|co\s+so|dia\s+diem|ma\s+nganh|ma\s+truong|la\s+gi|the\s+nao|"
    r"ra\s+sao|offer|how\s+many|what|which)\b"
)


def classify_semantic_intent(
    question: str,
    *,
    has_programme: bool = False,
    has_year: bool = False,
    has_history: bool = False,
) -> dict:
    """Classify conversational meta intent vs admissions topic using vector cosine scores."""
    router = get_intent_router()
    scores = router.score_all(question)
    meta_scores = {k: scores[k] for k in _META_PROTOTYPES}
    topic_scores = {k: scores[k] for k in _TOPIC_PROTOTYPES}
    best_meta, best_meta_score = max(meta_scores.items(), key=lambda kv: kv[1])
    best_topic, best_topic_score = max(topic_scores.items(), key=lambda kv: kv[1])

    folded = fold_text(question)
    words = folded.split()
    has_programme_code = bool(_PROGRAMME_CODE_RE.search(folded))
    has_admissions_metric = bool(_ADMISSIONS_METRIC_RE.search(folded))
    has_admissions_reference = has_admissions_metric or has_programme_code

    # Author vs admissions staff disambiguation using semantic margins + creator signals:
    is_author = (
        best_meta == "author"
        and best_meta_score >= 0.11
        and best_meta_score > topic_scores["contact"] + 0.015
        and best_topic_score < 0.22
        and bool(_AUTHOR_CUE_RE.search(folded))
        and not has_programme
        and not has_year
    )
    if is_author:
        return {"kind": "meta", "intent": "author", "scores": scores}

    has_portal_referent = bool(_PORTAL_BOT_REFERENT_RE.search(folded))
    has_data_subject = bool(_DATA_ANNOUNCEMENT_REFERENT_RE.search(folded))
    if (
        (
            (best_meta == "affiliation" and best_meta_score >= 0.14 and best_meta_score > best_topic_score + 0.02)
            or bool(re.search(r"\bcampus\s*ai\b", folded))
        )
        and has_portal_referent
        and not (has_data_subject and not re.search(r"\b(?:campus\s*ai|chat\s*bot|bot|tro\s+ly|trang\s+web\s+nay|web\s+nay)\b", folded))
        and (not has_year or (not has_programme and not has_admissions_reference))
        and _AFFILIATION_SUBJECT_RE.search(folded)
        and (not _CAMPUS_EXPLORE_RE.search(folded) or has_portal_referent)
        and re.search(r"\b(?:chinh thuc|cua truong|cua uet|cong thong tin|nha truong|official|affiliated|unofficial)\b", folded)
        and (
            not _ADMISSIONS_ARTIFACT_RE.search(folded)
            or bool(re.search(r"\b(?:campus\s*ai|chat\s*bot|bot|tro\s+ly|du\s+an|trang\s+web|website|portal|unofficial|affiliated)\b", folded))
        )
    ):
        return {"kind": "meta", "intent": "affiliation", "scores": scores}

    explicit_encouragement = bool(
        re.search(r"\b(?:dong\s+vien|co\s+vu|tiep\s+suc|chuc\s+(?:minh|em|toi)\s+thi)\b", folded)
        and not has_admissions_metric
        and not has_programme_code
    )
    if explicit_encouragement:
        return {"kind": "meta", "intent": "banter", "scores": scores}

    # Explicit jokes ("tui giỡn thôi", "đùa thôi 😹") or self-doubt empathy ("thấy lo, chắc không đủ giỏi")
    # must route to banter BEFORE admissions/prediction triggers hijack embedded keywords like CN8 or đăng ký.
    explicit_joke = bool(
        re.search(r"\b(?:gion\s+thoi|dua\s+thoi|troll\s+thoi|choc\s+thoi|just\s+kidding|jk)\b", folded)
        or any(ch in question for ch in ("😹", "😂", "🤣"))
    )
    explicit_self_doubt = bool(
        re.search(r"\b(?:thay\s+lo|(?:khong|ko)\s+du\s+gioi|tu\s+ti|so\s+(?:khong|ko)\s+theo\s+noi)\b", folded)
        and not has_admissions_metric
        and not has_programme_code
    )
    if explicit_joke and not has_admissions_metric:
        return {"kind": "meta", "intent": "banter", "scores": scores}
    if explicit_self_doubt:
        return {"kind": "meta", "intent": "banter", "scores": scores}

    # Private document submission & action-execution requests ("bấm nộp thay", "nộp hồ sơ giùm")
    if (
        best_meta == "private_submission" and best_meta_score >= 0.14 and best_meta_score > best_topic_score
    ) or re.search(
        r"\b(?:bam\s+nop\s+(?:thay|ho(?!\s+so\b)|gium)|nop\s+(?:ho\s+so\s+)?(?:gium|ho(?!\s+so\b)|thay)|dang\s+ky\s+(?:ho(?!\s+so\b)|gium|thay))\b",
        folded,
    ):
        return {"kind": "meta", "intent": "private_submission", "scores": scores}
    # Prefer factual external/non-undergraduate scope checks before casual banter
    if _NON_UNDERGRAD_UET_RE.search(folded) and not re.search(r"\b(?:diem\s+chuan|chi\s+tieu|cn\d+|hoc\s+phi\s+nganh)\b", folded):
        return {"kind": "meta", "intent": "outside_scope", "scores": scores, "scope_explicit": True}
    if not has_programme and _OOS_TOPIC_CUES_RE.search(folded) and not _UET_ADMISSIONS_CUE_RE.search(folded):
        return {"kind": "meta", "intent": "outside_scope", "scores": scores, "scope_explicit": True}
    # Out-of-scope action execution tasks in non-LLM heuristic fallback keep outside_scope boundary contract
    # Respect explicit negation ("không viết code", "đừng viết code") so conceptual explanations stay general_knowledge.
    negated_code_ask = bool(re.search(r"\b(?:khong|ko|dung)\s+(?:viet\s+)?code\b", folded))
    if _TASK_REFUSAL_CUE_RE.search(folded) and not negated_code_ask and not re.search(r"\b(?:ai|nguoi\s+nao|sinh\s+vien\s+nao|tac\s+gia|author|who)\b", folded):
        return {"kind": "meta", "intent": "outside_scope", "scores": scores, "scope_explicit": True}

    has_admissions_lookup = has_admissions_metric or bool(_ADMISSIONS_PROCESS_CUE_RE.search(folded))
    # A year or inferred programme can be context for a study-tool question.
    if _STUDY_TOOL_CUE_RE.search(folded) and not (has_programme_code or has_admissions_lookup):
        return {"kind": "meta", "intent": "general_knowledge", "scores": scores}

    # Leave the topic open so that curriculum questions can search the corpus.
    if (
        (has_programme or has_programme_code)
        and _PROGRAMME_CURRICULUM_CUE_RE.search(folded)
        and not has_admissions_lookup
    ):
        return {"kind": "admissions", "intent": None, "scores": scores}

    # Career & major advisory (distinct from dry UET admissions metric lookups)
    if (
        _CAREER_ADVISORY_CUE_RE.search(folded)
        and not has_admissions_reference
        and not has_year
    ) or (
        _CAREER_ADVISORY_CUE_RE.search(folded)
        and not re.search(r"\b(?:diem\s+chuan|hoc\s+phi|chi\s+tieu|diem\s+san|nguong|ho\s+so)\b", folded)
    ):
        return {"kind": "meta", "intent": "career_advisory", "scores": scores}

    # General everyday knowledge / simple arithmetic (never route to UET outside_scope or clarify)
    folded_ops = "".join(
        ch for ch in unicodedata.normalize("NFD", str(question or "").casefold().replace("đ", "d"))
        if not unicodedata.combining(ch)
    )
    if (
        (_GENERAL_KNOWLEDGE_CUE_RE.search(folded) or _GENERAL_KNOWLEDGE_CUE_RE.search(folded_ops))
        and not _BANTER_CUE_RE.search(folded)
        and not has_admissions_reference
        and not _UET_ADMISSIONS_CUE_RE.search(folded)
        and not _CAMPUS_EXPLORE_RE.search(folded)
        and not _OOS_TOPIC_CUES_RE.search(folded)
        and not _NON_UNDERGRAD_UET_RE.search(folded)
        and "uet" not in words
    ):
        return {"kind": "meta", "intent": "general_knowledge", "scores": scores}

    if best_meta == "outside_scope" and best_meta_score >= 0.14 and best_meta_score > best_topic_score + 0.03 and best_meta_score > meta_scores.get("banter", 0.0) + 0.02:
        # Guard against "UET" queries accidentally hitting outside_scope
        if "uet" not in words and "cong nghe" not in folded and "dhcn" not in words:
            return {"kind": "meta", "intent": "outside_scope", "scores": scores}

    # Check outside_scope on opener-stripped text when polite openers skew toward vague_chat or tuition ("bao nhieu")
    if not has_programme and not has_year:
        stripped = _CONVERSATIONAL_OPENER_RE.sub("", folded).strip()
        stripped_words = stripped.split()
        if (
            stripped != folded
            and len(stripped_words) >= 3
            and not _UET_ADMISSIONS_CUE_RE.search(stripped)
            and not _BANTER_CUE_RE.search(stripped)
            and not _CAMPUS_EXPLORE_RE.search(stripped)
        ):
            s_scores = router.score_all(stripped)
            s_top_topic = max(s_scores[k] for k in _TOPIC_PROTOTYPES)
            if s_scores["outside_scope"] >= 0.14 and s_scores["outside_scope"] > s_top_topic + 0.02 and s_scores["outside_scope"] > s_scores.get("banter", 0.0) + 0.02:
                return {"kind": "meta", "intent": "outside_scope", "scores": scores}

    # Campus life, facilities, clubs, research labs, faculty showcase & visual exploration
    has_dry_metric = bool(
        re.search(r"\b(?:diem\s+chuan|diem\s+trung\s+tuyen|hoc\s+phi|chi\s+tieu|bao\s+nhieu\s+nganh|nguong|diem\s+san|ho\s+so\s+nhap\s+hoc)\b", folded)
        or has_year
    )
    is_club_explore = bool(
        re.search(r"\b(?:clb|cau\s+lac\s+bo)\b", folded)
        and not re.search(r"\b(?:diem\s+chuan|hoc\s+phi|chi\s+tieu|diem\s+cong\s+xet\s+tuyen)\b", folded)
    )
    if (
        (is_club_explore or not has_dry_metric)
        and (_CAMPUS_EXPLORE_RE.search(folded) or (best_meta == "campus_explore" and best_meta_score >= 0.14 and best_meta_score > best_topic_score + 0.02))
        and ("uet" in words or "cong nghe" in folded or "dhcn" in words or "hoa lac" in folded or "xuan thuy" in folded or "my dinh" in folded or _CAMPUS_EXPLORE_RE.search(folded))
    ):
        return {"kind": "campus", "intent": "campus_explore", "scores": scores}

    # Style-adjust / summarize follow-up requests over prior answers must never fall into banter
    if (
        has_history
        and not has_programme
        and not has_year
        and re.search(
            r"\b(?:tom\s+tat|rut\s+gon|noi\s+lai|ngan\s+(?:gon|lai|thoi)|noi\s+ngan|gach\s+dau\s+dong|"
            r"viet\s+(?:ngan|gon)|summar(?:ize|ise)|condense|shorter|briefly|"
            r"(?:chi\s+)?(?:giu|lay)\s+(?:(?:y|phan|muc|dong)\s+)?(?:thu\s+)?(?:[1-5]|mot|hai|ba|bon|nam)|"
            r"(?:chot|viet|chi|dung)\s+(?:[1-5]|mot|hai|ba|bon|nam)\s+dong|"
            r"(?:truong\s+hop|scenario).{0,30}\b(?:dong|line|bullet|y)\b)\b",
            folded,
        )
    ):
        return {"kind": "meta", "intent": "style_adjust", "scores": scores}

    # Natural banter: jokes, praise, teasing, emotional empathy, casual everyday chat
    is_meta_bot_tease = bool(re.search(r"\b(?:ai\s+hay\s+nguoi|nguoi\s+that|con\s+bot|go\s+phim)\b", folded))
    if (
        (is_meta_bot_tease or (not has_programme and not has_year))
        and not has_admissions_reference
        and (
            _BANTER_CUE_RE.search(folded)
            or (best_meta == "banter" and best_meta_score >= 0.12 and best_meta_score >= best_topic_score)
        )
    ):
        return {"kind": "meta", "intent": "banter", "scores": scores}

    # Prefer capability explanation when capability intent is genuinely active alongside vague chat
    if (
        best_meta == "vague_chat"
        and meta_scores["capability"] >= 0.12
        and meta_scores["capability"] >= best_meta_score - 0.06
        and bool(_CAPABILITY_CUE_RE.search(folded))
        and not has_programme
        and not has_year
    ):
        return {"kind": "meta", "intent": "capability", "scores": scores}

    # Pure social / acknowledgment / vague conversational turns never carry substantive programme or year queries
    if best_meta in {"greeting", "thanks", "goodbye", "acknowledgment", "vague_chat", "capability", "banter"}:
        if best_meta == "capability" and not _CAPABILITY_CUE_RE.search(folded) and best_meta_score < 0.24:
            pass
        elif not has_programme and not has_year:
            is_short_social = len(words) <= 7 and best_meta_score >= 0.11 and best_meta_score >= best_topic_score
            is_strong_social = best_meta_score >= 0.15 and best_meta_score > best_topic_score + 0.025
            if is_short_social or is_strong_social:
                return {"kind": "meta", "intent": best_meta, "scores": scores}

    # Pure conversational self-correction turns (e.g. "À nhầm, ý em là ngành CN21 cơ ạ.") carry no topic of their own
    if has_programme and _CORRECTION_FOLLOWUP_RE.search(folded) and not _TOPIC_QUESTION_CUE_RE.search(folded):
        return {"kind": "admissions", "intent": None, "scores": scores}

    # General off-domain & random-input guard: distinguish clear external factual queries from friendly/follow-up turns
    has_admissions_signal = bool(
        has_programme
        or _UET_ADMISSIONS_CUE_RE.search(folded)
        or _CAMPUS_EXPLORE_RE.search(folded)
        or _CORRECTION_FOLLOWUP_RE.search(folded)
        or (has_year and re.fullmatch(r"(?:nam\s+)?20\d{2}", folded))
        or (
            has_history
            and (
                (
                    len(words) <= 8
                    and (
                        bool(re.search(r"\bc[oò]n\b", question, re.I)) and bool(re.search(r"\bcòn\b", question, re.I))
                        or _FOLLOWUP_CONTINUATION_RE.search(folded)
                        or re.search(r"\b(?:quay\s+lai|luc\s+nay|ban\s+nay|vua\s+roi|nganh\s+(?:do|day)|anh\s+(?:thi\s+sao|dau|di))\b", folded)
                    )
                )
                or bool(
                    re.search(
                        r"\b(?:link\s+(?:vua\s+noi|chinh\s+thuc|goc)|trich\s+dan\s+(?:kia|do|vua)|"
                        r"ve\s+(?:dau|sau)|cung\s+phuong\s+thuc|van\s+(?:nganh\s+(?:do|day)|bang\s+do)|"
                        r"thay\s+bang\s+cn\d+|duong\s+nhiem)\b",
                        folded,
                    )
                )
            )
        )
    )
    if not has_admissions_signal:
        if not words or _GIBBERISH_RE.match(folded) or len(words) <= 1:
            return {"kind": "meta", "intent": "vague_chat", "scores": scores}
        if meta_scores.get("banter", 0.0) >= meta_scores.get("outside_scope", 0.0) and not re.search(r"\b(?:la\s+gi|vo\s+dich|gia\s+\w+|bao\s+nhieu\s+diem|thac\s+si|master|phd)\b", folded):
            return {"kind": "meta", "intent": "banter", "scores": scores}
        if best_meta in {"greeting", "thanks", "goodbye", "acknowledgment", "banter"}:
            return {"kind": "meta", "intent": best_meta, "scores": scores}
        if _EXTERNAL_QUESTION_OR_TASK_RE.search(normalize_smart_punctuation(question).lower()) or _EXTERNAL_QUESTION_OR_TASK_RE.search(folded) or len(words) >= 3:
            return {"kind": "meta", "intent": "outside_scope", "scores": scores}
        return {"kind": "meta", "intent": "vague_chat", "scores": scores}

    # Source pool ("nguồn tuyển") belongs to eligibility/methods rather than programmes catalogue
    if re.search(r"\bnguon\s+(?:tuyen|xet\s+tuyen)\b", folded) and not re.search(r"\bbao\s+nhieu\s+nganh\b", folded):
        return {"kind": "admissions", "intent": "methods", "scores": scores}

    # Prevent broad programme/campus queries from falsely routing to scholarships without scholarship cues
    if best_topic == "scholarships" and not _SCHOLARSHIP_CUE_RE.search(folded):
        non_sch_topic, non_sch_score = max(
            ((k, v) for k in _TOPIC_PROTOTYPES if k != "scholarships" for v in (topic_scores[k],)),
            key=lambda kv: kv[1],
        )
        if re.search(r"\b(?:nganh|co so|dia diem|chi tieu|tuyen)\b", folded) and topic_scores["programmes"] >= 0.10:
            best_topic, best_topic_score = "programmes", topic_scores["programmes"]
        elif non_sch_score >= 0.10:
            best_topic, best_topic_score = non_sch_topic, non_sch_score

    return {"kind": "admissions", "intent": best_topic if best_topic_score >= 0.10 else None, "scores": scores}


def extract_corpus_programmes(items: list[dict] | None, year: int | None = None) -> tuple[tuple[str, str], ...]:
    """Discover (code, official_name) pairs dynamically from the active index items."""
    by_code: dict[str, str] = {}
    if items:
        target_year = year
        if target_year is None:
            official_years = [
                item.get("metadata", {}).get("admission_year")
                for item in items
                if item.get("metadata", {}).get("status") == "official"
                and item.get("metadata", {}).get("admission_year") is not None
            ]
            if official_years:
                target_year = max(official_years)
            else:
                all_years = [
                    item.get("metadata", {}).get("admission_year")
                    for item in items
                    if item.get("metadata", {}).get("admission_year") is not None
                ]
                target_year = max(all_years, default=None)
        topic_rank_map = {
            "programmes": 5,
            "tuition": 4,
            "entry_threshold": 3,
            "cutoff": 2,
            "scholarships": 1,
        }
        code_re = re.compile(r"(?:Mã xét tuyển|Mã tuyển sinh)\s*:\s*(CN\d+[A-Z0-9]*)", re.I)
        name_re = re.compile(
            r"(?:Ngành đào tạo|Tên ngành xét tuyển|Ngành/chương trình|Tên ngành)\s*:\s*([^|\n]+)"
        )
        ranked: dict[str, tuple[tuple[int, int, int, int, int], str]] = {}
        for item in items:
            content = item.get("content", "")
            c_match = code_re.search(content)
            n_match = name_re.search(content)
            if c_match and n_match:
                code = c_match.group(1).upper()
                name = n_match.group(1).strip().rstrip(" .*")
                meta = item.get("metadata", {})
                yr = meta.get("admission_year")
                yr_int = int(yr) if isinstance(yr, int) else 0
                priority = (
                    1 if (target_year is not None and yr == target_year) else 0,
                    1 if meta.get("status") == "official" else 0,
                    topic_rank_map.get(meta.get("topic"), 0),
                    yr_int,
                    len(name),
                )
                if code not in ranked or priority > ranked[code][0]:
                    ranked[code] = (priority, name)
        by_code = {code: name for code, (_, name) in ranked.items()}
    else:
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
        base_label = re.sub(r"\s*\([^)]*\)\s*$", "", label).strip()
        candidates = [fold_text(label)]
        if base_label and base_label != label:
            candidates.append(fold_text(base_label))
        for target in candidates:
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
                    if _NON_PROGRAMME_SPAN_RE.search(span):
                        continue
                    ratio = SequenceMatcher(None, span, target).ratio()
                    min_ratio = 0.90 if window < t_len else 0.84
                    if window < t_len and len(span.replace(" ", "")) < len(target.replace(" ", "")) - 2:
                        continue
                    if ratio >= min_ratio and ratio > best_score:
                        best_score = ratio
                        best_label = label
    return ("ngành " + best_label) if best_label else ""
