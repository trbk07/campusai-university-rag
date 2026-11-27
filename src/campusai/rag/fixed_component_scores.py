"""Exact two-component arithmetic with weights printed in the cited policy.

This proves an arithmetic application, not a personal grade record. Rounding,
exceptions and user-supplied replacement weights keep the existing strict path.
"""
from decimal import localcontext
import re
from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N,number,mask

LABEL=r'(?:qua trinh|thi ket thuc(?: hoc phan)?)'
INPUT=re.compile(r'\b(?:diem\s+)?(?P<label>'+LABEL+r')\s*(?:la\s*)?(?P<value>'+N+r')(?!\w|[.,]\d)')
WEIGHT=re.compile(r'\bdiem\s+(?P<label>'+LABEL+r')\s+(?:(?:co|nhan voi)\s+)?trong so\s+(?P<value>'+N+r')\s*%')
RESULT=re.compile(r'\bdiem hoc phan\s+(?:tinh duoc\s+)?la\s+('+N+r')(?!\w|[.,]\d)')

def label(value):return 'process' if value=='qua trinh' else 'final'

def weights(texts):
    values={}
    for text in texts:
        text=folded(str(text))
        if WEIGHT.search(text) and re.search(r'\b(?:ngoai le|ngoai tru|tru truong hop|unless|except)\b',text):return None
        for m in WEIGHT.finditer(text):
            key=label(m['label']);value=number(m['value'])
            if key in values and values[key]!=value:return None
            values[key]=value
    return values if set(values)=={'process','final'} and all(0<v<100 for v in values.values()) and sum(values.values())==100 else None

def application_view(answer,supported,question,*,evidence=()):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if '%' in query or 'diem hoc phan' not in query:return None
    inputs=list(INPUT.finditer(query))
    if len(inputs)!=2 or len({label(m['label']) for m in inputs})!=2:return None
    operands={label(m['label']):number(m['value']) for m in inputs}
    if any(value<0 for value in operands.values()):return None
    policy=weights(supported)
    if policy is None:return None
    if weights(evidence)!=policy:return False
    if not any(re.search(r'\bnhan voi trong so\b',folded(str(value))) for value in evidence):return None
    with localcontext() as context:
        context.prec=64
        expected=sum(operands[key]*weight/100 for key,weight in policy.items())
    text,offsets=_fold_with_offsets(answer);spans=[];proved=False
    for m in WEIGHT.finditer(text):
        if number(m['value'])!=policy[label(m['label'])]:return False
    for m in INPUT.finditer(text):
        if number(m['value'])!=operands[label(m['label'])]:return False
        if re.match(r'\s*(?:%|tin chi\b|dong\b|thang\b)',text[m.end():]):return False
        prefix=re.split(r'[!?;]|\.(?!\d)',text[:m.start()])[-1]
        if re.search(r'\b(?:theo quy dinh|bat buoc|must|required)\b',prefix):return False
        spans.append(m.span('value'))
    for m in RESULT.finditer(text):
        if number(m[1])!=expected:return False
        if re.match(r'\s*(?:%|tin chi\b|dong\b|usd\b|vnd\b|thang\b|[*×+\-/])',text[m.end():]):return False
        prefix=re.split(r'[!?;]|\.(?!\d)',text[:m.start()])[-1]
        if re.search(r'\b(?:theo quy dinh|bat buoc|must|required)\b',prefix):return False
        spans.append(m.span(1));proved=True
    return mask(answer,offsets,spans) if proved else None
