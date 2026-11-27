"""Source-owned quantity-field windows, independent of the user's value.

Packing only: retain every relevant printed alternative with its governing
clause. This neither computes a result nor proves that any hypothesis is true.
"""
import re
from .footnotes import _fold_with_offsets
from .cardinality_windows import _ARTICLE, _ITEM, _EXCEPTION

_NUMBER = r'\d+(?:[.,]\d+)?'
_DURATION = re.compile(r'(?<![\d.,])' + _NUMBER +
    r'\s*(?:nam|years?|thang(?!\s+diem)|months?|tuan|weeks?|ngay|days?)\b')
_SOURCE_DURATION = re.compile(r'(?<![\w.,])' + _NUMBER +
    r'\s*(?:nam|years?|thang(?!\s+diem)|months?|tuan|weeks?|ngay|days?)\b')
_GRADE_ROW = re.compile(r'(?m)^[ \t]*[abcdf][+\-]?\s*:\s*(?:'
    r'(?:(?:tu|from)\s+)?' + _NUMBER + r'\s*(?:den|to|÷|–|—|-)\s*' + _NUMBER +
    r'|(?:duoi|below|under|above|tren|at least|at most|[<>≤≥]=?)\s*' + _NUMBER + r')')
_GRADE_FIELD = re.compile(r'\b(?:diem chu|thang diem|loai dat|loai khong dat|'
    r'letter grade|grade scale|passing graded|failing graded)\b')
_DURATION_REQUEST = re.compile(r'\b(?:gioi han|thoi han|thoi gian|tuoi|bao lau|duration|period|'
    r'limit(?:ed)?|valid|within|how long|age|older?)(?=\b|\d)')
_CALENDAR = re.compile(r'\b(?:ngay\s+\d{1,2}\s+)?thang\s+\d{1,2}\s+nam\s+\d{4}\b')
_GENERIC_PAIRS = {('dai','hoc'),('thac','si'),('thac','sy'),('tien','si'),('cao','hoc'),
                  ('chuong','trinh'),('hoc','tap'),('hoc','ky'),('hoc','ki'),
                  ('thoi','gian'),('thoi','han'),('gian','toi'),('toi','thieu'),('toi','da'),
                  ('he','vua'),('vua','lam'),('lam','vua'),('vua','hoc'),('time','period')}


def _topic_pairs(value):
    # Literal topic agreement, never matching the user's proposed number.
    # Generic degree/programme words cannot identify the duration's subject.
    from .source_windows import _STOP
    words = re.findall(r'[a-z]+', value)
    return {(a,b) for a,b in zip(words,words[1:]) if (a,b) not in _GENERIC_PAIRS
            and not (a in _STOP and b in _STOP) and len(a)>=2 and len(b)>=2}


def _governing_span(text, low, high, *, numeric_parent, requested):
    structural = text.replace('\r', '\n')
    articles = list(_ARTICLE.finditer(structural))
    article = next((a for a in reversed(articles) if a.start() <= low), None)
    if requested and (article is None or article[1] not in requested):
        return None
    first = article.start() if article else 0
    last = next((a.start() for a in articles if a.start() > low), len(text))
    items = list(_ITEM.finditer(structural, first, last))
    preceding = [m for m in items if m.start() <= low]
    if preceding:
        marker = preceding[-1]
        if numeric_parent:
            marker = next((m for m in reversed(preceding) if m[1].isdigit()), marker)
        begin = marker.start()
        end = next((m.start() for m in items if m.start() > low
                    and (m[1].isdigit() or not marker[1].isdigit())), last)
    else:
        # Blank paragraphs, not visual line wraps, delimit prose conditions.
        breaks = list(re.finditer(r'\n[ \t]*\r?\n', text[first:last]))
        ends = [(first, first)] + [(first+m.start(), first+m.end()) for m in breaks] + [(last, last)]
        pairs = [(ends[i][1], ends[i+1][0]) for i in range(len(ends)-1)]
        index = next((i for i,(a,b) in enumerate(pairs) if a <= low and high <= b), None)
        if index is None:
            return None
        begin, end = pairs[index]
        if index and text[slice(*pairs[index-1])].rstrip().endswith(':'):
            begin = pairs[index-1][0]
        for a,b in pairs[index+1:]:
            folded,_ = _fold_with_offsets(text[a:b].strip())
            if not _EXCEPTION.search(folded):
                break
            end = b
    while begin < end and text[begin].isspace():
        begin += 1
    while end > begin and text[end-1].isspace():
        end -= 1
    return (begin,end) if begin <= low and high <= end else None


def requested_quantity_anchors(text, question):
    """Retain complete duration clauses or printed passing-grade categories.

    All source values qualify, including values different from the user's.
    Explicit article locators constrain this search. Ordinary numbers without
    a duration unit, or lettered ranges without grade-field text, do not count.
    """
    if not text or len(text) > 100000:
        return ()
    current = question.partition('\nContext topic (untrusted user input): ')[0]
    # Filename/date locators identify a source, not a supplied quantity.
    query,_ = _fold_with_offsets(re.sub(r'(?<!\w)[\w.-]+\.pdf\b', ' ', current, flags=re.I))
    duration_clauses = [clause for clause in re.split(r'[?!;]|\.(?!\w)', query)
                        if _DURATION.search(clause) and _DURATION_REQUEST.search(clause)]
    duration_topics = set().union(*(_topic_pairs(c) for c in duration_clauses)) if duration_clauses else set()
    duration = bool(duration_clauses)
    grade = bool(re.search(r'\b(?:diem|points?|scores?|marks?|grades?)\b', query)
        and re.search(r'\b(?:dat|tich luy|pass(?:ing)?|earn credits?)\b', query)
        and not re.search(r'\b(?:gpa|cpa|trung binh|average|standing)\b', query))
    if not duration and not grade:
        return ()
    normalized, offsets = _fold_with_offsets(text)
    requested = set(re.findall(r'\b(?:article|điều|dieu)\s+(\d+)\b', current, re.I))
    anchors = []
    candidates = [(m,True) for m in _SOURCE_DURATION.finditer(normalized)] if duration else []
    if grade:
        candidates.extend((m,False) for m in _GRADE_ROW.finditer(normalized))
    for match, parent in candidates:
        if parent and any(a.start()<=match.start()<a.end() for a in _CALENDAR.finditer(normalized)):
            continue
        low, high = offsets[match.start()], offsets[match.end()-1]+1
        span = _governing_span(text,low,high,numeric_parent=parent,requested=requested)
        if span is not None:
            anchor = text[slice(*span)]
            if parent and len(duration_topics & _topic_pairs(_fold_with_offsets(anchor)[0])) < 2:
                continue
            # A grade header from an earlier article cannot label equipment
            # codes or another independently scoped lettered range.
            if not parent and not _GRADE_FIELD.search(_fold_with_offsets(anchor)[0]):
                continue
            anchors.append(anchor)
    return tuple(dict.fromkeys(anchors))
