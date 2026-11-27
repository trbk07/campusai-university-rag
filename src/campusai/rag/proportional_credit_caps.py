"""Source-bound arithmetic for hypothetical external-credit recognition caps.

Only correctly typed operand occurrences are masked for numeric presentation
checks. This does not verify student records or grant recognition/eligibility.
"""
import re
from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N,number,mask

_UNIT=r'(?:tin chi|tc|credits?)\b'
_AMOUNT=re.compile(r'(?<![\w.,+\-])('+N+r')\s*'+_UNIT)
_TOTAL=re.compile(r'\bchuong trinh\b[^.!?;]{0,180}?\b(?:tong cong|tong so)\s+('+N+r')\s*'+_UNIT)
_PROPOSAL=re.compile(r'\bcong nhan\s+('+N+r')\s*'+_UNIT)
_DENOMINATOR=re.compile(r'\bchuong trinh\s+('+N+r')\s*'+_UNIT)
_CEILING=re.compile(r'\b(?:tran(?: toi da)?|muc (?:tran|toi da)|gioi han toi da)\s*(?:la\s+)?('+N+r')\s*'+_UNIT)
_CAP=re.compile(r'\b(?P<operator>khong (?:duoc )?vuot qua|khong qua|toi da|duoi|it hon)\s+'
    r'(?P<percent>'+N+r')\s*%\s+(?:tong\s+)?(?:so\s+)?tin chi\s+cua\s+chuong trinh\b(?P<scope>.*)$')
_CONDITION=re.compile(r'\b(?:neu|doi voi|ngoai tru|tru khi|tru truong hop|unless|except|if)\b')
_BREAK=re.compile(r'[!?;]|\.(?!\d)')
_COMPARISON=re.compile(r'\b(?P<negative>khong\s+|chua\s+)?(?:(?:da|se)\s+)?vuot(?: qua)?\s+'
    r'(?:tran|gioi han(?: cho phep)?|nguong)\b')


def _scope(text):
    text=folded(str(text))
    text=re.sub(r'\bdttx\b','tu xa',text)
    return ' '.join(re.findall(r'[a-z0-9]+',text))


def _premises(question):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:gia su|gia dinh)\b',query):return None
    if re.search(r'\b(?:khong|chua|chang)\s+(?:phai\s+)?(?:gia su|gia dinh)\b',query):return None
    if not re.search(r'\b(?:o|tu)\s+(?:truong|co so dao tao)\s+khac\b',query):return None
    totals=list(_TOTAL.finditer(query));proposals=list(_PROPOSAL.finditer(query))
    if len(totals)!=1 or len(proposals)!=1 or len(_AMOUNT.findall(query))!=2:return None
    total=number(totals[0][1]);proposal=number(proposals[0][1])
    if total<=0 or proposal<0:return None
    return total,proposal,_scope(query)


def _rules(texts,query):
    rules=set()
    for original in texts:
        for sentence in _BREAK.split(folded(str(original))):
            if not re.search(r'\bcong nhan\b',sentence):continue
            cap=_CAP.search(sentence)
            if cap is None:continue
            # Read the complete sufficient quantity ceiling, not a fragment
            # detached from a programme condition or exemption heading.
            head=sentence[:cap.start()]
            if not re.match(r'^\s*so tin chi duoc cong nhan\b',head):return None
            if _CONDITION.search(sentence):return None
            if not re.search(r'\b(?:co so dao tao khac|truong khac)\b',head):return None
            scope=_scope(cap['scope'])
            if scope and scope not in query:return None
            percent=number(cap['percent'])
            if not 0<=percent<=100:return None
            rules.add((percent,cap['operator'] in {'duoi','it hon'},scope))
    return rules


def _plan(supported,question,evidence,original):
    inputs=_premises(question)
    if inputs is None:return None
    total,proposal,query=inputs
    verified=_rules(supported,query);quoted=_rules(evidence,query)
    originals=_rules(original if original is not None else evidence,query)
    if not verified or len(verified)!=1 or quoted!=verified or originals!=verified:return False
    percent,strict,_scope_label=next(iter(verified))
    # A strict ceiling is not an attained maximum and cannot be rounded or
    # relabelled "tối đa" by this proof. Keep its ordinary strict validation.
    if strict:return False
    ceiling=total*percent/100
    return total,proposal,percent,ceiling


def complete_application(answer,supported,question,*,evidence=(),original=None,language='vi'):
    """Complete a policy-only answer using verified source arithmetic.

    Existing applications or other amounts are never overwritten. The appended
    text still passes the same ordinary grounding, ownership and numeric checks.
    """
    if not language.casefold().startswith('vi'):return None
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:vuot|tran|gioi han|toi da)\b',query):return None
    view=folded(answer)
    if _AMOUNT.search(view) or not re.search(r'\bcong nhan\b',view):return None
    stated=_CAP.search(view.rstrip(' .'))
    if stated is None:return None
    plan=_plan(supported,question,evidence,original)
    if plan is None or plan is False:return None
    total,proposal,percent,ceiling=plan
    stated_rule=(number(stated['percent']),stated['operator'] in {'duoi','it hon'},_scope(stated['scope']))
    if stated_rule not in (_rules(supported,_scope(query)) or set()):return None
    fmt=lambda value:format(value.normalize(),'f').replace('.',',')
    comparison='vượt quá' if proposal>ceiling else 'không vượt quá'
    application=(f'Với chương trình {fmt(total)} tín chỉ, trần tối đa là {fmt(ceiling)} tín chỉ. '
        f'Đề nghị công nhận {fmt(proposal)} tín chỉ {comparison} giới hạn riêng về số lượng này.')
    if len(answer)+len(application)+2>6000:return None
    return answer.rstrip()+'\n\n'+application


def application_view(answer,supported,question,*,evidence=(),original=None):
    text,offsets=_fold_with_offsets(answer)
    proposals=list(_PROPOSAL.finditer(text))
    if not proposals:return None
    plan=_plan(supported,question,evidence,original)
    if plan is None or plan is False:return plan
    total,proposal,percent,ceiling=plan
    exceeds=proposal>ceiling
    spans=[];applied=False
    for match in proposals:
        if number(match[1])!=proposal:return False
        stop=next((m.start() for m in _BREAK.finditer(text,match.end())),len(text))
        tail=text[match.end():stop]
        comparisons=list(_COMPARISON.finditer(tail))
        if not comparisons:continue
        if len(comparisons)!=1:return False
        comparison=comparisons[0]
        if bool(comparison['negative'])==exceeds:return False
        if not exceeds and not re.search(r'\b(?:rieng|chi ve|only)\b',text[match.start():stop]):return False
        if re.search(r'\b(?:chac chan|tu dong|du moi dieu kien|guaranteed|automatically)\b',tail):return False
        spans.append(match.span(1));applied=True
    if not applied:return None
    for match in _DENOMINATOR.finditer(text):
        if number(match[1])!=total:return False
        spans.append(match.span(1))
    for match in _CEILING.finditer(text):
        if number(match[1])!=ceiling:return False
        spans.append(match.span(1))
    return mask(answer,offsets,spans)
