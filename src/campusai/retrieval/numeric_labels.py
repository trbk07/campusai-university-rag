"""Separate joined prose quantities from identifier-shaped query tokens."""
import re
import unicodedata


# Ordinary bound/unit/label words, not an institution or course-code catalog.
# Do not split the question or alter original source strings.
_WORDS = frozenset('thang trong tu den duoi tren nam khoa bac diem la dat can them con co '
    'nhat nhieu it hon qua muc len theo voi toi thieu da '
    'from to under below above over within between at least most min max minimum maximum '
    'score grade scale semester term year years month months week weeks day days '
    'credit credits chapter section level'.split())
_JOINED = re.compile(r'([A-Za-zĐđ]+)(\d+)\Z')
_CODE_CUE = re.compile(r'\b(?:ma(?:\s+(?:hoc\s+phan|mon(?:\s+hoc)?))?|'
    r'(?:course|module|subject)(?:\s+code)?|code|hoc\s+phan|mon(?:\s+hoc)?)'
    r'\s*[:#]?\s*[\x22\x27`]*\Z')
_EXPLICIT_CODE_CUE = re.compile(r'^(?:ma\b|code\b|(?:course|module|subject)\s+code\b)')
_UNIT_AFTER = re.compile(r'^(?:[,.]\d+)?\s*(?:tin\s+chi|tc|credits?|diem|points?|'
    r'nam|years?|thang|months?|tuan|weeks?|ngay|days?|hoc\s+ky|semesters?)\b')
_RANGE_AFTER = re.compile(r'^\s*(?:den|to)(?=\s*\d)')


def _fold(value):
    text = unicodedata.normalize('NFD', value.casefold()).replace('đ','d')
    return ''.join(c for c in text if not unicodedata.combining(c))


def joined_numeric_label(query: str, start: int, end: int) -> bool:
    """Conservative quantity view; explicit codes and uppercase IDs win.

    Separated identifiers (AB-12, AB_12, AB.12) never qualify. Ambiguous
    uppercase words remain identifiers unless the caller has other proof.
    """
    match = _JOINED.fullmatch(query[start:end])
    if not match or match[1].isupper() or match[1].casefold() not in _WORDS:
        return False
    cue = _CODE_CUE.search(_fold(query[max(0,start-120):start]))
    after = _fold(query[end:])
    if cue is None:
        # Short prefixes are also common real course IDs (it101, co101).
        # Require a literal unit/range cue before treating them as prose.
        if len(match[1]) <= 2:
            return bool(_UNIT_AFTER.match(after) or _RANGE_AFTER.match(after))
        return True
    if _EXPLICIT_CODE_CUE.match(cue[0]):
        return False
    # "học phần trong40 tín chỉ" counts a workload; "học phần trong40 có
    # mấy tín chỉ" names an identifier. An explicit mã/code cue still wins.
    return bool(_UNIT_AFTER.match(after))
