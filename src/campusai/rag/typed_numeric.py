"""Narrow proofs for reported attendance and rejected coefficient proposals.

Only operand occurrences in a proved application/contrast are hidden from the
ordinary marker check. Policy values, unrelated repetitions and source claims
still undergo the complete grounding pipeline.
"""
import re
from decimal import Decimal

from .course_credits import folded
from .footnotes import _fold_with_offsets

N=r'\d{1,12}(?:[.,]\d{1,6})?'


def number(value):
    return Decimal(value.replace(',','.'))


def mask(answer,offsets,spans):
    for start,end in sorted(set(spans),reverse=True):
        left,right=offsets[start],offsets[end-1]+1
        answer=answer[:left]+' '*(right-left)+answer[right:]
    return answer


_ATTENDANCE=re.compile(r'\b(?:tham gia hoc tap tren lop|tham du|di hoc|chuyen can|attendance|attend(?:ed|ing) classes)\b')
_ATTENDANCE_BOUND=re.compile(r'\b(?:tu\s+('+N+r')\s*%\s*tro len|'
    r'(?:toi thieu|it nhat|at least|minimum(?: of)?)\s+('+N+r')\s*%)')
_ATTENDANCE_INPUT=re.compile(r'\b(?:di hoc|tham gia hoc tap tren lop|attendance|attend(?:ed|ing) classes)'
    r'\s*(?:(?:duoc|dat|la|is|of|moi|chi|has been)\s+){0,3}(?P<value>'+N+r')\s*%')
_ATTENDANCE_OBSERVED=re.compile(r'\b(?:tham du|du)\s*(?:(?:duoc|dat|la|moi|chi)\s+){0,3}'
    r'(?P<value>'+N+r')\s*%(?=\s*(?:so\s+)?(?:tiet|gio|thoi gian)\b)')


def _attendance_inputs(text):
    return [*_ATTENDANCE_INPUT.finditer(text),*_ATTENDANCE_OBSERVED.finditer(text)]


def _teaching_scope(text):
    return {label for label,pattern in [('theory',r'\b(?:ly thuyet|theory|theoretical|lecture)\b'),
        ('practical',r'\b(?:thuc hanh|thi nghiem|thuc tap|practical|laboratory|labs?|internship)\b')]
        if re.search(pattern,text)}


def attendance_application_view(answer,supported,question,*,evidence=()):
    """A reported attendance ratio can meet/fail one unambiguous minimum.

    Meeting a necessary attendance condition never proves overall eligibility.
    Exceptions or multiple quoted attendance limits keep ordinary verification.
    """
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    operands={number(m['value']) for m in _attendance_inputs(query)}
    if len(operands)!=1:return None
    value=next(iter(operands))
    if not 0<=value<=100:return None
    scope=_teaching_scope(query)

    def bounds(texts):
        found=set()
        for original in texts:
            text=' '.join(folded(str(original)).split())
            # A qualified subpopulation needs a separately proved scope; do
            # not use a user's numeric report as evidence of that membership.
            if _ATTENDANCE.search(text) and re.search(r'\b(?:neu|truong hop|ngoai tru|unless|provided|if)\b',text):
                return None
            for clause in re.split(r'[;!?\n]+|\.(?:\s+|$)',text):
                if not _ATTENDANCE.search(clause):continue
                matches=list(_ATTENDANCE_BOUND.finditer(clause))
                if matches and scope and not _teaching_scope(clause):return None
                if _teaching_scope(clause)!=scope:continue
                for m in matches:
                    found.add(number(m[1] or m[2]))
        return found

    limits=bounds(supported)
    if limits is None or len(limits)!=1:return None
    quoted=bounds(evidence)
    if quoted is None or quoted and quoted!=limits:return None
    threshold=next(iter(limits))
    if not 0<=threshold<=100:return None
    text,offsets=_fold_with_offsets(answer)
    negative=bool(re.search(r'\b(?:chua dat nguong chuyen can|khong du (?:dieu kien )?chuyen can|khong dat (?:nguong|tieu chi) chuyen can|'
        r'does not meet (?:the )?attendance|below (?:the )?attendance minimum)\b',text))
    positive=bool(re.search(r'\b(?:da dat nguong chuyen can|dat rieng (?:tieu chi|dieu kien|nguong) chuyen can|'
        r'meets (?:only )?(?:the )?attendance (?:criterion|minimum))\b',text))
    meets=value>=threshold
    if negative and positive or negative and meets or positive and not meets:return False
    if meets:
        if not positive or not re.search(r'\b(?:rieng|only|other (?:conditions|criteria))\b',text):return None
        if re.search(r'\b(?:chac chan|tu dong|du moi dieu kien|guaranteed|automatically)\b',text):return False
    elif not negative:return None
    spans=[]
    for m in _attendance_inputs(text):
        if number(m['value'])!=value:return False
        clause=re.split(r'[.;!?]',text[:m.start()])[-1]
        following=re.split(r'[.;!?]',text[m.end():],maxsplit=1)[0]
        stated_scope=_teaching_scope(clause+text[m.start():m.end()]+following)
        if stated_scope and stated_scope!=scope:return False
        if re.search(r'\b(?:phai|bat buoc|required|must)\b',clause) and value!=threshold:return False
        spans.append(m.span('value'))
    return mask(answer,offsets,spans) if spans else None


_FORMULA=re.compile(r'=\s*('+N+r')\s*(?:\*|×|x)\s*([a-z][a-z0-9_]{0,15})\s*\+\s*'
                    r'('+N+r')\s*(?:\*|×|x)\s*([a-z][a-z0-9_]{0,15})(?!\w)')
_PROPOSAL=re.compile(r'\b(?:co phai|phai la|is it|are (?:they|the weights))\s*('+N+r')\s*'
                     r'(?:voi|va|and|with|/|,)\s*('+N+r')(?![\w.,])')
_DENIAL=re.compile(r'\b(?:khong phai|not)\s*('+N+r')\s*(?:va|voi|and|with|/)\s*('+N+r')(?![\w.,])')


def coefficient_contrast_view(answer,supported,question):
    """Disprove a proposed weight pair beside the complete verified formula.

    A pair unequal to the verified coefficients is a rejected proposal, not a
    new policy value. No inference is made from arbitrary numbers elsewhere.
    """
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:he so|trong so|diem hoc phan|weights?|coefficients?)\b',query):return None
    formulas={(number(m[1]),m[2],number(m[3]),m[4]) for claim in supported for m in _FORMULA.finditer(folded(claim))}
    if len(formulas)!=1:return None
    a,left,b,right=next(iter(formulas))
    if left==right or not 0<=a<=1 or not 0<=b<=1 or a+b!=1:return None
    text,offsets=_fold_with_offsets(answer)
    matches=list(_FORMULA.finditer(text))
    exact=[m for m in matches if (number(m[1]),m[2],number(m[3]),m[4])==(a,left,b,right)]
    if not exact:return None
    if any((m[2],m[4])==(left,right) and (number(m[1]),number(m[3]))!=(a,b) for m in matches):return False
    proposals={(number(m[1]),number(m[2])) for m in _PROPOSAL.finditer(query)}
    spans=[]
    for m in _DENIAL.finditer(text):
        # Bind the denial immediately to the formula; a separate fee, unit,
        # threshold or other proposition cannot inherit this permission.
        if not any(e.end()<=m.start() and re.fullmatch(r'[\s(\[,;:]*',text[e.end():m.start()]) for e in exact):continue
        pair=number(m[1]),number(m[2])
        if pair==(a,b):return False
        if len(proposals)!=1 or pair not in proposals or any(not 0<=n<=1 for n in pair) or sum(pair)!=1:continue
        spans.extend([m.span(1),m.span(2)])
    return mask(answer,offsets,spans) if spans else None
