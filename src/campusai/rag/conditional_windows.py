"""Source-only focus spans for conditional questions, never answer proofs."""
from __future__ import annotations

import re
import math
from collections import Counter
from decimal import Decimal

from .course_credits import folded

_STOP = set(('a an the of to for and or in is are be with as at by from than that this '
    'la va cua cho cac nhung mot duoc theo trong tai co da thi nay khi neu chi phai '
    'if only must can may could would should does do not no without allowed permitted '
    'khong ko dc duoc em toi minh ban gi nao nhieu hay thi se den tu len tro hoc vien ma e tan '
    'students student truong school university college institute institution sinh').split())
_ITEM = re.compile(r'(?m)^[ \t]*(?P<label>\d+|[a-zđ])[.)](?!\d)(?=\s|$)[ \t]*(?:\n[ \t]*)?', re.I)
_ARTICLE = re.compile(r'(?mi)^[ \t]*(?:article|điều|dieu|section|chapter)\s+\d+\s*[.:)]')
_CONDITION = re.compile(r'\b(?:chi khi|voi dieu kien|truong hop|neu|phai|when|in case|only if|provided that|'
                        r'subject to|unless|if|must|required)\b')
_QUESTION = re.compile(r'\b(?:dieu kien|neu|khong|ko|duoc|dc|phai|co on|'
                       r'conditions?|if|without|unless|allowed|permitted|must|need|eligible|can|may)\b')


def _terms(text):
    value = re.sub(r'\bbao nhieu\b', ' ', folded(text))
    values = set(re.findall(r'[^\W\d_]+', value)) - _STOP
    return {v[:-1] if re.fullmatch(r'[a-z]{4,}s', v) and not v.endswith('ss') else v
            for v in values if len(v) >= 2}


def _numbers(text):
    return {Decimal(n.replace(',', '.')) for n in re.findall(
        r'(?<![\w.,])\d+(?:[.,]\d+)?(?![\w.,])', text)}


def conditional_item_spans(text: str, question: str) -> tuple[tuple[int, int], ...]:
    """Return all relevant, complete literal items in this passage.

    No quantities are inferred or conditions applied. Offsets retain original
    bytes/line endings. A lettered child includes its printed parent lead-in;
    if that contiguous source span cannot fit, callers leave it to packing.
    """
    query = folded(question.partition('\nContext topic (untrusted user input): ')[0])
    if not _QUESTION.search(query):
        return ()
    terms = _terms(query)
    if len(terms) < 2:
        return ()
    # CRLF becomes two same-length newline characters so offsets stay exact.
    structural = text.replace('\r', '\n')
    markers = list(_ITEM.finditer(structural))
    if not markers:
        return ()
    numbers = _numbers(query)
    articles = list(_ARTICLE.finditer(structural))
    candidates = []
    parent = None
    for index, marker in enumerate(markers):
        end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
        boundary = next((a.start() for a in articles if marker.end() <= a.start() < end), None)
        if boundary is not None:
            end = boundary
        body = text[marker.end():end].strip()
        if marker['label'].isdigit():
            parent = marker
            # A conditional lead-in ending with a colon governs its children.
            # Do not treat the heading alone as the complete requirement.
            if body.endswith(':') and index + 1 < len(markers) and not markers[index + 1]['label'].isdigit():
                end = next((m.start() for m in markers[index + 1:] if m['label'].isdigit()), len(text))
                boundary = next((a.start() for a in articles if marker.end() <= a.start() < end), None)
                if boundary is not None:
                    end = boundary
                body = text[marker.end():end].strip()
        if not body or not re.search(r'[.;!?]\s*$', body):
            continue
        norm = folded(body)
        if not _CONDITION.search(norm):
            continue
        overlap = terms & _terms(body)
        if len(overlap) < 2:
            continue
        # An exact requested value disambiguates a bound; topic overlap is
        # still mandatory so an article number/other subject cannot win.
        score = (bool(numbers & _numbers(body)), len(overlap))
        start = marker.start()
        if not marker['label'].isdigit() and parent is not None:
            if not any(parent.start() < a.start() < start for a in articles):
                start = parent.start()
        while end > start and text[end - 1].isspace():
            end -= 1
        candidates.append((score, start, end))
    if not candidates:
        return ()
    # A literal requested bound can identify an item. Without that anchor,
    # differing word counts cannot safely choose between topical conditions
    # (e.g. submitting a form and the consequence of not submitting it).
    # Preserve every matching alternative or leave the existing window alone.
    bounded = any(score[0] for score, _, _ in candidates)
    return tuple(dict.fromkeys((start, end) for score, start, end in candidates
                              if not bounded or score[0]))


def conditional_window(text: str, question: str, limit: int, *, current: str = '') -> str | None:
    """Keep every matching alternative in one unchanged source window, if it fits."""
    spans = conditional_item_spans(text, question)
    if not spans or all(text[a:b] in current for a, b in spans):
        return None
    start, end = min(a for a, _ in spans), max(b for _, b in spans)
    if end - start > limit:
        return None
    target = text[start:end]
    # A generic obligation later in the passage must not evict an already
    # more specific source window. Exact requested bounds are stronger than
    # repeated topical vocabulary; otherwise compare distinctive coverage.
    query_terms = _terms(question.partition('\nContext topic (untrusted user input): ')[0])
    lines = text.splitlines()
    counts = Counter(term for line in lines for term in _terms(line))
    def relevance(value):
        return sum(math.log1p(len(lines) / (counts[t] + 1))
                   for t in query_terms & _terms(value))
    values = _numbers(question)
    new_bound = bool(values & _numbers(_ITEM.sub('', target.replace('\r', '\n')))) and not bool(values & _numbers(current))
    if current and not new_bound and relevance(target) < relevance(current):
        return None
    # Retain the printed article lead-in when it fits. Otherwise keep the
    # maximum available contiguous surrounding prose, starting on a line.
    articles = [m for m in _ARTICLE.finditer(text.replace('\r', '\n')) if m.start() < start]
    if articles and end - articles[-1].start() <= limit:
        start = articles[-1].start()
    else:
        earliest = max(0, end - limit)
        lines = [m.end() for m in re.finditer(r'\r\n|\r|\n', text)]
        candidates = [i for i in [0, *lines, start] if earliest <= i <= start]
        start = min(candidates)
    finish = min(len(text), start + limit)
    if finish < len(text):
        lines = [m.start() for m in re.finditer(r'\r\n|\r|\n', text[end:finish])]
        if lines:
            finish = end + lines[-1]
        else:
            finish = end
    return text[start:finish].rstrip()
