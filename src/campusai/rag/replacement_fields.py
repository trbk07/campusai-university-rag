"""Project explicit hypothetical course values through a literal field owner.

The question supplies operands, never documentary facts. The source must
independently state which course owns the recorded credit field.
"""
import re
from .course_credits import folded
from .footnotes import _fold_with_offsets
from .typed_numeric import N,number,mask

_QUANTITY=re.compile(r'(?<![\w.,+-])('+N+r')\s+(?:tin chi|tc)\b')
_PREMISE=re.compile(r'\bhoc phan thay the co\s+('+N+r')\s+(?:tin chi|tc)\s+'
    r'(?:da\s+)?duoc (?:dung|chap nhan) thay\s+(?:mot\s+)?hoc phan\s+('+N+r')\s+(?:tin chi|tc)\b')
_FIELD=re.compile(r'(?:^|[\n;.!?])\s*[-=]?\s*so tin chi\s*:\s*la cua hoc phan\s+'
    r'(?:(ma no)\s+)?thay the(?:\s*-\s*tuong duong(?:\s+hoac\s+thay the)?)?'
    r'[.;]?(?=[ \t]*(?:\n|$))')
_CONCLUSION=re.compile(r'\bso tin chi (?:ghi|the hien)\s*(?:la\s*)?('+N+r')\s+(?:tin chi|tc)\b')


def _premises(question):
    text=folded(str(question or '').partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:gia su|gia dinh)\b',text):return None
    if re.search(r'\b(?:khong|chang|chua)\s+(?:phai\s+)?(?:gia su|gia dinh)\b',text):return None
    matches=list(_PREMISE.finditer(text))
    if len(matches)!=1 or len(_QUANTITY.findall(text))!=2:return None
    match=matches[0];new,old=number(match[1]),number(match[2])
    if new<=0 or old<=0:return None
    return dict(new=new,old=old)


def _selectors(texts):
    found=set()
    for text in texts:
        # Preserve physical line boundaries and literal punctuation in rules.
        value,_=_fold_with_offsets(str(text))
        for match in _FIELD.finditer(value):found.add('old' if match[1] else 'new')
    return found


def _owner(supported,evidence):
    selected=_selectors(supported);printed=_selectors(evidence)
    return next(iter(selected)) if len(selected)==1 and selected==printed else None


def application_view(answer,supported,question,*,evidence=()):
    text,offsets=_fold_with_offsets(answer);matches=list(_CONCLUSION.finditer(text))
    if not matches:return None
    inputs=_premises(question);owner=_owner(supported,evidence)
    if inputs is None or owner is None:return False
    spans=[]
    for match in matches:
        if number(match[1])!=inputs[owner]:return False
        left=max((m.end() for m in re.finditer(r'[;.!?](?!\d)',text[:match.start()])),default=0)
        if re.search(r'\b(?:khong|chua|chang)\b',text[left:match.start()]):return False
        tail=text[match.end():]
        role=re.match(r'\s+cua hoc phan\s+(duoc\s+)?thay the\b',tail)
        if role and ('old' if role[1] else 'new')!=owner:return False
        spans.append(match.span(1))
    return mask(answer,offsets,spans)


def complete_application(question,answer,claims,citations,language,*,results=()):
    """Fill a missing value only; the whole result still runs normal validation."""
    from .request_completeness import requested_credit_value_present
    inputs=_premises(question)
    if inputs is None or not re.search(r'\b(?:ghi|the hien)\b',folded(question)):return None
    # A single explicit rule provenance, never a cross-PDF field union.
    if len(citations)!=1:return None
    identity=citations[0].chunk_id
    texts=[claim['text'] for claim in claims if isinstance(claim,dict)
        and isinstance(claim.get('text'),str) and claim.get('citation_ids')==[identity]]
    owner=_owner(texts,[citations[0].quote])
    if owner is None:return None
    original=[result.content for result in results if result.chunk_id==identity]
    if original and _selectors(original)!={owner}:return False
    if requested_credit_value_present(question,answer):return None
    value=format(inputs[owner],'f');role='được thay thế' if owner=='old' else 'thay thế'
    sentence=(f'Với giả thiết bạn nêu, số tín chỉ ghi là {value} tín chỉ của học phần {role}.'
        if language.casefold().startswith('vi') else None)
    if sentence is None or len(answer)+len(sentence)+2>6000:return None
    return answer.rstrip()+'\n\n'+sentence
