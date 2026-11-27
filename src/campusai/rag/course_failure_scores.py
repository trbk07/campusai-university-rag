"""Prove a below-threshold course failure without inventing an exemption."""
import re

from .course_credits import folded
from .footnotes import _fold_with_offsets
from .grade_ranges import score_input
from .source_list_context import governing_list_start
from .typed_numeric import N,number,mask

_KIND=re.compile(r'\bhoc phan\s+(khong|co)(?: duoc)? tinh tin chi\b')
_BOUND=re.compile(r'\bdiem trung binh hoc phan\s+duoi\s+('+N+r')\s*'
    r'\(\s*thang(?: diem)?\s+('+N+r')\s*\)')
_SCALE=re.compile(r'\bthang(?: diem)?\s+('+N+r')(?!\w|[.,]\d)')
_ALT_POLICY=re.compile(r'(?:tru|ngoai tru)\s+(?:cac )?hoc phan\s+'
    r'(?:co|duoc xac dinh theo|ap dung|duoc ap dung)\s+quy dinh (?:rieng|khac)(?: cua truong)?')
_NO_ALT=re.compile(r'\bkhong co quy dinh (?:rieng khac|rieng|khac)'
    r'(?: cua truong| nao)? ap dung cho hoc phan\b')
_INPUT=re.compile(r'\b(?:muc\s+)?diem\s*(?:(?:la|dat|duoc)\s*)?('+N+r')(?!\w|[.,]\d)'
    r'|(?<![\w.,])('+N+r')\s+diem\b')
_FAIL=re.compile(r'\b(?:chua dat|khong dat)\b')
_PASS=re.compile(r'\b(?:da dat|duoc coi la dat)\b')
_POLICY=re.compile(r'\b(?:nguong|toi thieu|toi da|theo quy dinh)\s*(?:muc\s+)?(?:diem)?\s*$')
_FOREIGN=re.compile(r'^\s*(?:%|(?:usd|vnd|dong|tin chi|tc|credits?|ngay|gio)\b)')


def _bounds(texts,kind,*,governed):
    found=set()
    for original in texts:
        text,_=_fold_with_offsets(str(original));fields=list(_KIND.finditer(text))
        for index,field in enumerate(fields):
            if field[1]!=kind:continue
            end=fields[index+1].start() if index+1<len(fields) else len(text)
            clause=text[field.end():end]
            # The next item's marker precedes its next course-kind phrase.
            clause=re.sub(r'\s*[a-zđ]\)\s*$','',clause)
            flat=' '.join(clause.split());bounds=list(_BOUND.finditer(flat))
            if len(bounds)!=1:return None
            bound=bounds[0]
            if governed:
                line_start=text.rfind('\n',0,field.start())+1
                parent=governing_list_start(text,line_start)
                heading=text[parent:text.find('\n',parent)] if parent is not None else ''
                if not re.search(r'\bkhong dat khi\s*:',heading):return None
            tail=flat[bound.end():].strip(' ,.;:')
            exception=bool(tail)
            if exception and _ALT_POLICY.fullmatch(tail) is None:return None
            found.add((number(bound[1]),number(bound[2]),exception))
    return found


def application_view(answer,supported,question,*,evidence=()):
    raw=str(question or '').partition('\nContext topic (untrusted user input): ')[0]
    query=folded(raw);kinds={match[1] for match in _KIND.finditer(query)}
    if len(kinds)!=1:return None
    kind=next(iter(kinds));value=score_input(raw)
    if re.search(r'[-−]\s*'+N+r'\s+diem\b',query):return False
    scales={number(match[1]) for match in _SCALE.finditer(query)}
    if value is None or len(scales)!=1:return None
    scale=next(iter(scales))
    if not 0<=value<=scale or not 0<scale<=100:return None
    text,offsets=_fold_with_offsets(answer);applications=[]
    for match in _INPUT.finditer(text):
        group=1 if match[1] is not None else 2
        if number(match[group])!=value:continue
        prefix=text[:match.start()]
        left=max((m.end() for m in re.finditer(r'[!?;]|\.(?!\d)',prefix)),default=0)
        stop=re.search(r'[!?;]|\.(?!\d)',text[match.end():])
        right=match.end()+stop.start() if stop else len(text)
        if not re.search(r'\bhoc phan\b',text[left:right]):continue
        tail=text[match.end():right]
        if _FAIL.search(tail) or re.search(r'\bdat\b',tail):
            applications.append((match,group,prefix,tail))
    if not applications:return None
    verified=_bounds(supported,kind,governed=False)
    quoted=_bounds(evidence,kind,governed=True)
    if not verified or len(verified)!=1 or quoted!=verified:return False
    threshold,source_scale,exception=next(iter(verified))
    if source_scale!=scale or not 0<=threshold<=scale:return None
    if exception and not _NO_ALT.search(query):return False
    spans=[]
    for match,group,prefix,tail in applications:
        if _POLICY.search(prefix):return False
        if _FOREIGN.match(text[match.end():]):return False
        if re.search(r'\bkhong phai\s+(?:la\s+)?(?:chua|khong) dat\b',tail):return False
        if re.search(r'\bdat\b',_FAIL.sub(' ',tail)):return False
        if _FAIL.search(tail):
            if value>=threshold:return False
            spans.append(match.span(group))
    return mask(answer,offsets,spans) if spans else None
