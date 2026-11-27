"""Reproducible credit-ratio explanation from user operands and a cited rule.

The source supplies only its strict threshold. This calculation does not decide
the other warning grounds or certify the user's transcript.
"""
from decimal import Decimal,localcontext,ROUND_HALF_UP
from fractions import Fraction
import re
from .course_credits import folded
from .typed_numeric import N

INPUT=re.compile(r'\b(?:khong dat|truot|rot)\s*('+N+r')\s+trong\s*('+N+
    r')\s+tin chi\s+da dang k[yi]\b')
BOUND=re.compile(r'\btin chi khong dat trong hoc ky vuot qua\s+('+N+
    r')\s*%\s+khoi luong da dang k[yi]\b')

def compact(value):return ' '.join(folded(str(value)).split())
def value(raw):return Fraction(raw.replace(',','.'))

def completion(answer,question,claims,citations,language='vi'):
    query=compact(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    operands={tuple(value(v) for v in m.groups()) for m in INPUT.finditer(query)}
    if len(operands)!=1 or 'canh bao hoc tap' not in query:return None
    failed,total=next(iter(operands))
    if total<=0 or not 0<=failed<=total:return None
    by_id={c.chunk_id:c for c in citations};proofs=set()
    for claim in claims:
        if claim.status!='supported':continue
        text=compact(claim.text);limits={value(m[1]) for m in BOUND.finditer(text)}
        if not limits:continue
        for identity in claim.citation_ids:
            cite=by_id.get(identity)
            if cite is None:continue
            quoted=compact(cite.quote)
            if 'canh bao hoc tap' not in quoted:continue
            if re.search(r'\b(?:ngoai le|ngoai tru|unless|except)\b',quoted):return None
            available={value(m[1]) for m in BOUND.finditer(quoted)}
            if len(limits)!=1 or available!=limits:return None
            proofs.add((cite.doc_id,identity,next(iter(limits))))
    if len(proofs)!=1:return None
    owner,identity,threshold=next(iter(proofs))
    if not 0<=threshold<=100:return None
    ratio=failed*100/total
    def fmt(number):
        with localcontext() as context:
            context.prec=64
            result=(Decimal(number.numerator)/Decimal(number.denominator)).quantize(Decimal('.000001'),rounding=ROUND_HALF_UP)
        raw=format(result,'f').rstrip('0').rstrip('.')
        return raw or '0'
    fraction=f'{fmt(failed)}/{fmt(total)}'
    if fraction in compact(answer):return None
    displayed=fmt(ratio);operator='=' if value(displayed)==ratio else '≈'
    applies=ratio>threshold
    if language.casefold().startswith('en'):
        text=(f'For the failed-credit ratio alone, using your supplied figures: {fraction} {operator} {displayed}%, '
              f'which is {"above" if applies else "not above"} the cited {fmt(threshold)}% threshold.')
    else:
        text=(f'Đối chiếu riêng tỷ lệ tín chỉ không đạt theo dữ kiện bạn nêu: {fraction} {operator} {displayed}%, '
              f'{"vượt" if applies else "không vượt"} ngưỡng {fmt(threshold)}% trong nguồn.')
    expanded=answer.rstrip()+'\n\n'+text
    if len(expanded)>2400:return None
    return expanded,text,identity,dict(source_doc_id=owner,source_chunk_id=identity,
        user_failed_credits=str(failed),user_registered_credits=str(total),
        source_strict_percent_threshold=str(threshold),exact_percent_ratio=str(ratio))
