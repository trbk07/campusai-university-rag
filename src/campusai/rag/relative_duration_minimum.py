"""Prove a hypothetical same-programme duration against a relative minimum.

Training-mode names and rate come from the cited rule, never a school/mode
lookup list. Only bound numeric occurrences are hidden from marker checks.
"""
import re
from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N,number,mask

_BREAK=re.compile(r'[!?;]|\.(?!\d)')
_AMOUNT=re.compile(r'(?<![\w.,+\-])('+N+r')\s*(nam|thang|tuan)\b')
_MIN=re.compile(r'\b(?:toi thieu|it nhat)\s*('+N+r')\s*(nam|thang|tuan)\b')
_RULE=re.compile(r'(?P<target>[^!?;]{1,240}?)\s+dai hon\s+(?P<base>[^!?;]{1,100}?)\s+'
    r'(?:toi thieu|it nhat)\s+(?P<percent>'+N+r')\s*%\s+(?:cua\s+)?cung chuong trinh(?P<scope>[^!?;]*)')
_CONDITION=re.compile(r'\b(?:neu|doi voi|ngoai tru|tru khi|tru truong hop|unless|except|if)\b')
_COMPARISON=re.compile(r'\b(?:(?:da|se)\s+)?(?P<negative>chua\s+|khong\s+)?'
    r'(?:dap ung|dat|du)\s+(?:(?:thoi gian|muc|yeu cau)\s+)?toi thieu\b')


def _mode(text):
    for aside in re.findall(r'\(([^()]*)\)',text):
        if not aside.startswith('bao gom ') or _CONDITION.search(aside) or re.search(r'\d',aside):return None
    text=re.sub(r'\([^()]*\)','',text).strip()
    markers=list(re.finditer(r'\bhe\s+',text))
    if not markers:return None
    label=text[markers[-1].end():].strip()
    return label if re.fullmatch(r'[a-z]+(?: [a-z]+){1,7}',label) else None


def _rules(texts,query):
    from ..retrieval.tokenizer_vi import source_body
    rules=set()
    for value in texts:
        body=folded(source_body({'content':str(value)},decode_tables=False))
        for sentence in _BREAK.split(body):
            if 'dai hon' not in sentence:continue
            found=_RULE.fullmatch(sentence.strip())
            if found is None:continue
            head=found['target'].strip()
            if not re.match(r'^(?:[a-zđ]\)\s*)?(?:dao tao|thoi gian)\b',head):return None
            if (_CONDITION.search(sentence) or re.search(r'\b(?:hoc phi|tin chi|so tiet|khoi luong)\b',head)):
                return None
            target=_mode(head);base=_mode(found['base'])
            if not target or not base or target==base:return None
            scope=found['scope'].strip(' .,:')
            if scope=='dao tao':scope=''
            if scope and scope not in query:return None
            rate=number(found['percent'])
            if rate<=0:return None
            rules.add((target,base,rate,scope))
    return rules


def _role_at(text,index,roles):
    matches=[]
    for label in roles:
        pattern=r'(?<!\w)'+r'\s+'.join(map(re.escape,label.split()))+r'(?!\w)'
        matches.extend((m.start(),m.end(),label) for m in re.finditer(pattern,text)
            if m.end()<=index and index-m.end()<=160 and not _BREAK.search(text[m.end():index]))
    # A literal complete name wins over a shorter name embedded inside it.
    # This is source spelling/role binding, not an inferred training-mode alias.
    complete=[item for item in matches if not any(other[0]<=item[0] and item[1]<=other[1]
        and other[:2]!=item[:2] for other in matches)]
    return max(complete)[2] if complete else None


def _plan(supported,question,evidence,original):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:gia su|gia dinh)\b',query):return None
    if re.search(r'\b(?:khong|chua|chang)\s+(?:phai\s+)?(?:gia su|gia dinh)\b',query):return None
    same=re.search(r'\bcung chuong trinh\b',query)
    if same is None or re.search(r'\b(?:khong|chua|chang)(?: phai)?\s*$',query[:same.start()]):return None
    if re.search(r'\bchuong trinh (?:khac|thu hai|thu 2)\b',query):return None
    verified=_rules(supported,query);quoted=_rules(evidence,query)
    originals=_rules(original if original is not None else evidence,query)
    if verified is None or quoted is None or originals is None:return False
    if not verified:return None
    if len(verified)!=1 or quoted!=verified or originals!=verified:return False
    target,base,rate,_=next(iter(verified));roles=(target,base)
    amounts=list(_AMOUNT.finditer(query))
    if len(amounts)!=2 or len({m[2] for m in amounts})!=1:return None
    assigned={}
    for m in amounts:
        role=_role_at(query,m.start(),roles)
        if role is None or role in assigned:return None
        assigned[role]=number(m[1])
    if set(assigned)!=set(roles) or assigned[base]<=0 or assigned[target]<0:return None
    implicit_target=_role_at(query,amounts[-1].start(),roles)==target
    return target,base,assigned[base],assigned[target],amounts[0][2],assigned[base]*(1+rate/100),implicit_target


def application_view(answer,supported,question,*,evidence=(),original=None):
    text,offsets=_fold_with_offsets(answer)
    if not _AMOUNT.search(text):return None
    plan=_plan(supported,question,evidence,original)
    if plan is None or plan is False:return plan
    target,base,base_value,observed,unit,minimum,implicit_target=plan
    if re.search(r'\b(?:chac chan|du moi dieu kien|duoc (?:phep )?tot nghiep)\b',text):return False
    minima={m.span(1):m for m in _MIN.finditer(text)}
    spans=[];applied=False
    for amount in _AMOUNT.finditer(text):
        role=_role_at(text,amount.start(),(target,base))
        # A bare observed "duration N" in the comparison refers to the final
        # target operand in the current question. An explicit named mode is
        # never replaced, and the value/unit/conclusion are still checked.
        prefix_start=max(0,amount.start()-60)
        prefix=text[prefix_start:amount.start()]
        stop=next((m.start() for m in _BREAK.finditer(text,amount.end())),len(text))
        comparisons=list(_COMPARISON.finditer(text,amount.end(),stop))
        bare=re.search(r'\bthoi gian(?:\s+(?:la|chi|keo dai))?\s*$',prefix)
        inside_name=bool(bare and any(m.start()<=prefix_start+bare.start()<m.end()
            for label in (target,base) for m in re.finditer(
                r'(?<!\w)'+r'\s+'.join(map(re.escape,label.split()))+r'(?!\w)',text)))
        if implicit_target and len(comparisons)==1 and bare and not inside_name:
            role=target
        if role is None:continue
        value=number(amount[1]);start,end=amount.span(1)
        if amount[2]!=unit:return False
        if (start,end) in minima:
            if role!=target or value!=minimum:return False
            spans.append((start,end));continue
        if role==base:
            # A hypothetical input is not a newly asserted statutory duration.
            begin=max((m.end() for m in _BREAK.finditer(text,0,amount.start())),default=0)
            prefix=text[begin:amount.start()]
            if not re.search(r'\b(?:voi|gia su|gia dinh|theo gia thiet)\b',prefix):continue
            if value!=base_value:return False
            spans.append((start,end));continue
        if value!=observed:return False
        if not comparisons:continue
        if len(comparisons)!=1 or bool(comparisons[0]['negative'])==(observed>=minimum):return False
        spans.append((start,end));applied=True
    if not applied:return None
    return mask(answer,offsets,spans)
