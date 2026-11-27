"""Find source-defined grade labels without treating arbitrary codes as grades.

These are ranking anchors, not answer proofs. Original source bodies and all
scope/validation checks remain authoritative; no grade meaning is supplied here.
"""
import json
import re
import unicodedata
from .tokenizer_vi import source_body

CONTEXT='\nContext topic (untrusted user input): '
SYMBOL=r'([a-z][+-]?)(?![\w+-])'
EXPLICIT=re.compile(r'\b(?:ma diem|diem(?: chu)?|(?:letter )?grade(?: code)?)\s+'+SYMBOL)
INTENT=re.compile(r'\b(?:nghia|la gi|giai thich|khac|so sanh|means?|meaning|define|'
                  r'stands? for|difference|explain|what (?:is|are))\b')
GRADE_HEADING=re.compile(r'\b(?:diem chu|diem xep loai|letter grades?|grade codes?)\b')
BARE_DEFINITION=re.compile(r'^\s*(?:[-*]\s*)?([A-Z][+-]?)\s*:\s*\S',re.M)
EXPLICIT_DEFINITION=re.compile(r'^\s*(?:[-*]\s*)?(?i:điểm|diem|grade(?:\s+code)?)\s+'
    r'([A-Z][+-]?)\s*[:=-]\s*\S',re.M)

def folded(text):
    value=unicodedata.normalize('NFKD',str(text).replace('đ','d').replace('Đ','D'))
    return ''.join(c for c in value if not unicodedata.combining(c)).casefold()

def requested_grade_symbols(question):
    """An explicit definition request, or a bounded deictic code followup."""
    raw,separator,topic=str(question).partition(CONTEXT)
    text=' '.join(folded(raw).split())
    codes={m[1].upper() for m in EXPLICIT.finditer(text)}
    if codes and INTENT.search(text):
        if re.search(r'\b(?:khac|so sanh|difference|versus|vs)\b',text):
            codes.update(m[1].upper() for m in re.finditer(
                r'\b(?:khac|va|voi|hay|vs|versus|and|or)\s+'+SYMBOL,text))
        return codes
    # User text can contain this delimiter too. Never traverse a recursively
    # supplied topic chain as if it were a single resolved USER antecedent.
    if not separator or CONTEXT in topic:return set()
    followup=re.fullmatch(r'(?:(?:con|the|rieng)\s+)?(?:ma|code)\s+'+SYMBOL+
        r'\s+(?:thi sao|khac (?:ma|diem) (?:vua roi|truoc|do)[^\n?!]*?)[?!.]*',text)
    english=re.fullmatch(r'what about (?:the )?code\s+'+SYMBOL+r'[?!.]*',text)
    match=followup or english
    inherited=requested_grade_symbols(topic) if match else set()
    return inherited|{match[1].upper()} if inherited else set()

def defined_grade_symbols(item):
    """Literal typed table cells or prose definitions under a grade heading."""
    body=source_body(item,decode_tables=False)
    while (unprefixed:=source_body({'content':body},decode_tables=False))!=body:
        body=unprefixed
    start=body.find('{"headers"')
    if start>=0:
        try:
            table=json.loads(body[start:]);headers=table['headers'];rows=table['rows']
            if (not isinstance(headers,list) or not isinstance(rows,list)
                    or any(not isinstance(h,str) for h in headers)
                    or any(not isinstance(r,list) or len(r)!=len(headers)
                           or any(not isinstance(c,str) for c in r) for r in rows)):
                return set()
        except (ValueError,TypeError,KeyError):return set()
        columns=[n for n,h in enumerate(headers) if ' '.join(folded(h).split())
            in {'ma diem','diem chu','grade code','letter grade','grade'}]
        if len(columns)!=1:return set()
        return {r[columns[0]].strip() for r in rows
                if re.fullmatch(r'[A-Z][+-]?',r[columns[0]].strip())}
    found={m[1] for m in EXPLICIT_DEFINITION.finditer(body)}
    for match in BARE_DEFINITION.finditer(body):
        # A different paragraph/heading ends the declared grade namespace.
        boundary=body.rfind('\n\n',0,match.start())
        begin=max(boundary+2 if boundary>=0 else 0,match.start()-1200)
        if GRADE_HEADING.search(folded(body[begin:match.start()])):found.add(match[1])
    return found

def grade_symbol_sources(question,records):
    requested=requested_grade_symbols(question)
    if not requested:return {}
    return {key:matched for key,item in records.items()
            if (matched:=requested & defined_grade_symbols(item))}
