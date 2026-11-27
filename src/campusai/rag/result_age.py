"""Prove a reported completion age against a literal recognition deadline.

Only the typed age occurrence in the local negative application is masked.
Policy amounts and every other numeric occurrence retain normal validation.
"""
import re
from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N, number, mask

BOUND=re.compile(r'\bthoi diem hoan thanh khong qua\s+('+N+r')\s+nam\s+tinh toi thoi diem xet cong nhan\b')
INPUT=re.compile(r'\bhoan thanh\s+cach\s+(?:day\s+)?('+N+r')\s+nam\b')

def application_view(answer,supported,question,*,evidence=()):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    values={number(m[1]) for m in INPUT.finditer(query)}
    if len(values)!=1 or not re.search(r'\bcong nhan\b',query):return None
    def limits(texts):
        found=set()
        for value in texts:
            text=' '.join(folded(str(value)).split())
            if BOUND.search(text) and re.search(r'\b(?:ngoai le|ngoai tru|tru truong hop|unless|except)\b',text):return None
            found.update(number(m[1]) for m in BOUND.finditer(text))
        return found
    verified=limits(supported);quoted=limits(evidence)
    if not verified:return None
    if len(verified)!=1 or quoted!=verified:return False
    value=next(iter(values));limit=next(iter(verified))
    if not 0<limit<value:return None
    text,offsets=_fold_with_offsets(answer);spans=[]
    for match in INPUT.finditer(text):
        if number(match[1])!=value:return False
        prefix=re.split(r'[!?;]|\.(?!\d)',text[:match.start()])[-1]
        if re.search(r'\b(?:phai|bat buoc|required|must)\b',prefix):return False
        if not re.match(r'\s+khong con trong han\b',text[match.end():]):return False
        spans.append(match.span(1))
    return mask(answer,offsets,spans) if spans else None
