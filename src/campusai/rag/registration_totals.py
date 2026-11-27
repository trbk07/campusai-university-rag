"""Prove an explicitly hypothetical two-term total against a scoped annual cap.

The operands are user premises, not student records or policy facts. Unknown
grammar, multiple annual bounds and conditional source rules fail closed.
"""
import re
from .course_credits import folded
from .footnotes import _fold_with_offsets

N = r'\d{1,4}'
UNIT = r'(?:tc|tin(?: chi)?|credits?)\b'
MODE = re.compile(r'\b(?:chinh quy|vua lam vua hoc)\b')
CAP = re.compile(r'\bkhong vuot qua\s+('+N+r')\s*'+UNIT+r'\s+trong\s+(?:mot|1)\s+nam hoc\b')
CALC = re.compile(r'\s*dang k[yi]\s+('+N+r')\s*'+UNIT+r'\s+o k[yi] dau va\s+'
    r'('+N+r')\s*'+UNIT+r'\s+o k[yi] sau trong cung nam hoc tao thanh tong so\s+'
    r'('+N+r')\s*'+UNIT+r',\s*vuot qua muc toi da\s+('+N+r')\s*'+UNIT+
    r'\s+trong mot nam hoc[.!]?\s*')


def premise(question, quotes):
    query=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:trong )?cung nam hoc\b',query):return None
    modes=set(MODE.findall(query))
    if len(modes)!=1:return None
    first=list(re.finditer(r'\bdang k[yi]\s+('+N+r')\s*'+UNIT+
        r'\s+(?:o\s+)?(?:hoc\s+)?k[yi] dau\b',query))
    second=list(re.finditer(r'\b(?:hoc\s+)?k[yi] sau\b[^.!?\n]{0,40}?\b(?:them|dang k[yi])\s*('
        +N+r')\s*'+UNIT,query))
    if len(first)!=1 or len(second)!=1:return None
    if len(re.findall(r'(?<!\w)'+N+r'\s*'+UNIT,query))!=2:return None
    a,b=int(first[0][1]),int(second[0][1])
    if min(a,b)<=0:return None
    bounds=set()
    for quote in quotes:
        text=' '.join(folded(quote).split())
        markers=list(MODE.finditer(text))
        for i,marker in enumerate(markers):
            if marker[0] not in modes:continue
            start=text.rfind('.',0,marker.start())+1
            end=markers[i+1].start() if i+1<len(markers) else len(text)
            fragment=text[start:end]
            found=list(CAP.finditer(fragment))
            if not found:continue
            if re.search(r'\b(?:neu|truong hop|ngoai tru|unless|if)\b',fragment):return None
            bounds.update(int(m[1]) for m in found)
    if len(bounds)!=1:return None
    cap=next(iter(bounds))
    # This proof establishes a violated annual ceiling, never eligibility
    # below it or an exemption from another registration condition.
    return (a,b,a+b,cap) if a+b>cap else None


def claim_support(text, evidence, question):
    match=CALC.fullmatch(folded(text))
    if match is None:return None
    if len(evidence)!=1 or evidence[0].content_type=='table':return False,()
    plan=premise(question,[evidence[0].content])
    valid=plan is not None and tuple(map(int,match.groups()))==plan
    return valid,(evidence[0].chunk_id,) if valid else ()


def application_view(answer, supported, question, *, evidence=()):
    plan=premise(question,evidence)
    if plan is None:return None
    # The policy itself must already be one of the verified claims. The
    # quoted evidence alone may veto a proof but cannot add a missing claim.
    if premise(question,supported)!=plan:return None
    text,offsets=_fold_with_offsets(answer)
    a,b,total,_cap=plan
    # A computed total cannot become a new policy ceiling merely because
    # its digits now occur in a supported calculation claim.
    for bound in re.finditer(r'\b(?:toi da|khong vuot qua)\s+('+N+r')\s*'+UNIT+
                            r'\s+trong\s+(?:mot|1)\s+nam hoc\b',text):
        if int(bound[1])!=_cap:return False
    spans=[]
    patterns=[(r'\bdang k[yi]\s+(?:them\s+)?('+N+r')\s*'+UNIT+r'\s+o k[yi] sau\b',b),
              (r'\bdang k[yi]\s+('+N+r')\s*'+UNIT+r'\s+o k[yi] dau\b',a),
              (r'\bva\s+('+N+r')\s*'+UNIT+r'\s+o k[yi] sau\b',b),
              (r'\b(?:tong so|tong cong)\s+('+N+r')\s*'+UNIT,total)]
    for pattern,value in patterns:
        for match in re.finditer(pattern,text):
            if int(match[1])!=value:return False
            start,end=match.span(1);spans.append((offsets[start],offsets[end-1]+1))
    for start,end in sorted(set(spans),reverse=True):
        answer=answer[:start]+' '*(end-start)+answer[end:]
    return answer if spans else None
