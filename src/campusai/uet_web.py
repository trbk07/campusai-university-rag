"""Read-only UET admissions HTTP application."""

from collections import OrderedDict
from hashlib import sha256
import json
import os
import re
from threading import BoundedSemaphore, Lock
import unicodedata
from urllib.parse import urlsplit
from uuid import uuid4

from .llm.client import LLMError, LLMRateLimitError, LLMResponseError
from .llm.failures import public_provider_failure
from .rag.uet_answer import answer_uet, sanitize_last_turn_meta
from .rag.context import validate_history
from .rag.uet_intent import fold_text, is_english_query, normalize_smart_punctuation
from .request_timings import capture_request
from .http_transport import STATIC, WebError, _bytes_response, _json_response, _read

_DEFAULT_ANSWER_UET = answer_uet

_CONVERSION_PHRASE_RE = re.compile(
    r"\b(quy\s+[đd][oổô]i|chuy[eể]n\s+[đd][oổô]i|[đd][oổô]i)\s+sang\s+([đd]i[eể]m|thang|h[eệ]|m[oô]n|diem|he|mon)\b",
    re.I,
)
_METHOD_ELIG_PHRASE_RE = re.compile(
    r"\b(?:(?:x[eé]t\s+tuy[eể]n|xet\s+tuyen)\s+(?:b[aằ]ng|bang|theo|d[uù]ng|dung)\s+(?:[đd]i[eể]m\s+thi|diem\s+thi|[đd]i[eể]m|diem)"
    r"|(?:x[eé]t\s+tuy[eể]n|xet\s+tuyen|ch[aấ]p\s+nh[aậ]n|chap\s+nhan|nh[aậ]n|nhan)\s+(?:[đd]i[eể]m\s+thi|diem\s+thi))\b",
    re.I,
)
_CUTOFF_CUE_RE = re.compile(
    r"\b(?:diem\s+chuan|diem\s+trung\s+tuyen|cutoffs?|bao\s+nhieu\s+diem|may\s+diem|bn\s+diem)\b"
)
_OOS_CLAUSE_RE = re.compile(
    r"\b(?:thoi\s+tiet|troi\s+(?:co\s+)?mua|du\s+bao\s+thoi\s+tiet|gia\s+vang|chung\s+khoan|"
    r"ty\s+gia|ngoai\s+te|xo\s+so|gia\s+xang|bong\s+da|nau\s+an|viet\s+code|am\s+thuc|du\s+lich|"
    r"phim\s+anh|the\s+thao|weather|gold\s+price|stock\s+market|exchange\s+rate|football)\b"
)
_ADM_CLAUSE_RE = re.compile(
    r"\b(?:uet|dhcn|diem\s+chuan|hoc\s+phi|chi\s+tieu|xet\s+tuyen|nhap\s+hoc|nganh)\b"
)
_NON_EXAM_ACRONYMS = {
    "UET", "VNU", "DHCN", "DHQGHN", "ĐHCN", "ĐHQGHN", "THPT", "THCS", "BGD", "GD", "ĐT",
    "DT", "HSG", "CCCD", "VN", "TP", "HN", "HCM", "AI", "IT", "CS", "CNTT", "KHMT",
    "KTMT", "KHDL", "HTTT", "TTNT", "DTVT", "QH", "NV", "API", "HTTP", "HTTPS", "URL",
    "HTML", "PDF", "XSS", "UTXT", "AD", "ADMIN", "BOT", "OK", "OKE", "OKIE", "GPA",
    "DS", "SE", "CE", "EE", "ME", "ECE", "IOT", "ML", "DL", "CV", "UX", "UI", "QA",
    "PM", "HR", "PR", "KHTN", "KHXH", "SV", "GV", "KTX", "MOET", "VND", "USD",
    "VNU-UET", "DHQGHN-UET",
}
_NON_EXAM_LOWERCASE_WORDS = {
    "nao", "gi", "khac", "nay", "do", "moi", "tren", "duoi", "cao", "thap", "chuan",
    "san", "cong", "uu", "tien", "tot", "nghiep", "quoc", "gia", "mon", "to", "hop",
    "khoi", "thi", "sinh", "nganh", "truong", "nam", "hay", "hoac", "va", "or", "and",
    "la", "cua", "vao", "cho", "voi", "bang", "theo", "dung", "khong", "co", "duoc",
    "nhieu", "it", "a", "an", "the", "in", "on", "at", "for", "of", "with", "by",
    "from", "is", "are", "was", "were", "be", "been", "do", "does", "did", "can", "could",
    "will", "would", "if", "all", "any", "some", "which", "what", "how", "when", "where",
    "who", "why", "not", "no", "yes", "only", "also", "plus", "more", "less", "high",
    "low", "min", "max", "accept", "use", "uses", "used", "using", "apply", "require",
    "requires", "include", "cover", "recognize", "evaluate", "need", "take", "have", "has",
    "danh", "gia", "tu", "duy", "nang", "luc", "dai", "hoc", "ba", "thang", "diem", "chung", "chi",
    "ket", "qua", "phuong", "thuc", "xet", "tuyen", "so", "luong", "nhung", "cac", "ma",
    "o", "tai", "ve", "den", "sau", "truoc", "rieng", "nhu", "em", "anh", "ban", "ad",
    "oi", "nha", "nhe", "ko", "dc", "bn", "bnh", "vs", "uet", "vnu", "dhcn", "dhqghn",
    "exam", "exams", "score", "scores", "test", "tests", "certificate", "certificates",
    "result", "results", "method", "methods", "criterion", "criteria", "option", "options",
    "program", "programs", "programme", "programmes", "major", "majors", "level", "levels",
    "band", "bands", "point", "points", "grade", "grades", "requirement", "requirements",
    "thu", "phong", "van", "vao", "thang", "mock", "english", "vietnamese", "french",
    "japanese", "korean", "chinese", "transfer", "direct", "online", "offline", "cash",
    "card", "credit", "credits", "diploma", "diplomas", "transcript", "transcripts",
    "interview", "interviews", "essay", "essays", "subject", "subjects", "student",
    "students", "candidate", "candidates", "document", "documents", "paper", "papers",
    "file", "files", "form", "forms", "international", "national", "foreign", "local",
    "other", "another", "tuition", "fee", "fees", "scholarship", "scholarships",
    "admission", "admissions", "application", "applications", "degree", "degrees",
    "bachelor", "master", "masters", "doctoral", "transfers", "it", "this", "that",
    "them", "those", "these", "both", "either", "neither", "one", "two", "three",
    "language", "health", "medical", "birth", "entrance", "placement", "proficiency",
    "aptitude", "school", "academic", "official", "standardized", "standardised",
    "certified", "verified", "valid", "approved", "equivalent", "external", "additional",
    "special", "general", "written", "oral", "practical", "graduation", "original",
    "electronic", "priority", "supporting", "enrollment", "enrolment",
    "trung", "binh", "lai", "khuyen", "khich", "bo", "sung", "giai", "ngoai", "ngu",
    "ho", "truc", "tiep", "giay", "to", "ban", "sao", "le", "nghe", "cap",
}
_EXAM_ACCEPT_CUE_RE = re.compile(
    r"\b(?:xet\s+tuyen|tuyen\s+sinh|nhan|chap\s+nhan|su\s+dung|dung|apply|accept|eligible|use|take|recognize|recognise)\b"
)
_EXAM_NOUN_CUE_RE = re.compile(
    r"\b(?:diem|thi|ky\s+thi|bai\s+thi|chung\s+chi|exam|score|test|certificate)\b"
)
_ACADEMIC_METRIC_RE = re.compile(
    r"\b(?:tuition|fees?|cost|scholarships?|hoc\s+phi|hoc\s+bong|nam\s+hoc)\b"
)
_ACADEMIC_RANGE_BLOCK_RE = re.compile(
    r"\b(?:compar(?:e|ed|ing|ison)|between|chang(?:e|ed|es|ing)|trends?|differences?|"
    r"increas(?:e|ed|es|ing)|decreas(?:e|ed|es|ing)|ris(?:e|en|ing)|drop(?:ped|s)?|tang|giam|"
    r"vs|versus|cutoffs?|diem\s+chuan|diem\s+trung\s+tuyen|thresholds?|diem\s+san|nguong|"
    r"quotas?|chi\s+tieu|so\s+sanh|doi\s+chieu|thay\s+doi|bien\s+dong)\b"
)
_ACADEMIC_IN_FOR_RANGE_RE = re.compile(
    r"(?<!academic year\s)(?<!năm học\s)(?<!nam hoc\s)(?:\b(?:in|for)\s+)?\b(20\d{2})\s*[-–—]\s*(20\d{2})\b",
    re.I,
)


def _fold_keep_hyphens(text: str) -> str:
    """Fold Unicode Vietnamese accents to lowercase ASCII while keeping internal hyphens and separators."""
    normalized = unicodedata.normalize("NFD", str(text).casefold()).replace("đ", "d")
    stripped = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return " ".join(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*|[,/?]", stripped))


def _normalize_web_question(question: str) -> str:
    """Disambiguate conversion/method phrasing, English academic periods, and comma-less OOS+admissions splits."""
    text = normalize_smart_punctuation(question)
    pre_folded = fold_text(text)
    if _ACADEMIC_METRIC_RE.search(pre_folded) and not _ACADEMIC_RANGE_BLOCK_RE.search(pre_folded):
        text = _ACADEMIC_IN_FOR_RANGE_RE.sub(
            lambda m: f"academic year {m.group(1)}-{m.group(2)}" if int(m.group(2)) == int(m.group(1)) + 1 else m.group(0),
            text,
        )
    text = _CONVERSION_PHRASE_RE.sub(r"\1 thành \2", text)
    folded = fold_text(text)
    if not _CUTOFF_CUE_RE.search(folded):
        text = _METHOD_ELIG_PHRASE_RE.sub("phương thức xét tuyển dùng kết quả thi", text)
    if (
        (
            (re.search(r"\b(?:ielts|toefl)\b", folded) and re.search(r"\b(?:quy\s+doi|cong\s+diem|diem\s+cong|khuyen\s+khich)\b", folded))
            or re.search(r"\b(?:tuyen\s+thang|hoc\s+sinh\s+gioi|hsg)\b", folded)
            or (re.search(r"\bgiai\s+(?:nhat|nhi|ba|khuyen\s+khich)\b", folded) and re.search(r"\b(?:cong\s+.*diem|diem\s+cong|diem\s+thuong)\b", folded))
        )
        and not re.search(r"\bCN\d+\b", text, re.I)
        and not re.search(r"\b(?:diem\s+chuan|diem\s+trung\s+tuyen|hoc\s+phi|chi\s+tieu|phuong\s+thuc|to\s+hop)\b", folded)
        and not is_english_query(text)
    ):
        text = text.rstrip() + " (phương thức xét tuyển)"
    if "," not in text and ";" not in text and "?" not in text[:-1]:
        for m_join in re.finditer(r"\s+(và|với|còn|ngoài\s+ra|đồng\s+thời|va|voi|con|ngoai\s+ra|dong\s+thoi|and)\s+", text, re.I):
            left_f = fold_text(text[:m_join.start()])
            right_f = fold_text(text[m_join.end():])
            if (_OOS_CLAUSE_RE.search(left_f) and _ADM_CLAUSE_RE.search(right_f) and not _OOS_CLAUSE_RE.search(right_f)) or (
                _OOS_CLAUSE_RE.search(right_f) and _ADM_CLAUSE_RE.search(left_f) and not _OOS_CLAUSE_RE.search(left_f)
            ):
                text = text[:m_join.start()] + ", " + text[m_join.start() + 1:]
                break
    return text


def _has_vi_diacritics(text: str) -> bool:
    """Return True if text contains Vietnamese diacritics or đ/Đ."""
    norm = unicodedata.normalize("NFD", str(text or ""))
    return "đ" in str(text or "").casefold() or any(unicodedata.combining(ch) for ch in norm)


def _unsupported_exam_response(question: str, items: list[dict], selected_year: int | None) -> dict | None:
    """Dynamically verify whether syntactically named external exams exist in the active corpus."""
    plain = normalize_smart_punctuation(question)
    folded = fold_text(plain)
    folded_hyph = _fold_keep_hyphens(plain)
    if not _EXAM_ACCEPT_CUE_RE.search(folded):
        return None
    if _CUTOFF_CUE_RE.search(folded):
        return None

    candidates: list[tuple[str, str]] = []
    seen_terms: set[str] = set()
    raw_upper_terms: set[str] = set()
    plain_tokens_list: dict[str, list[str]] = {}
    for raw in re.findall(r"\b[^\W\d_][^\W_]{0,14}(?:-[^\W_]{1,10})*\b", plain, re.UNICODE):
        plain_tokens_list.setdefault(_fold_keep_hyphens(raw), []).append(raw)

    def _collect_phrase_tokens(raw_grp: str) -> None:
        phrase = re.split(
            r"\b(?:khong|cua|nam|o|tai|vao|nhung|thi|a(?!-)|la|co|duoc|khac|de|cho|tu|quoc\s+te|"
            r"does|do|did|is|are|can|will|for|in|at|to|from|with|by|that|which|what|20\d{2})\b",
            raw_grp,
            maxsplit=1,
        )[0]
        for raw_tok in re.split(r"[,/]|\b(?:hay|hoac|va|or|and)\b", phrase):
            tok = re.sub(r"^(?:a|an|the)\s+", "", raw_tok.strip())
            tok = re.sub(r"(?:\s+(?:english\s+)?(?:exams?|tests?|scores?|certificates?))+$", "", tok).strip()
            if not re.fullmatch(r"[a-z][a-z0-9-]{1,7}", tok):
                continue
            if (
                tok in _NON_EXAM_LOWERCASE_WORDS
                or tok.upper() in _NON_EXAM_ACRONYMS
                or re.fullmatch(r"cn\d+|[a-dx]\d{2}|20\d{2}", tok)
            ):
                continue
            originals = plain_tokens_list.get(tok, [])
            # Never match tone-stripped Vietnamese diacritic words ("cãi" -> "cai", "cái" -> "cai") as exam acronyms.
            non_vi_originals = [w for w in originals if not _has_vi_diacritics(w)]
            if originals and not non_vi_originals:
                continue
            raw_label = non_vi_originals[0] if non_vi_originals else ""
            if len(tok) <= 4 and "-" not in tok and not (raw_label and any(c.isupper() for c in raw_label)):
                # Require uppercase or hyphenation for short 2-4 char acronyms extracted outside explicit uppercase scan.
                if tok not in {"ielts", "toefl", "sat", "hsa", "act", "tsa", "gre", "gmat", "pte", "ap", "ib"}:
                    continue
            if tok not in seen_terms:
                seen_terms.add(tok)
                if raw_label and re.fullmatch(r"[A-Z][A-Z0-9-]{1,7}", raw_label) and re.search(r"[A-Z]{2}", raw_label):
                    raw_upper_terms.add(tok)
                label = raw_label if (len(tok) > 5 and raw_label and raw_label[0].isupper()) else tok.upper()
                candidates.append((tok, label))

    if _EXAM_NOUN_CUE_RE.search(folded):
        for m in re.finditer(r"\b(?:danh\s+gia\s+tu\s+duy|danh\s+gia\s+nang\s+luc)\b", folded):
            term = m.group(0)
            if term not in seen_terms:
                seen_terms.add(term)
                label = "Đánh giá tư duy" if "tu duy" in term else "Đánh giá năng lực"
                candidates.append((term, label))

        # Extract lowercase or mixed-case exam tokens positioned immediately after exam/certificate cues
        exam_phrase_re = re.compile(
            r"\b(?:(?:xet\s+tuyen\s+(?:bang|theo|dung)|nhan|chap\s+nhan|su\s+dung|dung)\s+)?"
            r"(?:ky\s+thi|bai\s+thi|ket\s+qua(?:\s+thi)?|chung\s+chi|diem\s+thi|bang\s+diem|exam|test|certificate|score)\s+"
            r"([a-z0-9-]+(?:\s*(?:,\s*(?:hay|hoac|va|or|and)?|/|hay|hoac|va|or|and)\s*[a-z0-9-]+){0,5})"
            r"|\b(?:xet\s+tuyen\s+(?:bang|theo|dung)(?:\s+diem)?|nhan\s+diem|chap\s+nhan\s+diem|su\s+dung\s+diem|dung\s+diem)\s+"
            r"(?!diem\b|ky\s+thi\b|bai\s+thi\b|chung\s+chi\b|bang\s+diem\b)"
            r"([a-z0-9-]+(?:\s*(?:,\s*(?:hay|hoac|va|or|and)?|/|hay|hoac|va|or|and)\s*[a-z0-9-]+){0,5})"
        )
        for m in exam_phrase_re.finditer(folded_hyph):
            _collect_phrase_tokens(m.group(1) or m.group(2) or "")

    direct_accept_re = re.compile(
        r"\b(?:accept|use|take|recognize|recognise|nhan|chap\s+nhan|su\s+dung|dung)"
        r"(?:\s+(?:a|an|the))?\s+"
        r"([a-z0-9-]+(?:\s+(?:english\s+)?(?:exams?|tests?|scores?|certificates?))?"
        r"(?:\s*(?:,\s*(?:hay|hoac|va|or|and)?|/|hay|hoac|va|or|and)\s*"
        r"(?:(?:a|an|the)\s+)?[a-z0-9-]+(?:\s+(?:english\s+)?(?:exams?|tests?|scores?|certificates?))?){0,5})"
        r"(?=(?:\s+(?:or|hay|hoac|in|on|at|to|for|de|nam|xet|khong)\b|\s*(?:[,/?]|$)))"
    )
    for m in direct_accept_re.finditer(folded_hyph):
        _collect_phrase_tokens(m.group(1) or "")

    # Extract uppercase exam acronyms only in syntactic exam/acceptance context
    for m_up in re.finditer(r"\b([A-Z][A-Z0-9-]{1,7})\b", plain):
        tok = m_up.group(1)
        if (
            tok in _NON_EXAM_ACRONYMS
            or ("-" in tok and all(part in _NON_EXAM_ACRONYMS for part in tok.split("-")))
            or re.fullmatch(r"CN\d+|[A-DX]\d{2}|20\d{2}", tok)
            or not re.search(r"[A-Z]{2}", tok)
        ):
            continue
        prefix_f = fold_text(plain[max(0, m_up.start() - 48):m_up.start()])
        suffix_f = fold_text(plain[m_up.end():min(len(plain), m_up.end() + 28)])
        if re.search(r"\b(?:nganh|ma|truong|ban|em|anh|chi|thay|co|ad)\s*$", prefix_f):
            continue
        if re.match(r"^(?:oi)\b", suffix_f):
            continue
        if re.search(r"\bco\s+bang\s*$", prefix_f) and not re.search(r"\b(?:diem|chung\s+chi)\s*$", prefix_f):
            continue
        in_exam_ctx = bool(
            re.search(
                r"\b(?:ky\s+thi|bai\s+thi|chung\s+chi|diem\s+thi|diem|bang|"
                r"xet\s+tuyen\s+(?:bang|theo|dung)|nhan|chap\s+nhan|su\s+dung|dung|"
                r"danh\s+gia\s+(?:tu\s+duy|nang\s+luc)|hay|hoac|va|or|and)"
                r"(?:\s+(?:tieng\s+[a-z]+|ngoai\s+ngu))?\s*$",
                prefix_f,
            )
            or re.search(r"^(?:exam|test|certificate|score|quoc\s+te)\b", suffix_f)
        )
        if not in_exam_ctx:
            continue
        term = tok.lower()
        raw_upper_terms.add(term)
        if term not in seen_terms:
            seen_terms.add(term)
            candidates.append((term, tok))

    if not candidates:
        return None

    year_matches = [int(y) for y in re.findall(r"\b(20\d{2})\b", question)]
    target_year = year_matches[0] if len(year_matches) == 1 else selected_year
    official_items = [it for it in items if it.get("metadata", {}).get("status") == "official"]
    if target_year is None and official_items:
        target_year = max((it["metadata"]["admission_year"] for it in official_items), default=None)
    scoped_items = [
        it for it in official_items
        if target_year is None or it.get("metadata", {}).get("admission_year") == target_year
    ] or official_items

    raw_contents = [it.get("content", "") for it in scoped_items]
    corpus_texts = [_fold_keep_hyphens(content) for content in raw_contents]
    supported: list[str] = []
    unsupported: list[str] = []
    for term, label in candidates:
        if term in raw_upper_terms:
            pat = re.compile(rf"\b{re.escape(label)}\b")
            matched = any(pat.search(rc) for rc in raw_contents)
        else:
            pat = re.compile(rf"\b{re.escape(term)}\b")
            matched = any(pat.search(ct) for ct in corpus_texts)
        if matched:
            supported.append(label)
        else:
            unsupported.append(label)

    if not unsupported or supported:
        return None
    if re.search(r"\b(?:thpt|hoc\s+ba|uu\s+tien)\b", folded) and any(
        re.search(r"\b(?:thpt|tuyen\s+thang)\b", ct) for ct in corpus_texts
    ):
        return None

    english = is_english_query(question)
    labels_str = ", ".join(unsupported)
    yr_str = str(target_year) if target_year is not None else ""
    if english:
        ans = (
            f"Verified VNU-UET undergraduate admissions sources{f' for {yr_str}' if yr_str else ''} do not contain "
            f"information on admitting students using {labels_str}. Please check official UET admissions announcements "
            f"or ask about the methods currently published in the verified UET corpus."
        )
    else:
        ans = (
            f"Kho nguồn tuyển sinh đại học chính quy UET đã kiểm chứng{f' năm {yr_str}' if yr_str else ''} hiện không có "
            f"thông tin về việc xét tuyển bằng {labels_str}. Bạn có thể kiểm tra trực tiếp thông báo chính thức của UET "
            f"hoặc hỏi về các phương thức đã được công bố trong nguồn UET."
        )
    return {
        "status": "insufficient_evidence",
        "year": target_year,
        "topic": "methods",
        "answer": ans,
        "citations": [],
        "direct_response": True,
    }


def _dedup_citation_titles(result: dict) -> dict:
    """Remove adjacent or repeated identical ' / ' segments in citation titles."""
    citations = result.get("citations")
    if not isinstance(citations, list) or not citations:
        return result
    cleaned = []
    for cit in citations:
        if isinstance(cit, dict) and isinstance(cit.get("title"), str):
            seen: set[str] = set()
            parts: list[str] = []
            for seg in cit["title"].split(" / "):
                s = seg.strip()
                if s and s not in seen:
                    seen.add(s)
                    parts.append(s)
            cleaned.append({**cit, "title": " / ".join(parts) or cit["title"]})
        else:
            cleaned.append(cit)
    return {**result, "citations": cleaned}


def _reconcile_citation_year(result: dict) -> dict:
    """Ensure response year matches cited official evidence when all citations agree on one year."""
    if result.get("status") != "answered" or result.get("policy_reason") == "campus_explore":
        return result
    citations = result.get("citations")
    if not isinstance(citations, list) or not citations:
        return result
    cit_years = {
        cit.get("admission_year")
        for cit in citations
        if isinstance(cit, dict) and isinstance(cit.get("admission_year"), int)
    }
    if len(cit_years) == 1:
        only_year = next(iter(cit_years))
        if result.get("year") != only_year:
            return {**result, "year": only_year}
    return result


class _NeedsLLMError(Exception):
    """Sentinel raised when a request cannot be satisfied without invoking the LLM."""


class _NoLLMProbe:
    def generate_json(self, prompt, *, schema):
        raise _NeedsLLMError()

    def complete(self, prompt, **kwargs):
        raise _NeedsLLMError()


def _meta_cache_scope(last_turn_meta: dict | None) -> tuple | None:
    safe_meta = sanitize_last_turn_meta(last_turn_meta)
    if not safe_meta:
        return None
    cit_sigs = tuple(
        (
            c.get("attachment_url") or c.get("url"),
            c.get("page"),
            c.get("section_id"),
            sha256(f"{c.get('title') or ''}|{c.get('excerpt') or ''}".encode("utf-8")).hexdigest()[:16],
        )
        for c in (safe_meta.get("citations") or [])
    )
    return (
        safe_meta.get("year"),
        tuple(safe_meta.get("effective_years") or ()),
        safe_meta.get("year_status"),
        safe_meta.get("topic"),
        cit_sigs,
    )


_CONTEXT_ANAPHORA_RE = re.compile(
    r"\b(?:con|the\s+con|thi\s+sao|do|nay|ay|vua|tren|ngoai|truoc|tom\s+tat|rut\s+gon|ngan|"
    r"ban\s+day|anh\s+ay|chi\s+ay|ong\s+ay|co\s+ay|that|those|previous|above|shorter|summarize)\b"
)


class _VersionedAnswerCache:
    """In-memory bounded SHA-256 cache bound to corpus version; stores no questions on disk."""

    def __init__(self, version_key: str, *, maxsize: int = 256) -> None:
        self.version_key = version_key
        self.maxsize = maxsize
        self._lock = Lock()
        self._entries: OrderedDict[str, dict] = OrderedDict()

    def make_key(self, question: str, selected_year: int | None, history: list | None,
                 generation_mode: str, *, resolved_scope: tuple | None = None) -> str:
        hist_tail = [
            f"{turn.get('role')}:{' '.join(str(turn.get('content', '')).split()).casefold()}"
            for turn in (history or [])[-8:]
            if isinstance(turn, dict) and turn.get("content")
        ]
        payload = {
            "v": self.version_key,
            "mode": generation_mode,
            "year": selected_year,
            "q": " ".join(question.split()).casefold(),
            "h": hist_tail,
            "resolved": resolved_scope,
        }
        return sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()

    def get(self, key: str) -> dict | None:
        with self._lock:
            hit = self._entries.get(key)
            if hit is not None:
                self._entries.move_to_end(key)
            return dict(hit) if hit is not None else None

    def put(self, key: str, value: dict) -> None:
        if value.get("status") != "answered" or value.get("degraded_fallback"):
            return
        with self._lock:
            self._entries[key] = dict(value)
            self._entries.move_to_end(key)
            if len(self._entries) > self.maxsize:
                self._entries.popitem(last=False)


def make_uet_wsgi_app(bm25, dense, llm, *, max_concurrent_queries=2, manifest=None):
    items = bm25.items if dense is None else dense.items
    if not items or bm25.items != items:
        raise ValueError("UET indexes must contain the same nonempty corpus")
    manifest = manifest if dense is None else dense.manifest
    if not manifest:
        raise ValueError("UET corpus manifest is required")
    slots = BoundedSemaphore(max_concurrent_queries)
    generation_mode = os.environ.get("CAMPUSAI_UET_GENERATION_MODE", "legacy_claims")
    if generation_mode not in {"legacy_claims", "natural_grounded"}:
        raise ValueError("Invalid CAMPUSAI_UET_GENERATION_MODE")
    snapshot = manifest["corpus_id"]
    version_key = "|".join(str(part or "") for part in (
        snapshot, manifest.get("corpus_hash"), manifest.get("created_at"), len(items)
    ))
    answer_cache = _VersionedAnswerCache(version_key)
    years = {row["metadata"]["admission_year"] for row in items}
    official_years = {row["metadata"]["admission_year"] for row in items
                      if row["metadata"]["status"] == "official"}
    assets = {
        "/": ("pages/admissions.html", "text/html"),
        "/uet-assets/admissions.css": ("styles/admissions.css", "text/css"),
        "/uet-assets/admissions.js": ("scripts/admissions.js", "text/javascript"),
    }

    def validate_query_request(environ, start_response):
        """Validate /api/query headers, body size, JSON schema, history, and query bounds."""
        request_id = uuid4().hex

        def reject(body, status=400):
            return _json_response({**body, "request_id": request_id}, start_response, status)

        origin = environ.get("HTTP_ORIGIN")
        try:
            if (environ.get("HTTP_SEC_FETCH_SITE") == "cross-site"
                    or (origin and urlsplit(origin).netloc != environ.get("HTTP_HOST"))):
                return None, None, reject({"error": "cross_origin_denied"}, 403)
            if environ.get("CONTENT_TYPE", "").split(";", 1)[0].lower() != "application/json":
                return None, None, reject({"error": "unsupported_media_type"}, 415)
            raw_body = _read(environ, 16 * 1024)
            payload = json.loads(raw_body)
        except WebError as error:
            return None, None, reject({"error": "body_too_large" if error.status == 413 else "invalid_body"}, error.status)
        except (ValueError, UnicodeDecodeError, RecursionError):
            return None, None, reject({"error": "invalid_request"}, 400)
        if not isinstance(payload, dict) or payload.keys() - {"question", "admission_year", "history", "last_turn_meta"}:
            return None, None, reject({"error": "invalid_request"}, 400)
        question = payload.get("question")
        year = payload.get("admission_year")
        history = payload.get("history")
        last_turn_meta = payload.get("last_turn_meta")
        if last_turn_meta is not None and not isinstance(last_turn_meta, dict):
            return None, None, reject({"error": "invalid_request"}, 400)
        try:
            validate_history(history)
        except ValueError:
            return None, None, reject({"error": "invalid_history"}, 400)
        if (not isinstance(question, str) or not question.strip() or len(question) > 1500
                or (year is not None and (type(year) is not int or not 2000 <= year <= 2099))):
            return None, None, reject({"error": "invalid_request"}, 400)
        return raw_body, payload, None

    def dispatch(environ, start_response):
        route = (environ.get("REQUEST_METHOD"), environ.get("PATH_INFO"))
        request_id = uuid4().hex

        def respond(body, status=200, retry_after=None):
            headers = [("Retry-After", str(retry_after))] if retry_after else []
            return _json_response({**body, "request_id": request_id}, start_response, status, extra=headers)

        if route[0] == "GET" and route[1] in assets:
            path, content_type = assets[route[1]]
            return _bytes_response((STATIC / path).read_bytes(), start_response, content_type + "; charset=utf-8")
        if route == ("GET", "/health"):
            return respond({"status": "ok"})
        if route == ("GET", "/ready"):
            return respond({"status": "ready", "snapshot": snapshot, "years": sorted(years, reverse=True),
                            "provisional_years": sorted(years - official_years),
                            "latest_official_year": max(official_years, default=None),
                            "index_built_at": manifest.get("created_at"),
                            "coverage": {str(year): sorted({row["metadata"].get("topic")
                                for row in items if row["metadata"]["admission_year"] == year
                                and row["metadata"].get("topic")}) for year in sorted(years)}})
        if route != ("POST", "/api/query"):
            return respond({"error": "not_found"}, 404)
        _raw_body, payload, err_resp = validate_query_request(environ, start_response)
        if err_resp is not None:
            return err_resp
        question = payload["question"]
        year = payload.get("admission_year")
        history = payload.get("history")
        last_turn_meta = sanitize_last_turn_meta(payload.get("last_turn_meta"))
        if not slots.acquire(blocking=False):
            return respond({"error": "busy"}, 429, retry_after=1)
        try:
            unpatched = answer_uet is _DEFAULT_ANSWER_UET
            cache_key = None
            standalone_key = None
            raw_q = question.strip()
            if unpatched:
                cache_key = answer_cache.make_key(
                    raw_q, year, history, generation_mode, resolved_scope=_meta_cache_scope(last_turn_meta)
                )
                cached = answer_cache.get(cache_key)
                if history and not _CONTEXT_ANAPHORA_RE.search(fold_text(raw_q)):
                    standalone_key = answer_cache.make_key(raw_q, year, None, generation_mode)
                    if cached is None and standalone_key != cache_key:
                        st_hit = answer_cache.get(standalone_key)
                        if st_hit is not None and st_hit.get("policy_reason") in {"banter", "general_knowledge", "task_refusal"}:
                            cached = st_hit
                if cached is not None:
                    return respond({**cached, "snapshot": snapshot, "cache_hit": True})
                unsupported = _unsupported_exam_response(raw_q, items, year)
                if unsupported is not None:
                    return respond({**unsupported, "snapshot": snapshot})
            effective_q = _normalize_web_question(raw_q) if unpatched else raw_q
            with capture_request():
                answer = answer_uet(
                    effective_q,
                    bm25,
                    dense,
                    llm,
                    selected_year=year,
                    history=history,
                    generation_mode=generation_mode,
                    **({"allow_provider_fallback": True} if unpatched else {}),
                    **({"last_turn_meta": last_turn_meta} if (unpatched and last_turn_meta is not None) else {}),
                )
            answer = _reconcile_citation_year(_dedup_citation_titles(answer))
            if unpatched and cache_key is not None:
                answer_cache.put(cache_key, answer)
                if (
                    answer.get("policy_reason") in {"banter", "general_knowledge", "task_refusal"}
                    and not _CONTEXT_ANAPHORA_RE.search(fold_text(raw_q))
                ):
                    st_k = standalone_key or answer_cache.make_key(raw_q, year, None, generation_mode)
                    if st_k != cache_key:
                        answer_cache.put(st_k, answer)
            return respond({**answer, "snapshot": snapshot})
        except LLMRateLimitError as error:
            failure = public_provider_failure(error)
            return respond({"error": "provider_rate_limit", **failure}, 429,
                           retry_after=failure.get("retry_after_seconds", 60))
        except LLMResponseError as error:
            suggested = getattr(error, "suggested_sources", None)
            extra = {"suggested_sources": suggested} if isinstance(suggested, list) and suggested else {}
            return respond({"error": "answer_validation_failed", **extra}, 502)
        except LLMError as error:
            failure = public_provider_failure(error)
            return respond({"error": "provider_unavailable", **failure}, 503,
                           retry_after=failure.get("retry_after_seconds"))
        finally:
            slots.release()

    def try_zero_cost_query(environ, start_response, *, body_bytes: bytes):
        """Serve valid requests that need 0 LLM calls (cache/meta/direct) without consuming AI quota."""
        if answer_uet is not _DEFAULT_ANSWER_UET:
            return None
        origin = environ.get("HTTP_ORIGIN")
        if (environ.get("HTTP_SEC_FETCH_SITE") == "cross-site"
                or (origin and urlsplit(origin).netloc != environ.get("HTTP_HOST"))):
            return None
        if environ.get("CONTENT_TYPE", "").split(";", 1)[0].lower() != "application/json":
            return None
        try:
            payload = json.loads(body_bytes)
        except (ValueError, UnicodeDecodeError, RecursionError):
            return None
        if not isinstance(payload, dict) or payload.keys() - {"question", "admission_year", "history", "last_turn_meta"}:
            return None
        question = payload.get("question")
        year = payload.get("admission_year")
        history = payload.get("history")
        last_turn_meta = payload.get("last_turn_meta")
        if last_turn_meta is not None and not isinstance(last_turn_meta, dict):
            return None
        try:
            validate_history(history)
        except ValueError:
            return None
        if (not isinstance(question, str) or not question.strip() or len(question) > 1500
                or (year is not None and (type(year) is not int or not 2000 <= year <= 2099))):
            return None
        if not slots.acquire(blocking=False):
            return None
        request_id = uuid4().hex
        try:
            raw_q = question.strip()
            cache_key = answer_cache.make_key(
                raw_q, year, history, generation_mode, resolved_scope=_meta_cache_scope(last_turn_meta)
            )
            cached = answer_cache.get(cache_key)
            if cached is None and history and not _CONTEXT_ANAPHORA_RE.search(fold_text(raw_q)):
                st_key = answer_cache.make_key(raw_q, year, None, generation_mode)
                st_hit = answer_cache.get(st_key)
                if st_hit is not None and st_hit.get("policy_reason") in {"banter", "general_knowledge", "task_refusal"}:
                    cached = st_hit
            if cached is not None:
                return _json_response({**cached, "snapshot": snapshot, "cache_hit": True, "request_id": request_id}, start_response, 200)
            unsupported = _unsupported_exam_response(raw_q, items, year)
            if unsupported is not None:
                return _json_response({**unsupported, "snapshot": snapshot, "request_id": request_id}, start_response, 200)
            effective_q = _normalize_web_question(raw_q)
            with capture_request():
                answer = answer_uet(
                    effective_q,
                    bm25,
                    dense,
                    _NoLLMProbe(),
                    selected_year=year,
                    history=history,
                    generation_mode=generation_mode,
                    allow_provider_fallback=False,
                )
            answer = _reconcile_citation_year(_dedup_citation_titles(answer))
            answer_cache.put(cache_key, answer)
            return _json_response({**answer, "snapshot": snapshot, "request_id": request_id}, start_response, 200)
        except _NeedsLLMError:
            return None
        finally:
            slots.release()

    dispatch.validate_query_request = validate_query_request
    dispatch.try_zero_cost_query = try_zero_cost_query
    return dispatch
