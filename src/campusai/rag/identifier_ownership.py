import re
from .course_credits import folded


_CODE=re.compile(r'(?<!\w)(?:[a-z][a-z0-9]*(?:[./_-][a-z0-9]+)+|[a-z]{2,}\d{2,})(?!\w)')
_ENTITY=re.compile(r'\b(?:phieu|don|bien ban|so theo doi)\b')


def _codes(text):
    return {m[0] for m in _CODE.finditer(folded(text)) if any(c.isdigit() for c in m[0])}


def _targets(text):
    text=folded(text)
    positions=list(_ENTITY.finditer(text));names=[]
    for i,position in enumerate(positions):
        end=positions[i+1].start() if i+1<len(positions) else len(text)
        name=re.split(r'\b(?:co ma|mang ma|ma bieu mau|ma hieu|la gi|nao|va thoi gian)\b|[?:;.!]',text[position.start():end],maxsplit=1)[0]
        name=re.sub(r'\s+va\s*$','',name).strip()
        if 2<=len(name.split())<=30:names.append(name)
    return names


def _bound(code,target,text):
    from ..retrieval.tokenizer_vi import source_body
    lines=[folded(line) for line in source_body({'content':text},decode_tables=False).splitlines() if line.strip()]
    for i,line in enumerate(lines):
        for match in _CODE.finditer(line):
            if match[0]!=code:continue
            prefix=line[:match.start()]
            if re.search(r'\b(?:ma (?:hieu )?quy trinh|process code)\b',prefix):continue
            if target and line==code and i>0:
                preceding=' '.join(lines[max(0,i-3):i])
                if preceding.endswith(target) and not any('quy trinh' in v for v in lines[i+1:i+3]):return True
            owner=prefix.rfind(target) if target else -1
            if owner>=0:
                later=[m.start() for m in _ENTITY.finditer(prefix) if m.start()>owner]
                if not later and not re.search(r'\bquy trinh\b',prefix[owner:]):return True
            if re.search(r'\bma bieu mau\s*[:=]?\s*$',prefix):
                block=' '.join(lines[max(0,i-2):min(len(lines),i+3)])
                if not target or target in block:
                    owners=_targets(block)
                    if not target or not owners or any(name==target for name in owners):return True
    return False


def supported(answer,claims,citations,results,question):
    query=folded(question);visible=folded(answer)
    targets=_targets(question)
    if not (re.search(r'\bma bieu mau\b',query+' '+visible) or targets and re.search(r'\bma\b',query)):return True
    if not targets:targets=_targets(answer)
    by_id={c.chunk_id:c for c in citations}
    originals={r.chunk_id:r.content for r in results}
    for code in _codes(answer):
        position=visible.find(code);prefix=visible[max(0,position-180):position]
        if re.search(r'\bma (?:hieu )?quy trinh\s+(?:la\s*)?$',prefix):continue
        owners=[(prefix.rfind(target),target) for target in targets if target in prefix]
        target=max(owners)[1] if owners else targets[0] if len(targets)==1 else None
        if targets and target is None:return False
        candidate_ids={ident for claim in claims if claim.status=='supported' and code in _codes(claim.text)
            for ident in claim.citation_ids}
        if not any(ident in by_id and ident in originals and _bound(code,target,by_id[ident].quote)
                and _bound(code,target,originals[ident]) for ident in candidate_ids):return False
    return True
