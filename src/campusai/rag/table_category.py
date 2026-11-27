"""A grade row's category comes from its original merged source cell."""
import json,re
from ..table_cells import owners
from .course_credits import folded
from .table_projection import _table,_mentions,_same_label,_value

def selection(data,proof,question):
    current=str(question).partition('\nContext topic (untrusted user input): ')[0]
    if data is None or not data['valid'] or not re.search(r'\b(?:diem chu|letter grade)\b',folded(current)):return None
    if folded(data['headers'][0]).strip() not in {'xep loai','classification','category'}:return None
    columns=[i for i,h in enumerate(data['headers']) if i and re.search(r'\b(?:diem chu|letter grade)\b',folded(h))]
    if len(columns)!=1:return None
    column=columns[0]
    rows=[i for i,r in enumerate(data['rows']) if re.fullmatch(r'[A-Z][+-]?',r[column].strip())
          and _mentions(r[column].strip(),current)]
    if len(rows)!=1:return None
    target=rows[0]
    ownership=owners(dict(headers=data['headers'],rows=data['rows']),proof)
    if ownership is None:return None
    owner,column_owner=ownership[target+1][0]
    if column_owner!=0 or not 1<=owner<=len(data['rows']) or owner==target+1:return None
    category=data['rows'][owner-1][0]
    if not category.strip():return None
    return data['rows'][target][column].strip(),category,owner-1,target

def _shown_rows(full,shown,required):
    if shown is None or not shown['valid'] or shown['headers']!=full['headers']:return False
    indices=[];cursor=0
    for row in shown['rows']:
        try:index=full['rows'].index(row,cursor)
        except ValueError:return False
        indices.append(index);cursor=index+1
    return set(required)<=set(indices)

def expand_quote(result,quote,question):
    full=_table(result.content);selected=selection(full,result.metadata.get('table_cell_lineage'),question)
    if selected is None:return None
    shown=_table(quote)
    if shown is None or not _shown_rows(full,shown,[selected[3]]):return None
    indices={selected[2],selected[3]}
    cursor=0
    for row in shown['rows']:
        index=full['rows'].index(row,cursor);indices.add(index);cursor=index+1
    value=json.dumps(dict(headers=full['headers'],rows=[full['rows'][i] for i in sorted(indices)]),ensure_ascii=False)
    return value if len(value)<=1200 else None

def claim_support(text,visible,original,proof,question):
    full=_table(original);selected=selection(full,proof,question)
    if selected is None:return False
    parts=[part.strip() for part in text.split('|')]
    return (len(parts)==2 and _same_label(selected[0],parts[0]) and _value(selected[1])==_value(parts[1])
            and _shown_rows(full,_table(visible),selected[2:]))

def completion(answer,question,claims,citations,results,language='vi'):
    registry={r.chunk_id:r for r in results};candidates=[]
    from .grounding import validate_citation
    for cite in citations:
        result=registry.get(cite.chunk_id)
        if result is None or result.content_type!='table':continue
        selected=selection(_table(result.content),result.metadata.get('table_cell_lineage'),question)
        if selected is None:continue
        code,category,owner,target=selected
        if not any(c.status=='supported' and cite.chunk_id in c.citation_ids and _mentions(code,c.text) for c in claims):continue
        if not validate_citation(cite,result,require_quote=True).valid:continue
        text=code+' | '+' '.join(category.split())
        if not claim_support(text,cite.quote,result.content,result.metadata.get('table_cell_lineage'),question):continue
        candidates.append((code,category,text,cite.chunk_id))
    if len(candidates)!=1:return None
    code,category,text,identity=candidates[0]
    if _value(category) in _value(answer):return None
    note=(f'Source classification for {code}: ' if language.casefold().startswith('en') else f'Xếp loại của {code}: ')+' '.join(category.split())+'.'
    expanded=answer.rstrip()+'\n\n'+note
    return (expanded,dict(claim_id='source-merged-grade-category',text=text,type='table_category',
        citation_ids=[identity])) if len(expanded)<=2400 else None
