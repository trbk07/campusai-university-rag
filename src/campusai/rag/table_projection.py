"""Prove ordered projections under literal parent/child table headers.

Both visible evidence and the original grid must retain the same proof.
Source values and labels are never inferred or rewritten.
"""
from dataclasses import dataclass
import json
import re
import unicodedata


@dataclass(frozen=True)
class Projection:
    row: int
    header_row: int
    columns: tuple[int, ...]


def _table(content):
    if not isinstance(content,str) or len(content)>256000:
        return None
    start=content.find('{"headers"')
    try:
        data=json.loads(content[start:]) if start>=0 else None
    except (ValueError,TypeError):
        return None
    if not isinstance(data,dict):
        return None
    headers,rows=data.get('headers'),data.get('rows')
    if (not isinstance(headers,list) or not 3<=len(headers)<=32
            or any(not isinstance(h,str) for h in headers)):
        return None
    valid=(isinstance(rows,list) and 1<=len(rows)<=512
           and all(isinstance(r,list) and len(r)==len(headers) and all(isinstance(c,str) for c in r)
                   for r in rows))
    return {'headers':headers,'rows':rows,'valid':valid}


def _pattern(label):
    # Canonical words or ASCII spelling; different accented words stay distinct.
    value=unicodedata.normalize('NFC',label).strip()
    pieces=list(re.finditer(r'[^\W\d_]+|\d+|[^\w\s]',value))
    if not pieces:
        return None
    patterns=[]
    for i,piece in enumerate(pieces):
        if i:
            previous=pieces[i-1]
            gap=value[previous.end():piece.start()]
            if previous[0].isalpha()!=piece[0].isalpha() and previous[0].isalnum() and piece[0].isalnum():
                patterns.append(r'\s*')
            elif gap:
                patterns.append(r'\s+')
        word=piece[0].casefold()
        plain=''.join(c for c in unicodedata.normalize('NFD',word.replace('đ','d'))
                      if not unicodedata.combining(c))
        patterns.append('(?:'+'|'.join(map(re.escape,dict.fromkeys((word,plain))))+')')
    return ''.join(patterns)


def _mentions(label,text):
    pattern=_pattern(label)
    if pattern is None:
        return []
    return [m.span() for m in re.finditer(r'(?<!\w)'+pattern+r'(?![\w+\-]|[.,]\d)',
        unicodedata.normalize('NFC',text),re.I)]


def _same_label(label,value):
    pattern=_pattern(label)
    return bool(pattern and re.fullmatch(pattern,unicodedata.normalize('NFC',value).strip(),re.I))


def _value(value):
    value=' '.join(unicodedata.normalize('NFC',value).split()).casefold()
    # Remove layout space only around a printed binary range operator.
    # Separate digits, signs, decimals and locale punctuation stay distinct.
    return re.sub(r'(?<=\d)\s*([-–—÷])\s*(?=\d)',r'\1',value)


def _project(data,text,question):
    """None: outside format; False: unresolved/wrong; Projection: proved."""
    if '|' not in text or data is None:
        return None
    parts=[p.strip() for p in text.strip().strip('|').split('|')]
    if len(parts)<2:
        return None
    headers,rows=data['headers'],data['rows']
    starts=[i for i,h in enumerate(headers) if h.strip()]
    groups=[(i,next((j for j in starts if j>i),len(headers))) for i in starts if i>0]
    groups=[(a,b) for a,b in groups if b-a>=2]
    if not groups:
        return None
    current,_,topic=question.partition('\nContext topic (untrusted user input): ')
    parents=[(a,b) for a,b in groups if _mentions(headers[a],current)]
    flat=[i for i in starts if i>0 and all(i!=a for a,b in groups)]
    if not parents and any(_mentions(headers[i],current) for i in flat):
        return None  # A directly named ordinary column uses existing proofs.
    if not data['valid']:
        return False if parents else None
    first=next((i for i,r in enumerate(rows) if r[0].strip()),len(rows))
    structural=[(a,b) for a,b in groups if any(
        sum(bool(rows[i][c].strip()) for c in range(a,b))>=2 for i in range(first))]
    inherited=False
    if not parents and topic and (any(_mentions(r[0],current) for r in rows if r[0].strip())
            or any(_mentions(rows[i][c],current) for a,b in structural for i in range(first)
                   for c in range(a,b) if rows[i][c].strip())):
        parents=[(a,b) for a,b in groups if _mentions(headers[a],topic)]
        inherited=bool(parents)
    if not parents:
        # Blank headers on a continuation page are not a parent/child scheme.
        return None if not structural or len(parts)==len(headers) else False
    parent_context=topic if inherited else current
    if len(parents)!=1 or len(_mentions(headers[parents[0][0]],parent_context))!=1:
        return False
    begin,end=parents[0]
    if any(i!=begin and i>0 and _mentions(h,parent_context) for i,h in enumerate(headers) if h.strip()):
        return False
    leaves=[i for i in range(first) if all(rows[i][c].strip() for c in range(begin,end))]
    if len(leaves)!=1:
        return False
    leaf=leaves[0]
    if any(_same_label(rows[leaf][i],rows[leaf][j]) for i in range(begin,end) for j in range(i+1,end)):
        return False
    fields=current
    if not any(_mentions(rows[leaf][c],current) for c in range(begin,end)) and _mentions(headers[begin],topic):
        fields=topic
    named=[(c,span) for c in range(begin,end) for span in _mentions(rows[leaf][c],fields)]
    named=[(c,span) for c,span in named if not any(span!=other and other[0]<=span[0] and span[1]<=other[1]
                                                for _,other in named)]
    if (not named or len({c for c,_ in named})!=len(named)
            or len(parts)!=len(named)+1 or any(not p for p in parts)):
        return False
    columns=tuple(c for c,span in sorted(named,key=lambda pair:pair[1]))
    matching=[i for i,r in enumerate(rows) if r[0].strip() and _same_label(r[0],parts[0])]
    if len(matching)!=1:
        return False
    selected=matching[0]
    row_context=current if any(_mentions(r[0],current) for r in rows if r[0].strip()) else topic or current
    requested=[(i,span) for i,r in enumerate(rows) if r[0].strip() for span in _mentions(r[0],row_context)]
    requested=[(i,span) for i,span in requested if not any(span!=other and other[0]<=span[0] and span[1]<=other[1]
                                                        for _,other in requested)]
    if selected not in {i for i,_ in requested}:
        return False
    finish=next((i for i in range(selected+1,len(rows)) if rows[i][0].strip()),len(rows))
    if any(rows[i][c].strip() for i in range(selected+1,finish) for c in columns):
        return False
    if any(not rows[selected][c].strip() or _value(cell)!=_value(rows[selected][c])
           for cell,c in zip(parts[1:],columns)):
        return False
    return Projection(selected,leaf,columns)


def claim_support(text,visible,original,question):
    full,quoted=_table(original),_table(visible)
    from .headed_record_rows import support
    record=support(full,quoted,text,question)
    if record is not None:return record
    source=_project(full,text,question)
    shown=_project(quoted,text,question)
    if source is None and shown is None:
        return None
    if not isinstance(source,Projection) or not isinstance(shown,Projection):
        return False
    if quoted['headers']!=full['headers'] or source.columns!=shown.columns:
        return False
    cursor=0
    for row in quoted['rows']:
        try:
            cursor=full['rows'].index(row,cursor)+1
        except ValueError:
            return False
    return True


def projection_quote(content,texts,question):
    """Return (applicable, quote), retaining whole original rows and headers."""
    data=_table(content)
    from .headed_record_rows import quote as record_quote
    record=record_quote(data,texts,question)
    if record is not None:return True,record
    from .headed_record_rows import identified
    if any(identified(data,text) for text in texts):return True,None
    proofs=[_project(data,text,question) for text in texts]
    if not any(p is not None for p in proofs):
        return False,None
    if not proofs or any(not isinstance(p,Projection) for p in proofs):
        return True,None
    selected=sorted({i for p in proofs for i in [p.header_row,p.row]})
    quote=json.dumps({'headers':data['headers'],'rows':[data['rows'][i] for i in selected]},ensure_ascii=False)
    return True,quote if len(quote)<=1200 else None
