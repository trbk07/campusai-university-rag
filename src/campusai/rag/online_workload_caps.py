"""Source-owned percentage arithmetic for hypothetical online workload caps.

Only a normal-condition, same-programme quantity comparison is proved. No
student record, infrastructure condition, exemption or delivery permission is
inferred. Source, claim and citation must independently print the same rule.
"""
import re
from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N, number, mask

_UNIT=r'(?:tin chi|tc|credits?)\b'
_AMOUNT=re.compile(r'(?<![\w.,+\-])('+N+r')\s*'+_UNIT)
_TOTAL=re.compile(r'\bchuong trinh\b[^!?;]{0,180}?\b(?:tong khoi luong|tong cong|tong so)'
                  r'\s*(?:(?:la|gom|co)\s+)?('+N+r')\s*'+_UNIT)
_BARE_TOTAL=re.compile(r'\bchuong trinh\s+('+N+r')\s*'+_UNIT)
_PROPOSAL=re.compile(r'\b(?:chuyen|day|day hoc|to chuc)\s+('+N+r')\s*'+_UNIT+
                     r'\s+(?:(?:sang|bang|de)\s+)?(?:(?:day|day hoc|giang day)\s+)?truc tuyen\b')
_CEILING=re.compile(r'\b(?:tran(?: toi da)?|muc (?:tran|toi da)|gioi han toi da)\s*(?:la\s+)?('+N+r')\s*'+_UNIT)
_CAP=re.compile(r'\b(?:truong|nha truong|co so dao tao)\s+su dung\s+'
    r'(?P<operator>toi da|khong (?:duoc )?vuot qua|khong qua|duoi|it hon)\s+'
    r'(?P<percent>'+N+r')\s*%\s+(?:tong khoi luong|tong(?: so)? tin chi)\s+'
    r'(?:cua\s+)?(?:mot\s+)?chuong trinh\b(?P<scope>[^!?;]*?)\s+de\s+'
    r'(?:thuc hien\s+)?(?:hoat dong\s+)?(?:day hoc|giang day) truc tuyen\b')
_CONDITION=re.compile(r'\b(?:neu|doi voi|ngoai tru|tru khi|tru truong hop|unless|except|if)\b')
_BREAK=re.compile(r'[!?;]|\.(?!\d)')
_COMPARISON=re.compile(r'\b(?P<negative>khong\s+|chua\s+)?(?:(?:da|se)\s+)?vuot(?: qua)?\s+'
                      r'(?:muc toi da|tran|gioi han(?: cho phep)?|nguong)\b')
_GUARANTEE=re.compile(r'\b(?:chac chan|tu dong|du moi dieu kien|guaranteed|automatically|'
                      r'duoc (?:phep|chap thuan|phe duyet|trien khai))\b')


def _scope(text):
    text=folded(str(text))
    return ' '.join(re.findall(r'[a-z0-9]+',text))


def _premises(question):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:gia su|gia dinh)\b',query):return None
    if re.search(r'\b(?:khong|chua|chang)\s+(?:phai\s+)?(?:gia su|gia dinh)\b',query):return None
    normal=re.search(r'\btrong dieu kien (?:to chuc )?binh thuong\b',query)
    if normal is None:return None
    if re.search(r'\b(?:khong|chua|chang)(?:\s+(?:phai|o)){0,2}\s*$',query[:normal.start()]):return None
    if re.search(r'\b(?:thien tai|dich benh|bat kha khang)\b',query):return None
    if re.search(r'\bchuong trinh\s+(?:khac|thu hai|thu 2)\b',query):return None
    totals=list(_TOTAL.finditer(query));proposals=list(_PROPOSAL.finditer(query))
    if len(totals)!=1 or len(proposals)!=1 or len(_AMOUNT.findall(query))!=2:return None
    total=number(totals[0][1]);proposal=number(proposals[0][1])
    if total<=0 or proposal<0:return None
    return total,proposal,_scope(query)


def _rules(texts,query):
    rules=set()
    for original in texts:
        from ..retrieval.tokenizer_vi import source_body
        body=source_body({'content':str(original)},decode_tables=False)
        for sentence in _BREAK.split(folded(body)):
            matches=list(_CAP.finditer(sentence))
            if not matches:continue
            if len(matches)!=1 or _CONDITION.search(sentence):return None
            cap=matches[0]
            # A copied rejected/negated example is not a positive policy.
            # Permit only a bare source rule or its literal list marker.
            prefix=sentence[:cap.start()].strip()
            if prefix and re.fullmatch(r'(?:[a-zđ]|\d{1,3})[.)]',prefix) is None:return None
            # Unknown extra qualification on the cap itself remains unproved.
            if sentence[cap.end():].strip(' .,:\n'):return None
            scope=_scope(cap['scope'])
            if scope=='dao tao':scope=''
            elif scope.startswith('dao tao '):scope=scope[len('dao tao '):]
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
    percent,strict,_=next(iter(verified))
    if strict:return False
    return total,proposal,percent,total*percent/100


def complete_application(answer,supported,question,*,evidence=(),original=None,language='vi'):
    """Append a checked comparison only to a genuine policy-only answer."""
    if not language.casefold().startswith('vi'):return None
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:vuot|tran|gioi han|toi da)\b',query):return None
    view=folded(answer)
    if _AMOUNT.search(view) or _CAP.search(view) is None:return None
    plan=_plan(supported,question,evidence,original)
    if plan is None or plan is False:return None
    stated=_CAP.search(view)
    prefix=view[:stated.start()].strip(' ,:')
    if prefix and re.fullmatch(r'theo quy dinh(?: cua (?:nha )?truong)?',prefix) is None:return None
    if _rules([view[stated.start():]],_scope(query))!=_rules(supported,_scope(query)):return None
    total,proposal,percent,ceiling=plan
    fmt=lambda value:format(value.normalize(),'f').replace('.',',')
    comparison='vượt' if proposal>ceiling else 'không vượt'
    application=(f'Trong điều kiện tổ chức bình thường, với chương trình {fmt(total)} tín chỉ, '
        f'mức tối đa là {fmt(ceiling)} tín chỉ. Việc chuyển {fmt(proposal)} tín chỉ sang dạy trực tuyến '
        f'{comparison} mức tối đa riêng về số lượng này.')
    if len(answer)+len(application)+2>6000:return None
    return answer.rstrip()+'\n\n'+application


def application_view(answer,supported,question,*,evidence=(),original=None):
    text,offsets=_fold_with_offsets(answer)
    proposals=list(_PROPOSAL.finditer(text))
    if not proposals:return None
    plan=_plan(supported,question,evidence,original)
    if plan is None or plan is False:return plan
    total,proposal,percent,ceiling=plan
    if _GUARANTEE.search(text):return False
    exceeds=proposal>ceiling
    spans=[];applied=False
    for match in proposals:
        if number(match[1])!=proposal:return False
        stop=next((m.start() for m in _BREAK.finditer(text,match.end())),len(text))
        tail=text[match.end():stop]
        comparisons=list(_COMPARISON.finditer(tail))
        if not comparisons:continue
        if len(comparisons)!=1 or _GUARANTEE.search(tail):return False
        if bool(comparisons[0]['negative'])==exceeds:return False
        spans.append(match.span(1));applied=True
    if not applied:return None
    for pattern,value in [(_TOTAL,total),(_BARE_TOTAL,total),(_CEILING,ceiling)]:
        for match in pattern.finditer(text):
            if number(match[1])!=value:return False
            spans.append(match.span(1))
    return mask(answer,offsets,spans)
