"""Source-bound weighted means of explicitly hypothetical component marks.

Only verified operand/result occurrences are removed from ordinary numeric
checks. Source policy, unrelated quantities and document ownership retain the
normal grounding checks. No expression is evaluated as executable code.
"""
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP, localcontext
import re

from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N,number,mask

_FIELD=r'(?:diem trung binh(?: cua)?(?: mot)? hoc phan|diem hoc phan|course (?:grade|score|average))'
_MEAN=re.compile(r'\b'+_FIELD+r'\b[^.!?;]{0,180}\b(?:trung binh (?:co )?trong so|weighted (?:average|mean))\b')
_SCALE=re.compile(r'\b(?:thang(?: diem)?|scale)\s+('+N+r')(?!\w|[.,]\d)')
_DIGITS={'mot':1,'hai':2,'ba':3,'bon':4,'nam':5,'one':1,'two':2,'three':3,'four':4,'five':5}
_ROUND=re.compile(r'\b(?:lam tron den|rounded to)\s+(mot|hai|ba|bon|nam|one|two|three|four|five|[0-6])\s+(?:chu so thap phan|decimal places?)\b')
_LABEL=(r'(?:thi ket thuc(?: hoc phan)?|thi cuoi k[yi]|kiem tra|bai tap|do an|bao cao|chuyen can|'
        r'final exam|coursework|assignment|project|attendance)')
_INPUT=re.compile(r'\b(?:(?:diem|score(?: for)?|mark(?: for)?)\s+)?(?P<label>'+_LABEL+r')\s*'
    r'(?:(?:duoc|la|dat|is|of)\s+)?(?P<score>'+N+r')(?![\w.,])\s*(?:diem|points?)?\s*[,;:]?\s*\(?\s*'
    r'(?:chiem|trong so(?: la)?|weighted at|weight(?: of)?|counts for)\s*(?P<weight>'+N+r')\s*%\s*\)?')
_TERM=r'\(?\s*('+N+r')\s*[*×]\s*('+N+r')\s*(%?)\s*\)?'
_PRODUCT=re.compile(_TERM)
_FORMULA=re.compile(r'(?<![\w.,])(?P<body>'+_TERM+r'(?:\s*\+\s*'+_TERM+r'){0,9})\s*=\s*(?P<result>'+N+r')(?!\w|[.,]\d)')
_SCALAR=re.compile(r'\b'+_FIELD+r'\s*(?:(?:theo gia thiet|theo du kien|under these assumptions)\s*)?'
    r'(?:la|is|:|=)\s*('+N+r')(?!\w|[.,]\d)')
_NUMBER=re.compile(r'(?<![\w.,])'+N+r'(?!\w|[.,]\d)')
_POLICY=re.compile(r'\b(?:theo quy dinh|quy dinh|bat buoc|according to (?:the )?(?:policy|rules?)|must)\b')
_FOREIGN_UNIT=re.compile(r'^\s*(?:%|(?:usd|vnd|dong|dollars?|tin chi|tc|credits?|ngay|days?|gio|hours?)\b)')


def _precision(text):
    values={_DIGITS[m[1]] if m[1] in _DIGITS else int(m[1]) for m in _ROUND.finditer(text)}
    return next(iter(values)) if len(values)==1 else None


def _label(text):
    return re.sub(r'\s+hoc phan$','',text)


def application_view(answer,supported,question,*,evidence=()):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b'+_FIELD+r'\b',query):return None
    inputs=list(_INPUT.finditer(query))
    if not inputs:return None
    if not 2<=len(inputs)<=10:return None
    labels=[_label(m['label']) for m in inputs]
    if len(set(labels))!=len(labels):return None
    components={label:(number(m['score']),number(m['weight'])) for label,m in zip(labels,inputs)}
    if (len(re.findall(N+r'\s*%',query))!=len(inputs)
            or sum(weight for _,weight in components.values())!=100):return None
    requested={number(m[1]) for m in _SCALE.finditer(query)}
    if len(requested)!=1:return None
    scale=next(iter(requested))
    if not 0<scale<=100 or any(not 0<=score<=scale or not 0<weight<=100
        for score,weight in components.values()):return None
    supported_text=' '.join(folded(str(value)) for value in supported)
    source_text=' '.join(folded(str(value)) for value in evidence)
    if not _MEAN.search(supported_text) or not _MEAN.search(source_text):
        # An explicitly attributed result needs THIS owner's policy even
        # without a percent unit in the answer. Another cited owner cannot
        # supply it through the global number view.
        visible=folded(answer)
        return False if _FORMULA.search(visible) or _SCALAR.search(visible) else None
    # A generic hypothetical weighting cannot override a printed fixed
    # weighting or a conditional/special-case grading policy.
    if re.search(r'%|\b(?:ngoai le|tru truong hop|unless|except|mien|if|neu)\b',source_text):return None
    if any(re.search(r'(?<!\w)'+N+r'\s*[*×]',text) for text in [source_text,supported_text]):return None
    if not requested<={number(m[1]) for m in _SCALE.finditer(source_text)}:return None
    if not requested<={number(m[1]) for m in _SCALE.finditer(supported_text)}:return None
    precision=_precision(supported_text)
    if precision is None or _precision(source_text)!=precision:return None
    with localcontext() as ctx:
        ctx.prec=64
        total=sum(score*weight/100 for score,weight in components.values())
        rounded=total.quantize(Decimal(10)**-precision,rounding=ROUND_HALF_UP)
    expected=Counter((score,weight/100) for score,weight in components.values())
    visible,offsets=_fold_with_offsets(answer);spans=[];proved_result=False
    for match in _INPUT.finditer(visible):
        label=_label(match['label']);pair=(number(match['score']),number(match['weight']))
        if components.get(label)!=pair:return False
        prefix=re.split(r'[!?;]|\.(?!\d)',visible[:match.start()])[-1]
        if _POLICY.search(prefix):return False
        spans.extend([match.span('score'),match.span('weight')])
    for match in _FORMULA.finditer(visible):
        if re.search(r'[-−+*/×]\s*\(*\s*$',visible[:match.start()]):return False
        tail=visible[match.end():]
        if _FOREIGN_UNIT.match(tail) or re.match(r'\s*[-−+*/×]',tail):return False
        terms=Counter((number(m[1]),number(m[2])/100 if m[3] else number(m[2]))
                      for m in _PRODUCT.finditer(match['body']))
        if terms!=expected or number(match['result'])!=rounded:return False
        prefix=re.split(r'[!?;]|\.(?!\d)',visible[:match.start()])[-1]
        if _POLICY.search(prefix):return False
        if not re.search(r'\b'+_FIELD+r'\b',prefix):return None
        spans.extend((match.start()+m.start(),match.start()+m.end()) for m in _NUMBER.finditer(match[0]))
        proved_result=True
    for match in _SCALAR.finditer(visible):
        if re.match(r'\s*[*×+]',visible[match.end():]):continue
        if _FOREIGN_UNIT.match(visible[match.end():]):return False
        if number(match[1])!=rounded:return False
        prefix=re.split(r'[!?;]|\.(?!\d)',visible[:match.start()])[-1]
        if _POLICY.search(prefix):return False
        spans.append(match.span(1));proved_result=True
    return mask(answer,offsets,spans) if proved_result else None
