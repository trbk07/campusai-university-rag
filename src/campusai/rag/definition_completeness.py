"""Complete a source-defined code list with its literal governing heading.

No label meaning or policy value is supplied here. New text is revalidated by
the ordinary grounding pipeline against the same source and citation.
"""
import re
from ..retrieval.grade_symbols import requested_grade_symbols,GRADE_HEADING,folded
from ..retrieval.tokenizer_vi import source_body

DEFINITION=re.compile(r'^\s*([A-Z][+-]?)\s*:\s*\S.{3,}$')

def compact(value):return ' '.join(folded(str(value)).split())

def completion(answer,question,claims,citations,results):
    requested=requested_grade_symbols(question)
    if not requested:return None
    registry={r.chunk_id:r for r in results};candidates=[]
    for citation in citations:
        row=registry.get(citation.chunk_id)
        if row is None or row.doc_id!=citation.doc_id or row.content_type!='text':continue
        quote=citation.quote
        body=source_body({'content':row.content})
        if not compact(quote) or compact(quote) not in compact(body):continue
        lines=quote.splitlines()
        for start,line in enumerate(lines):
            if not GRADE_HEADING.search(folded(line)):continue
            for end in range(start,min(start+3,len(lines))):
                header='\n'.join(lines[start:end+1])
                if not header.rstrip().endswith(':'):continue
                if any(':' in part for part in lines[start:end]):break
                definitions={};ordered=[]
                for part in lines[end+1:]:
                    match=DEFINITION.fullmatch(part)
                    if match is None:break
                    code=match[1]
                    if code in definitions:definitions={};break
                    definitions[code]=part;ordered.append(code)
                if not requested<=definitions.keys():break
                supported=[compact(c.text) for c in claims if c.status=='supported'
                           and citation.chunk_id in c.citation_ids]
                if not any(compact(definitions[c]) in supported for c in requested):break
                fragment=header+'\n'+'\n'.join(definitions[c] for c in ordered if c in requested)
                candidates.append((fragment,citation.chunk_id));break
    if len(candidates)!=1:return None
    text,identity=candidates[0]
    if all(compact(line) in compact(answer) for line in text.splitlines()):return None
    expanded=answer.rstrip()+'\n\n'+text
    return (expanded,text,identity) if len(expanded)<=2000 else None
