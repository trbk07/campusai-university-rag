"""Retain the literal governing predicate of a subordinate source list item."""
import re

_HEADER=re.compile(r'(?mi)^[ \t]*(?:\d+(?:\.\d+)*[.)]\s*)?'
    r'[^\n:]{1,180}\b(?:khi|if|when)\s*:[ \t]*$')
_ITEM=re.compile(r'^\s*([a-zđ])\)\s+',re.I)
_ORDER={label:index for index,label in enumerate('abcdđefghijklmnopqrstuvwxyz')}


def governing_list_start(source,left):
    """Return a proven contiguous list parent, never a nearby unrelated title."""
    following=_ITEM.match(source[left:])
    if following is None or following[1].casefold() not in _ORDER:return None
    headings=list(_HEADER.finditer(source[:left]))
    if not headings:return None
    heading=headings[-1];previous='';markers=[]
    for line in source[heading.end():left].strip('\r\n').splitlines():
        if not line.strip():return None
        item=_ITEM.match(line)
        if item:
            label=item[1].casefold()
            if label not in _ORDER:return None
            if markers and _ORDER[label]<=_ORDER[markers[-1]]:return None
            markers.append(label)
        elif (not previous or previous.rstrip().endswith(('.', ';', '?', '!'))
              or re.match(r'^\s*(?:\d+[.)]|điều\b|article\b|chapter\b|chương\b)',line,re.I)):
            return None
        previous=line
    if markers and _ORDER[following[1].casefold()]<=_ORDER[markers[-1]]:return None
    return heading.start()
