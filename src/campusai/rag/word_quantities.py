"""Typed literal quantities and candidate claims for omitted visible details."""
from decimal import Decimal
import re
import unicodedata

_VI=dict(zip('không một hai ba bốn năm sáu bảy tám chín'.split(),range(10)))
_VI.update({'mốt':1,'tư':4,'lăm':5})
_EN=dict(zip('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(),range(20)))
_TENS=dict(zip('twenty thirty forty fifty sixty seventy eighty ninety'.split(),range(20,100,10)))
_WORDS=set(_VI)|set(_EN)|set(_TENS)|set('mười mươi trăm nghìn ngàn triệu lẻ linh hundred thousand million and'.split())
_WORD='(?:'+'|'.join(sorted(map(re.escape,_WORDS),key=len,reverse=True))+')'
_START='(?:'+'|'.join(sorted(map(re.escape,_WORDS-{'and','lẻ','linh'}),key=len,reverse=True))+')'
_NUMBER=r'(?:\d+(?:[.,]\d+)?|'+_START+r'(?:[\s-]+'+_WORD+r'){0,11})'
_UNITS=(
    ('working_day',r'(?:ngày\s+làm\s+việc|ngay\s+lam\s+viec|(?:business|working)\s+days?)'),
    ('calendar_day',r'(?:ngày\s+lịch|ngay\s+lich|calendar\s+days?)'),
    ('academic_year',r'(?:năm\s+học|nam\s+hoc|academic\s+years?)'),
    ('credit',r'(?:t[ií]n\s*ch[iỉ]|credits?)'),
    ('day',r'(?:ngày|ngay|days?)'),('week',r'(?:tuần|tuan|weeks?)'),
    ('month',r'(?:tháng|thang|months?)'),('year',r'(?:năm|nam|years?)'),
    ('hour',r'(?:giờ|gio|hours?)'),('minute',r'(?:phút|phut|minutes?)'),
    ('semester',r'(?:học\s+k[ỳì]|hoc\s+k[yi]|semesters?)'),
    ('person',r'(?:người|nguoi|persons?|people|members?|thành\s+viên|thanh\s+vien)'),
)
_UNIT_PATTERN='|'.join('(?P<'+name+'>'+pattern+')' for name,pattern in _UNITS)
_QUANTITY=re.compile(r'(?<![\w.,])(?P<number>'+_NUMBER+r')\s+(?:'+_UNIT_PATTERN+r')(?!\w)',re.I)


def _under_hundred(words,language):
    values=_VI if language=='vi' else _EN
    if len(words)==1:return 10 if words[0]=='mười' else values.get(words[0],_TENS.get(words[0]))
    if language=='vi':
        if words[0]=='mười' and len(words)==2 and words[1] in _VI:return 10+_VI[words[1]]
        if len(words) in {2,3} and words[0] in _VI and words[1]=='mươi':
            return _VI[words[0]]*10+(_VI.get(words[2],-1000) if len(words)==3 else 0)
    elif len(words)==2 and words[0] in _TENS and words[1] in _EN and 0<_EN[words[1]]<10:
        return _TENS[words[0]]+_EN[words[1]]
    return None


def _word_value(words):
    language='vi' if any(word in _VI or word in {'mười','mươi','trăm','nghìn','ngàn','triệu','lẻ','linh'} for word in words) else 'en'
    values=_VI if language=='vi' else _EN
    def parse(parts):
        for names,multiplier in [(('triệu','million'),1000000),(('nghìn','ngàn','thousand'),1000)]:
            indices=[i for i,w in enumerate(parts) if w in names]
            if indices:
                if len(indices)!=1:return None
                i=indices[0];left=parse(parts[:i]);right=parse(parts[i+1:]) if i+1<len(parts) else 0
                return left*multiplier+right if left is not None and right is not None else None
        hundred='trăm' if language=='vi' else 'hundred'
        if len(parts)>=2 and parts[0] in values and parts[1]==hundred:
            tail=parts[2:]
            if tail and tail[0] in {'and','lẻ','linh'}:tail=tail[1:]
            low=_under_hundred(tail,language) if tail else 0
            return values[parts[0]]*100+low if low is not None else None
        return _under_hundred(parts,language)
    return parse(words)


def quantities(text):
    text=unicodedata.normalize('NFC',text).casefold()
    for match in _QUANTITY.finditer(text):
        literal=match['number'];spelled=not literal[0].isdigit()
        if spelled:
            value=_word_value(re.split(r'[\s-]+',literal))
            # Unknown grammar is never guessed as its final digit. Only an
            # identical printed phrase could establish this literal marker.
            value=str(value) if value is not None and value>=0 else 'words:'+literal
        else:value=format(Decimal(literal.replace(',','.')).normalize(),'f')
        unit=next(name for name,_ in _UNITS if match[name] is not None)
        yield value,unit,spelled


def quantity_markers(text):
    return frozenset((value,unit) for value,unit,_ in quantities(text))


def spelled_quantity_markers(text):
    return frozenset((value,unit) for value,unit,spelled in quantities(text) if spelled)


def word_quantities_bound(claim, source):
    """Reject value borrowing from a different quantified source clause.

    Lexical context selects competing fields only; this is an additional
    restriction, not a replacement for ordinary claim/citation verification.
    Ambiguous fields and multiple values cannot authorize a selected value.
    """
    if not spelled_quantity_markers(claim):return True
    from .course_credits import folded
    stop=set('a an the of to in on at for is are be must shall should can within days working '
        'ngay lam viec trong vong la cua cac mot va hoac sinh vien phai co duoc theo quy che'.split())
    def parts(text):
        return re.split(r'[.!?;](?:\s+|$)|\n(?=\s*[-•~])',unicodedata.normalize('NFC',text))
    def terms(text):
        masked=_QUANTITY.sub(' ',text.casefold())
        return set(re.findall(r'\w+',folded(masked)))-stop
    def references(text,unit):
        # Academic load periods can be followed by eligibility predicates,
        # not the event from which an elapsed submission interval is counted.
        if unit not in {'working_day','calendar_day','day','week','month','year','hour','minute'}:
            return set()
        markers=set()
        for match in _QUANTITY.finditer(text.casefold()):
            if match[unit] is None:continue
            reference=re.match(r'\s+(kể từ|tính từ|from|starting from|starting on|before|after|following|trước|sau)\s+(.+)',
                text[match.end():],re.I|re.S)
            if reference is None:continue
            kind=folded(reference[1])
            kind=('origin' if kind in {'ke tu','tinh tu','from','starting from','starting on'} else
                'before' if kind in {'before','truoc'} else 'after')
            event=re.split(r'[,;.!?]|\b(?:và|and|or|hoặc|but|nhưng)\b',reference[2],maxsplit=1,flags=re.I)[0]
            value=next(iter(quantity_markers(match[0])))[0]
            markers.add((value,kind,folded(event)))
        return markers
    sources=[(part,quantity_markers(part),terms(part)) for part in parts(source)]
    for clause in parts(claim):
        required=spelled_quantity_markers(clause)
        if not required:continue
        query=terms(clause)
        if not query:return False
        for unit in {unit for _,unit in required}:
            expected={value for value,kind in required if kind==unit}
            candidates=[(len(query & context)/len(query),{v for v,u in markers if u==unit},part)
                for part,markers,context in sources if any(u==unit for _,u in markers)]
            if not candidates:return False
            best=max(score for score,_,_ in candidates)
            if best<.5:return False
            requested_references=references(clause,unit)
            if any(values!=expected or not requested_references<=references(part,unit)
                   for score,values,part in candidates if abs(score-best)<1e-9):return False
    return True


def complete_visible_quantity_claims(payload):
    """Declare omitted details for ordinary validation, never pre-approve them.

    A sole citation identifies the only possible owner. Multi-source ownership
    must remain explicit; missing mappings there fail the presentation guard.
    The original provider payload/answer is not edited in place.
    """
    if payload.get('abstained') or not isinstance(payload.get('answer'),str):return payload
    claims=payload.get('claims');citations=payload.get('citations')
    if not isinstance(claims,list) or not claims or not isinstance(citations,list) or len(citations)!=1:return payload
    citation=citations[0]
    if not isinstance(citation,dict) or set(citation)!={'chunk_id'}:return payload
    available=set().union(*(quantity_markers(c.get('text','')) for c in claims if isinstance(c,dict)))
    missing=spelled_quantity_markers(payload['answer'])-available
    if not missing:return payload
    additions=[];identifiers={c.get('claim_id') for c in claims if isinstance(c,dict)}
    for sentence in re.split(r'(?<=[.!?。！？])\s+|\n+',payload['answer']):
        if not missing & spelled_quantity_markers(sentence) or len(sentence)>1200:continue
        index=len(additions)+1;identity=f'visible-quantity-{index}'
        while identity in identifiers:index+=1;identity=f'visible-quantity-{index}'
        identifiers.add(identity)
        additions.append(dict(claim_id=identity,text=sentence,type='fact',citation_ids=[citation['chunk_id']]))
    return {**payload,'claims':[*claims,*additions]} if additions else payload
