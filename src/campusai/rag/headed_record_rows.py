import json
import re
import unicodedata
from .course_credits import folded


_CODE_HEADERS=frozenset({'course code','subject code','code','identifier','ma hoc phan',
    'ma so hoc phan','ma so','ma mon','ma hp'})


def _value(text):
    value=unicodedata.normalize('NFC',text).casefold()
    value=re.sub(r'\s*[-–—]\s*','-',value)
    return ' '.join(value.split())


def _identity(text):
    return _value(re.sub(r'\([^()]*\)\s*$','',text.strip()))


def _code(text):
    if re.search(r'\d',text) and re.fullmatch(r'[A-Za-z][A-Za-z0-9.\-]*(?:\r?\n[A-Za-z0-9.\-]+)+',text.strip()):
        return _value(re.sub(r'\s+','',text))
    return _value(re.sub(r'(?<=\w)[ \t]*\.[ \t]*(?=\w)', '.',text))


def identified(data,text):
    if data is None or '|' not in text:return False
    headers=data['headers']
    if not any(folded(h) in _CODE_HEADERS for h in headers):return False
    if not any(h.strip() and not headers[i+1].strip() for i,h in enumerate(headers[:-1]) if i>0):return False
    parts=[part.strip() for part in text.strip().strip('|').split('|')]
    for offset in (0,1):
        if len(parts)<=offset+2:continue
        code=_code(parts[offset])
        if (re.fullmatch(r'[a-z][a-z0-9.\-]*',code) and re.search(r'\d',code)
                and len(_identity(parts[offset+1]).split())>=2):return True
    return False


def _proof(data,text,question):
    if data is None or not data.get('valid') or '|' not in text:return None
    headers,rows=data['headers'],data['rows']
    start=next((i for i,row in enumerate(rows) if row[0].strip()),len(rows))
    if start==0:return None
    leaves=[i for i in range(start) if sum(bool(cell.strip()) for cell in rows[i])>=2]
    if len(leaves)!=1:return None
    leaf=leaves[0]
    parts=[part.strip() for part in text.strip().split('|')]
    while parts and not parts[0]:parts.pop(0)
    while parts and not parts[-1]:parts.pop()
    if not parts:return None
    if any(not part for part in parts):return None
    q=_value(question.split('\nContext topic (untrusted user input):')[0])
    matches=[]
    for index,row in enumerate(rows[start:],start):
        if not row[0].strip():continue
        entities=[col for col in range(1,len(headers)) if headers[col].strip()
            and len(_identity(row[col]).split())>=2
            and not re.search(r'\d',_identity(row[col]))
            and _identity(row[col]) and re.search(r'(?<!\w)'+re.escape(_identity(row[col]))+r'(?!\w)',q)]
        if len(entities)!=1:continue
        entity=entities[0]
        full=[cell for cell in row if cell.strip()]
        if len(parts)==len(full) and all(_code(a)==_code(b) for a,b in zip(parts,full)):
            matches.append((index,leaf));continue
        for begin in range(entity+1,len(headers)):
            if not headers[begin].strip() or begin+1==len(headers) or headers[begin+1].strip():continue
            end=next((i for i in range(begin+1,len(headers)) if headers[i].strip()),len(headers))
            count=end-begin
            if len(parts)<=count or not all(rows[leaf][c].strip() for c in range(begin,end)):continue
            prefix=parts[:-count]
            valid_prefix=len(prefix)==1 and _identity(prefix[0])==_identity(row[entity])
            if identified(data,text):
                for column in range(1,entity):
                    if folded(headers[column]) not in _CODE_HEADERS:continue
                    if len(prefix)==2:
                        valid_prefix=valid_prefix or (_code(prefix[0])==_code(row[column])
                            and _identity(prefix[1])==_identity(row[entity]))
                    elif len(prefix)==3:
                        valid_prefix=valid_prefix or (_value(prefix[0])==_value(row[0])
                            and _code(prefix[1])==_code(row[column])
                            and _identity(prefix[2])==_identity(row[entity]))
            if not valid_prefix:continue
            if not any(_identity(rows[leaf][c]) in q for c in range(begin,end)):continue
            if all(_value(a)==_value(b) and b.strip() for a,b in zip(parts[-count:],row[begin:end])):
                matches.append((index,leaf))
    if len(matches)!=1:return None
    index,leaf=matches[0]
    finish=next((i for i in range(index+1,len(rows)) if rows[i][0].strip()),len(rows))
    if any(any(cell.strip() for cell in row[1:]) for row in rows[index+1:finish]):return None
    return index,leaf


def quote(data,texts,question):
    proofs=[_proof(data,text,question) for text in texts]
    if not proofs or any(proof is None for proof in proofs):return None
    selected=sorted({index for proof in proofs for index in proof})
    value=json.dumps(dict(headers=data['headers'],rows=[data['rows'][index] for index in selected]),ensure_ascii=False)
    return value if len(value)<=1200 else None


def support(full,shown,text,question):
    proof=_proof(full,text,question)
    visible=_proof(shown,text,question)
    if proof is None or visible is None:
        return False if identified(full,text) or identified(shown,text) else None
    if full['headers']!=shown['headers']:return False
    cursor=0
    for row in shown['rows']:
        try:cursor=full['rows'].index(row,cursor)+1
        except ValueError:return False
    return True
