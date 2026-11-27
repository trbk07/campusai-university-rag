"""Bounded physical page selections; never expand user-sized numeric ranges."""
import re
import unicodedata

PAGE_REQUEST = re.compile(r'\b(?:pages?|trang)\s+(\d+)(?:\s*(?:[-–]|đến|den|to|through)\s*(\d+))?', re.I)
FIRST_PAGE_REQUEST = re.compile(r'\b(?:first\s+page|trang\s+(?:đầu(?:\s+tiên)?|dau(?:\s+tien)?))\b',re.I)


def page_query_view(question,documents=()):
    from ..retrieval.institution_scope import folded
    question=unicodedata.normalize('NFC',question)
    words=list(re.finditer(r'[^\W_]+',question));values=[folded(word[0]) for word in words]
    labels=[]
    for document in documents:
        metadata=document.get('metadata') or {}
        labels.extend((str(value),False) for value in (document.get('name'),metadata.get('source_name')) if value)
        labels.extend((str(value),True) for value in (metadata.get('institution'),) if value)
        for item in document.get('items',()):
            owner=(item.get('metadata') or {}).get('institution')
            if owner:labels.append((str(owner),True))
    generic=set('truong dai hoc dh university college institute of the hocvien vien'.split())
    variants=set()
    for label,institution in labels:
        tokens=tuple(folded(label).split())
        if tokens:variants.add(tokens)
        if institution:
            tail=list(tokens)
            while tail and tail[0] in generic:tail.pop(0)
            while tail and tail[-1] in generic:tail.pop()
            if len(tail)>=2:variants.add(tuple(tail))
    visible=list(question)
    for tokens in variants:
        for index in range(len(words)-len(tokens)+1):
            if tuple(values[index:index+len(tokens)])==tokens:
                start=words[index].start();end=words[index+len(tokens)-1].end()
                visible[start:end]=' '*(end-start)
    return ''.join(visible)


def page_intervals(question,*,documents=()):
    question=page_query_view(question,documents)
    intervals=[(int(start), int(end or start)) for start,end in PAGE_REQUEST.findall(question)]
    for match in FIRST_PAGE_REQUEST.finditer(question):
        # A chapter's opening page is not physical PDF page one. Such a
        # content-relative locator still needs normal source resolution.
        if re.match(r'\s*(?:(?:of|in|của|cua|trong)\s+)?(?:the\s+)?'
                    r'(?:chapter|section|article|chương|chuong|mục|muc|điều|dieu)\b',
                    question[match.end():],re.I):continue
        if (1,1) not in intervals:intervals.append((1,1))
    return intervals


def select_physical_pages(question, count, *, maximum=12,documents=()):
    intervals = page_intervals(question,documents=documents)
    if not intervals:
        return None, None
    if any(start < 1 or end < start or end > count for start,end in intervals):
        return [], 'page_scope_unavailable'
    # Iterate only the actual validated PDF count, not an attacker's range.
    selected = [page for page in range(1,count+1) if any(start <= page <= end for start,end in intervals)]
    if len(selected) > maximum:
        return [], 'page_scope_too_large'
    return selected, None
