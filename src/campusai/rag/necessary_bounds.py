"""Typed proofs for failing a necessary credit minimum or absence ceiling.

Only proved user-operand occurrences are hidden from the ordinary visible
number check. Source thresholds, other quantities and conclusions remain
subject to claim, citation, owner and condition validation.
"""
import re

from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N,number,mask

_CREDIT=r'(?:tin chi|tc|credits?)'
_ACCUMULATED=re.compile(r'\b(?:tich luy|accumulated|earned)\s*'
    r'(?:(?:duoc|la|moi|chi|is|of)\s+){0,3}(?P<value>'+N+r')\s*'+_CREDIT+r'\b')
_CREDIT_MIN=re.compile(r'\b(?:tich luy|accumulate[ds]?|earn(?:ed)?)\b[^.;!?]{0,70}?'
    r'\b(?:it nhat|toi thieu|at least|minimum(?: of)?)\s*('+N+r')\s*'+_CREDIT+r'\b')
_WAIVER=re.compile(r'\b(?:ngoai tru|ngoai le|tru truong hop|unless|waiv\w*|exempt\w*)\b')
_BREAK=re.compile(r'[!?;]|\.(?!\d)')


def _clause(text,start,end):
    left=max((m.end() for m in _BREAK.finditer(text[:start])),default=0)
    right=next((m.start() for m in _BREAK.finditer(text,end)),len(text))
    return text[left:right],text[left:start],text[end:right]


def _policy_operand(prefix,following):
    return bool(re.search(r'\b(?:phai|bat buoc|cho phep|duoc phep|toi da|must|required to)\s*$',prefix)
        or re.match(r'\s*(?:%|'+_CREDIT+r')?\s*(?:la (?:muc|nguong)|is the (?:limit|minimum|maximum))\b',following))


def _condition_covered(prefix,query):
    qualifiers=list(re.finditer(r'\b(?:doi voi|truong hop|neu|if|for)\s+(.+?)\s*$',prefix))
    if not qualifiers:return True
    condition=qualifiers[-1][1].split(',',1)[0].strip(' ,:')
    condition=re.sub(r'\s+(?:sinh vien\s+)?(?:phai|can|duoc|da|moi|chi)\s*$','',condition)
    return bool(condition and condition in query and not re.search(
        r'\b(?:khong|not|without)\b[^.;!?]{0,30}'+re.escape(condition),query))


def _credit_scope_covered(prefix,query):
    if not _condition_covered(prefix,query):return False
    for scope in re.finditer(r'\b(?:chuong trinh|nganh|he dao tao)\b',prefix):
        if re.search(r'\b(?:cac|moi|tat ca)\s*$',prefix[:scope.start()]):continue
        tail=prefix[scope.end():]
        label=re.split(r'\b(?:can|phai|duoc|da|moi|thuc hien|sinh vien)\b',tail,maxsplit=1)[0].strip(' ,:')
        if label and scope[0]+' '+label not in query:return False
    return True


def _waiver(original,*,credit=False):
    for clause in re.split(r'[!?;\n]|\.(?!\d)',str(original)):
        text=folded(clause)
        if _WAIVER.search(text):return True
        # Accent folding alone would confuse a geographic "miền" with
        # "miễn". Unaccented text needs the explicit exemption construction.
        exempt=bool(re.search(r'\bmiễn\b',clause,re.I) or re.search(
            r'\b(?:duoc mien|mien (?:dieu kien|yeu cau|chuyen can|hoc|thi))\b',text))
        if not exempt:continue
        if credit and re.search(r'\bmien hoc\b',text) and not re.search(
                r'\b(?:dieu kien|yeu cau|toi thieu|minimum|requirement)\b',text):
            continue  # Course recognition is not a waiver of accumulated totals.
        return True
    return False


def accumulated_credit_application_view(answer,supported,question,*,evidence=()):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    inputs={number(m['value']) for m in _ACCUMULATED.finditer(query)}
    if len(inputs)!=1:return None
    value=next(iter(inputs))
    def bounds(texts):
        found=set();open_higher=False;applicable=False
        for original in texts:
            text=folded(str(original))
            if _waiver(original,credit=True):return None,False
            for m in _CREDIT_MIN.finditer(text):
                found.add(number(m[1]))
                _,prefix,_=_clause(text,m.start(),m.end())
                applicable |= _credit_scope_covered(prefix,query)
            open_higher |= bool(re.search(r'\b(?:cao hon|higher)\b',text))
        return (found if applicable else set()),open_higher
    limits,_=bounds(supported);quoted,open_higher=bounds(evidence)
    if not limits or not quoted or not limits<=quoted:return None
    text,offsets=_fold_with_offsets(answer);spans=[]
    for m in _ACCUMULATED.finditer(text):
        clause,prefix,following=_clause(text,m.start(),m.end())
        if number(m['value'])!=value:
            if re.search(r'\b(?:ban|em|minh|toi|you|your)\b',prefix) and not _policy_operand(prefix,following):return False
            continue
        if _policy_operand(prefix,following):return False
        negative=bool(re.search(r'\b(?:chua (?:dat|cham)|khong (?:dat|du))\b[^.!?;]{0,60}\b'+_CREDIT+r'\b',clause)
            or re.search(r'\b(?:below the minimum|does not meet the minimum credit)\b',clause))
        positive=bool(re.search(r'\b(?:da dat|du (?:moi )?dieu kien|meets the minimum|eligible)\b',clause))
        if positive and value<min(quoted):return False
        if negative and value>=max(quoted) and not open_higher:return False
        if negative and not positive and value<min(quoted):spans.append(m.span('value'))
    return mask(answer,offsets,spans) if spans else None


_ABSENCE_INPUT=re.compile(r'(?<!de )\b(?:nghi(?: hoc)?|absence(?: is| of)?|absent(?: for)?)\b'
    r'(?P<modifiers>[^.;!?%\d]{0,80}?)(?P<value>'+N+r')\s*%')
_ABSENCE_FIELD=re.compile(r'(?<!de )\b(?:(?:so (?:buoi|tiet)\s+)?nghi hoc|absen[ct]\w*)\b')
_ABSENCE_CAP=re.compile(r'\b(?:khong vuot qua|khong qua|toi da|at most|no more than)\s*('+N+r')\s*%')
_CAP_WORDS=re.compile(r'\b(?:khong vuot qua|khong qua|toi da|at most|no more than)\b')


def _denominators(text):
    return {name for name,unit in [('periods',r'tiet(?: hoc)?|periods?'),('sessions',r'buoi(?: hoc)?|sessions?'),
        ('hours',r'gio(?: hoc)?|hours?')]
        if re.search(r'\b(?:tong(?: so)?|total|of the)\s+(?:'+unit+r')\b',text)}


def absence_application_view(answer,supported,question,*,evidence=()):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    def inputs(text):return [m for m in _ABSENCE_INPUT.finditer(text) if not _CAP_WORDS.search(m['modifiers'])]
    operands={number(m['value']) for m in inputs(query)}
    if len(operands)!=1:return None
    value=next(iter(operands));asked=_denominators(query)
    if not 0<=value<=100 or len(asked)!=1:return None
    def bounds(texts):
        found=set()
        for original in texts:
            text=' '.join(folded(str(original)).split())
            if _waiver(original):return None
            for bound in _ABSENCE_CAP.finditer(text):
                _,before,_=_clause(text,bound.start(),bound.end())
                fields=list(_ABSENCE_FIELD.finditer(before))
                if not fields:continue
                field=fields[-1]
                if len(before)-field.end()>60:continue
                if not _condition_covered(before[:field.start()],query):return None
                suffix=re.split(r'[.!?;]',text[bound.end():],maxsplit=1)[0]
                denominator=_denominators(suffix)
                if denominator!=asked:return None
                found.add((number(bound[1]),next(iter(denominator))))
        return found
    limits=bounds(supported);quoted=bounds(evidence)
    if not limits or len(limits)!=1 or quoted!=limits:return None
    threshold,_=next(iter(limits))
    if not 0<=threshold<=100:return None
    sanction=r'\b(?:bi cam thi|khong duoc (?:du )?thi|barred from (?:the )?exam)\b'
    if not any(re.search(sanction,folded(str(t))) for t in supported):return None
    if not any(re.search(sanction,folded(str(t))) for t in evidence):return None
    text,offsets=_fold_with_offsets(answer);spans=[]
    for m in inputs(text):
        if number(m['value'])!=value:continue
        clause,prefix,following=_clause(text,m.start(),m.end())
        if _policy_operand(prefix,following):return False
        denied=bool(re.search(sanction,clause))
        permitted=bool(re.search(r'\b(?:khong bi cam thi|(?<!khong )duoc (?:du )?thi|du dieu kien (?:du )?thi)\b',clause))
        if denied and value<=threshold or permitted and value>threshold:return False
        if denied and not permitted and value>threshold:
            if _denominators(clause) and _denominators(clause)!=asked:return False
            spans.append(m.span('value'))
    return mask(answer,offsets,spans) if spans else None
