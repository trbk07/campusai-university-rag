"""Verify typed score applications against literal, source-defined bands."""
from dataclasses import dataclass
import re
from decimal import Decimal
from .course_credits import folded
from .footnotes import _fold_with_offsets

N=r'\d{1,12}(?:[.,]\d{1,6})?'
INPUT=re.compile(r'\bdiem ren luyen\s*(?:(?:muc|la|duoc|dat)\s+){0,2}[:=]?\s*('+N+r')(?![\w.,])')
RANGE=re.compile(r'(?:^|[;\n])\s*([^:;\n.!?]{1,60}):\s*tu\s+('+N+r')\s+den\s+'
                 r'(?:(duoi|can)\s+)?('+N+r')\s*(?:diem)?\s*(?=[;.!?\n]|$)')
BELOW=re.compile(r'(?:^|[;\n])\s*([^:;\n.!?]{1,60}):\s*duoi\s+('+N+r')\s*(?:diem)?\s*(?=[;.!?\n]|$)')


@dataclass(frozen=True)
class Band:
    lower: Decimal | None
    upper: Decimal
    upper_closed: bool

    def contains(self,value):
        return (self.lower is None or self.lower<=value) and (value<=self.upper if self.upper_closed else value<self.upper)


def bands(texts):
    found={}
    for text in texts:
        structural='\n'.join(folded(line) for line in str(text).splitlines())
        for match in RANGE.finditer(structural):
            label=' '.join(match[1].split())
            interval=Band(Decimal(match[2].replace(',','.')),Decimal(match[4].replace(',','.')),not match[3])
            if interval.lower>interval.upper:return None
            if label in found and found[label]!=interval:return None
            found[label]=interval
        for match in BELOW.finditer(structural):
            label=' '.join(match[1].split())
            interval=Band(None,Decimal(match[2].replace(',','.')),False)
            if label in found and found[label]!=interval:return None
            found[label]=interval
    return found


def conduct_application_view(answer,supported,question,*,evidence=()):
    """Mask only a score occurrence whose explicit classification is proved.

    Labels, values and interval boundaries come from source text. No school,
    fixed classification scale or benchmark answer supplies the result.
    """
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    values={Decimal(m[1].replace(',','.')) for m in INPUT.finditer(query)}
    if not values:return None
    if len(values)!=1:return False
    if re.search(r'\b(?:ky luat|canh cao|khien trach|ngoai le|disciplin\w*)\b',query):return None
    if not any('diem ren luyen' in folded(q) for q in evidence):return None
    available=bands(evidence);verified=bands(supported)
    if available is None:return False
    if not available:return None
    if not verified:return False
    if any(label not in available or available[label]!=band for label,band in verified.items()):return False
    value=next(iter(values))
    if sum(b.contains(value) for b in available.values())!=1:return False
    text,offsets=_fold_with_offsets(answer)
    if re.search(r'\b(?:chac chan|tu dong|du moi dieu kien|guaranteed|automatically)\b',text):return False
    labels='|'.join(re.escape(s) for s in sorted(available,key=len,reverse=True))
    predicate=re.compile(r'^\s*(?:(chua|khong)\s+)?(?:(?:da|duoc)\s+)?'
        r'(?:thuoc|dat|xep)(?:\s+(?:muc|loai))*\s+('+labels+r')\b')
    spans=[]
    for match in INPUT.finditer(text):
        if Decimal(match[1].replace(',','.'))!=value:return False
        conclusion=predicate.match(text[match.end():])
        if conclusion is None:
            if re.match(r'^\s*(?:(?:chua|khong|da|duoc)\s+)*(?:thuoc|dat|xep)\b',text[match.end():]):return False
            continue
        if conclusion[2] not in verified:return False
        belongs=verified[conclusion[2]].contains(value)
        if belongs==bool(conclusion[1]):return False
        spans.append(match.span(1))
    for start,end in sorted(set(spans),reverse=True):
        left,right=offsets[start],offsets[end-1]+1
        answer=answer[:left]+' '*(right-left)+answer[right:]
    return answer if spans else None


TERM = r'(?:hoc k[yi] dau(?: cua)?(?: khoa(?: hoc)?)?|(?:cac )?hoc k[yi] tiep theo)'
WARNING_INPUT=re.compile(r'\bdiem trung binh(?: chung)?\s+('+TERM+r')\s*(?:la\s+)?('+N+r')(?![\w.,])')
WARNING_BOUND=re.compile(r'\bduoi\s+('+N+r')\s+doi voi\s+('+TERM+r')\b')


def _term(value):return 'first' if re.search(r'\bdau\b',value) else 'later'


def local_term_comparison_view(answer,supported,question,*,evidence=()):
    """Prove a local score/bound comparison without deciding all warning grounds."""
    def scope(text):
        later=bool(re.search(r'\b(?:hoc ky chinh sau ky dau|cac hoc ky tiep theo)\b',text))
        first=bool(re.search(r'\bhoc ky dau\b',text))
        return None if first==later else 'first' if first else 'later'
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    term=scope(query)
    field=re.compile(r'\bdiem trung binh hoc ky\s+la\s*('+N+r')(?!\w|[.,]\d)')
    operands={Decimal(m[1].replace(',','.')) for m in field.finditer(query)}
    if term is None or len(operands)!=1:return None
    value=next(iter(operands))
    def bounds(texts):
        found=set()
        for raw in texts:
            text=folded(str(raw))
            if 'diem trung binh hoc ky' not in text:continue
            if re.search(r'\b(?:ngoai tru|ngoai le|unless|except)\b',text):return None
            found.update(Decimal(m[1].replace(',','.')) for m in WARNING_BOUND.finditer(text) if _term(m[2])==term)
        return found
    limits=bounds(supported)
    if not limits:return None
    if len(limits)!=1 or bounds(evidence)!=limits:return False
    limit=next(iter(limits));text,offsets=_fold_with_offsets(answer);spans=[]
    comparison=re.compile(r'^\s+o\s+(?P<term>hoc ky chinh sau ky dau|cac hoc ky tiep theo|hoc ky dau)\s*'
        r'\(\s*(?P<negative>khong\s+)?thoa dieu kien duoi\s+('+N+r')\s*\)')
    for match in field.finditer(text):
        conclusion=comparison.match(text[match.end():])
        if conclusion is None:continue
        if Decimal(match[1].replace(',','.'))!=value:return False
        if scope(conclusion['term'])!=term or Decimal(conclusion[3].replace(',','.'))!=limit:return False
        if bool(conclusion['negative'])==(value<limit):return False
        prefix=re.split(r'[!?;]|\.(?!\d)',text[:match.start()])[-1]
        if re.search(r'\b(?:phai|bat buoc|must|required)\b',prefix):return False
        spans.append(match.span(1))
    if not spans:return None
    from .typed_numeric import mask
    return mask(answer,offsets,spans)


def warning_application_view(answer,supported,question,*,evidence=()):
    """Check one term's strict warning threshold, not all warning grounds."""
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    inputs={(_term(m[1]),Decimal(m[2].replace(',','.'))) for m in WARNING_INPUT.finditer(query)}
    if len(inputs)!=1:return None
    scope,value=next(iter(inputs))
    def bounds(texts):
        values=set()
        for raw in texts:
            text=folded(raw)
            if not ('canh bao hoc tap' in text and 'diem trung binh' in text):continue
            if re.search(r'\b(?:ngoai tru|ngoai le|truong hop|unless|except)\b',text):return None
            matches=list(WARNING_BOUND.finditer(text))
            # An additional unscoped lower bound may be an exception.
            if len(re.findall(r'\bduoi\s+'+N+r'\b',text))!=len(matches):return None
            values.update(Decimal(m[1].replace(',','.')) for m in matches if _term(m[2])==scope)
        return values
    limits=bounds(supported);quoted=bounds(evidence)
    if limits is None or quoted is None:return False
    if len(limits)>1 or quoted!=limits:return False
    if not limits:return None
    threshold=next(iter(limits));applies=Band(Decimal(0),threshold,False).contains(value)
    text,offsets=_fold_with_offsets(answer);spans=[]
    for match in WARNING_INPUT.finditer(text):
        if (_term(match[1]),Decimal(match[2].replace(',','.')))!=(scope,value):return False
        conclusion=re.match(r'\s*(?:se\s+)?(?:(khong)\s+)?bi canh bao\b',text[match.end():])
        if conclusion is None:continue
        negative=bool(conclusion[1])
        if negative==applies:return False
        if negative and not re.search(r'\b(?:theo (?:rieng )?(?:nguong|tieu chi|dieu kien)|rieng (?:nguong|tieu chi))\b',text):return False
        spans.append(match.span(2))
    for match in WARNING_BOUND.finditer(text):
        if _term(match[2])==scope and Decimal(match[1].replace(',','.'))!=threshold:return False
    for start,end in sorted(set(spans),reverse=True):
        left,right=offsets[start],offsets[end-1]+1
        answer=answer[:left]+' '*(right-left)+answer[right:]
    return answer if spans else None
