import re
from decimal import Decimal,localcontext

from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import mask


N=r'(?:\d{1,3}(?:\.\d{3})+|\d{1,12}(?:[.,]\d{1,6})?)'
AMOUNT=re.compile(r'(?<![\w.,])('+N+r')\s*(tin chi|tc|gio|phut)\b')
RATE=re.compile(r'\b(?:mot|1)\s+tin chi\b[^.!?;]{0,80}?\btoi thieu\s+('+N+r')\s+gio giang\b')
HOUR=re.compile(r'\b(?:mot|1)\s+gio tren lop\s+(?:duoc\s+)?tinh bang\s+('+N+r')\s+phut\b')


def number(text):
    return Decimal(text.replace(',','.'))


def pairs(texts):
    found=set()
    for text in texts:
        text=' '.join(folded(text).split())
        for match in [*RATE.finditer(text),*HOUR.finditer(text)]:
            left=max((m.end() for m in re.finditer(r'[.!?;]',text[:match.start()])),default=0)
            right=next((m.start()+match.end() for m in re.finditer(r'[.!?;]',text[match.end():])),len(text))
            if re.search(r'\b(?:neu|ngoai tru|tru khi|unless|except|if)\b',text[left:right]):return set()
        rates={number(m[1]) for m in RATE.finditer(text)}
        hours={number(m[1]) for m in HOUR.finditer(text)}
        if len(rates)>1 or len(hours)>1:return set()
        if rates and hours:found.add((next(iter(rates)),next(iter(hours))))
    return found


def equal(raw,value):
    if number(raw)==value:return True
    return bool(re.fullmatch(r'\d{1,3}(?:\.\d{3})+',raw) and Decimal(raw.replace('.',''))==value)


def application_view(answer,supported,question,*,evidence=(),original=None):
    query=' '.join(folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0]).split())
    if not re.search(r'\b(?:gia su|gia dinh)\b',query) or not re.search(r'\bly thuyet\b',query):return None
    if re.search(r'\b(?:khong|chua)\s+(?:phai\s+)?(?:gia su|gia dinh)\b|\bthuc hanh\b',query):return None
    premises=list(re.finditer(r'\b(?:hoc phan|mon hoc)\s+ly thuyet\s+(?:co|gom)\s+('+N+r')\s+tin chi\b',query))
    if len(premises)!=1 or len(list(AMOUNT.finditer(query)))!=1:return None
    count=number(premises[0][1])
    if count<=0:return None
    source=pairs(evidence)
    if original is not None and pairs(original)!=source:return False
    verified_rates={number(m[1]) for text in supported for m in RATE.finditer(' '.join(folded(text).split()))}
    verified_hours={number(m[1]) for text in supported for m in HOUR.finditer(' '.join(folded(text).split()))}
    if len(source)!=1:return None
    rate,hour=next(iter(source))
    if verified_rates!={rate} or verified_hours!={hour} or rate<=0 or hour<=0:return None
    with localcontext() as context:
        context.prec=96
        hours=count*rate;minutes=hours*hour
    text,offsets=_fold_with_offsets(answer)
    if re.search(r'\b(?:toi da|chinh xac|da hoan thanh|bang diem|chac chan|tu dong)\b',text):return False
    spans=[];applied=False
    for match in AMOUNT.finditer(text):
        raw,unit=match[1],match[2]
        begin=max([m.end() for m in re.finditer(r'[!?;]|\.(?!\d)',text[:match.start()])],default=0)
        end=next((m.start()+match.end() for m in re.finditer(r'[!?;]|\.(?!\d)',text[match.end():])),len(text))
        clause=text[begin:end]
        if unit in {'tin chi','tc'}:
            if not equal(raw,count):return False
            spans.append(match.span(1));continue
        literal=rate if unit=='gio' else hour
        if equal(raw,literal):continue
        expected=hours if unit=='gio' else minutes
        if not equal(raw,expected) or 'toi thieu' not in clause:return False
        if unit=='gio' and not re.search(r'\b(?:ly thuyet|giang|tren lop)\b',clause):return False
        spans.append(match.span(1));applied=True
    return mask(answer,offsets,spans) if applied else None
