"""Literal source spans when a wrapped paragraph occupies a table header.

The header and cells remain original data. Matching recognizes whole literal
claims; lexical overlap only detects an applicable but unproved format.
"""
import json
import re
import unicodedata

def compact(value):
    return ' '.join(unicodedata.normalize('NFC',str(value)).casefold().split())

def _parts(table):
    if not isinstance(table,dict):return None
    hs,rows=table.get('headers'),table.get('rows')
    if (not isinstance(hs,list) or len(hs)!=1 or not isinstance(hs[0],str)
        or len(hs[0])<25 or len(re.findall(r'\w+',hs[0]))<4
        or not isinstance(rows,list) or not rows
        or any(not isinstance(r,list) or len(r)!=1 or not isinstance(r[0],str) for r in rows)):
        return None
    first=rows[0][0].lstrip()
    if not first or not first[0].islower() or hs[0].rstrip()[-1] in '.;:?!':return None
    return [hs[0],*(r[0] for r in rows)]

def quote(table,texts):
    parts=_parts(table)
    if parts is None or not texts:return False,None
    pieces=[compact(p) for p in parts];joined=' '.join(pieces)
    hwords=set(re.findall(r'\w+',pieces[0]));applicable=False;spans=[]
    for text in texts:
        words=set(re.findall(r'\w+',compact(text)))
        if len(words & hwords)>=4 and len(words & hwords)/len(hwords)>=.7:applicable=True
        found=list(re.finditer(re.escape(compact(text)),joined)) if compact(text) else []
        if len(found)!=1:return applicable,None
        spans.append(found[0].span())
    if not any(start<len(pieces[0])<end for start,end in spans):return False,None
    end=max(right for left,right in spans);offset=0;last=0
    for n,piece in enumerate(pieces):
        if offset<end:last=n
        offset+=len(piece)+1
    selected=dict(headers=table['headers'],rows=table['rows'][:last])
    value=json.dumps(selected,ensure_ascii=False)
    return True,value if len(value)<=1200 else None

def view(original,selected):
    """Reconstruct only an exact original header plus its leading whole cells."""
    source=_parts(original);parts=_parts(selected)
    if source is None or parts is None:return None
    if selected['headers']!=original['headers'] or selected['rows']!=original['rows'][:len(selected['rows'])]:return None
    text=' '.join(compact(p) for p in parts)
    if len(list(re.finditer(re.escape(text),' '.join(compact(p) for p in source))))!=1:return None
    return '\n'.join(parts)
