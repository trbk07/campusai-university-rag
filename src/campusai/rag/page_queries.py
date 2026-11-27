"""Bounded physical page selections; never expand user-sized numeric ranges."""
import re

PAGE_REQUEST = re.compile(r'\b(?:pages?|trang)\s+(\d+)(?:\s*(?:[-–]|đến|den|to|through)\s*(\d+))?', re.I)
FIRST_PAGE_REQUEST = re.compile(r'\b(?:first\s+page|trang\s+(?:đầu(?:\s+tiên)?|dau(?:\s+tien)?))\b',re.I)


def page_intervals(question):
    intervals=[(int(start), int(end or start)) for start,end in PAGE_REQUEST.findall(question)]
    for match in FIRST_PAGE_REQUEST.finditer(question):
        # A chapter's opening page is not physical PDF page one. Such a
        # content-relative locator still needs normal source resolution.
        if re.match(r'\s*(?:(?:of|in|của|cua|trong)\s+)?(?:the\s+)?'
                    r'(?:chapter|section|article|chương|chuong|mục|muc|điều|dieu)\b',
                    question[match.end():],re.I):continue
        if (1,1) not in intervals:intervals.append((1,1))
    return intervals


def select_physical_pages(question, count, *, maximum=12):
    intervals = page_intervals(question)
    if not intervals:
        return None, None
    if any(start < 1 or end < start or end > count for start,end in intervals):
        return [], 'page_scope_unavailable'
    # Iterate only the actual validated PDF count, not an attacker's range.
    selected = [page for page in range(1,count+1) if any(start <= page <= end for start,end in intervals)]
    if len(selected) > maximum:
        return [], 'page_scope_too_large'
    return selected, None
