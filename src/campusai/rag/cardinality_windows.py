"""Literal counted-rule anchors for checking a user's quantity hypothesis.

This selects source text only. It never equates the user's count with policy,
chooses a numeric answer, or rewrites a source value/exception.
"""
import re

from .footnotes import _fold_with_offsets

_NUMBER = r'(?:\d{1,4}|mot|hai|ba|bon|nam|sau|bay|tam|chin|muoi|one|two|three|four|five|six|seven|eight|nine|ten|single)'
_REQUEST = re.compile(r'\b(?:dung|chi(?:\s+co)?|toi thieu|toi da|it nhat|nhieu nhat|khong qua|'
                      r'exactly|only|at least|at most|no more than)\s+' + _NUMBER + r'\s+')
_OBJECT_END = re.compile(r'\b(?:dung|khong|thoi|nhi|a|phai|thi|deu|ma|cho|theo|o|tai|cua|trong|'
                         r'right|correct|is|are|per|for|in|at|from|please|without|regardless|with|of)\b')
_ITEM = re.compile(r'(?m)^[ \t]*(\d+|[a-zđ])[.)](?!\d)(?=\s|$)[ \t]*', re.I)
_ARTICLE = re.compile(r'(?mi)^[ \t]*(?:article|điều|dieu|section|chapter)\s+(\d+)\s*[:.)]')
_EXCEPTION = re.compile(r'^(?:ngoai le|rieng|tru\b|doi voi\b|except\b|unless\b|however\b)', re.I)


def _objects(question):
    current = question.partition('\nContext topic (untrusted user input): ')[0]
    normalized, _ = _fold_with_offsets(current)
    labels = []
    requests = list(_REQUEST.finditer(normalized))
    for index, match in enumerate(requests):
        end = requests[index+1].start() if index+1 < len(requests) else len(normalized)
        tail = re.split(r'[,.!?;:\n]', normalized[match.end():end], maxsplit=1)[0]
        tail = re.sub(r'\b(?:and|or|va|hay)\s*$', '', tail).strip()
        tail = _OBJECT_END.split(tail, maxsplit=1)[0].strip()
        words = re.findall(r'[^\W\d_]+', tail)
        if (not 1 <= len(words) <= 6 or len(words) == 1 and len(words[0]) < 6
                or re.search(r'\d', tail)):
            continue
        labels.append(tuple(words))
    return tuple(dict.fromkeys(labels))


def _label_pattern(words):
    # Optional English plural spelling is a recall aid, never quote editing.
    def word(value):
        if re.fullmatch(r'[a-z]{4,}', value) and not value.endswith('ss'):
            stem = value[:-1] if value.endswith('s') else value
            return re.escape(stem) + r's?'
        return re.escape(value)
    return r'\s+'.join(word(value) for value in words)


def counted_field_query(question):
    """Retrieve the named field, without treating the claimed count as policy."""
    return ' '.join(' '.join(words) for words in _objects(question))


def counted_rule_anchors(text, question):
    """Return complete literal numbered items (or qualified paragraphs).

    Every matching source count is retained, including counts different from
    the hypothesis. Parent items govern their children. Explicit article
    locators keep priority, and an oversized complete span stays oversized so
    the packer can decline it rather than silently remove its qualification.
    """
    objects = _objects(question)
    if not objects or not text or len(text) > 100000:
        return ()
    normalized, offsets = _fold_with_offsets(text)
    structural = text.replace('\r', '\n')  # Same-length offsets, including CR-only text.
    articles = list(_ARTICLE.finditer(structural))
    requested = set(re.findall(r'\b(?:article|điều|dieu)\s+(\d+)\b', question, re.I))
    items = list(_ITEM.finditer(structural))
    paragraphs = []
    start = offset = 0
    for line in text.splitlines(keepends=True):
        if not line.strip():
            if text[start:offset].strip():
                paragraphs.append((start, offset))
            start = offset+len(line)
        offset += len(line)
    if text[start:].strip():
        paragraphs.append((start, len(text)))
    anchors = []
    for words in objects:
        source_number = _NUMBER + r'(?:\s*\(\s*' + _NUMBER + r'\s*\))?'
        pattern = re.compile(r'(?<!\w)' + source_number + r'\s+' + _label_pattern(words) + r'(?!\w)')
        for match in pattern.finditer(normalized):
            low, high = offsets[match.start()], offsets[match.end()-1]+1
            article = next((a for a in reversed(articles) if a.start() <= low), None)
            if requested and (article is None or article[1] not in requested):
                continue
            article_start = article.start() if article else 0
            article_end = next((a.start() for a in articles if a.start() > low), len(text))
            preceding = [m for m in items if article_start <= m.start() <= low]
            if preceding:
                marker = preceding[-1]
                # Numeric parent scope and every lettered alternative remain
                # visible, rather than exposing a child as a universal rule.
                parent = next((m for m in reversed(preceding) if m[1].isdigit()), None)
                if parent:
                    marker = parent
                end = next((m.start() for m in items if m.start() > low
                            and (m[1].isdigit() or not marker[1].isdigit())), article_end)
                end = min(end, article_end)
                low = marker.start()
            else:
                indices = [i for i, (a, b) in enumerate(paragraphs) if a <= low and high <= b]
                if len(indices) != 1:
                    continue
                index = indices[0]
                low, end = paragraphs[index]
                if index and text[slice(*paragraphs[index-1])].rstrip().endswith(':'):
                    low = paragraphs[index-1][0]
                for a, b in paragraphs[index+1:]:
                    folded, _ = _fold_with_offsets(text[a:b].strip())
                    if not _EXCEPTION.search(folded):
                        break
                    end = b
            while low < end and text[low].isspace():
                low += 1
            while end > low and text[end-1].isspace():
                end -= 1
            anchor = text[low:end]
            if anchor and re.search(r'[.;!?]\s*$', anchor):
                anchors.append(anchor)
    return tuple(dict.fromkeys(anchors))
