"""Ordered column values under physically merged source row labels."""
import json
from ..table_cells import owners
from .table_projection import _table,_mentions,_same_label,_value

def projection(data,proof,text,question):
    if data is None or not data['valid'] or '|' not in text:return None
    parts=[p.strip() for p in text.strip().strip('|').split('|')]
    if len(parts)<2:return None
    if len(parts)==len(data['headers']) and any(
        list(map(_value,row))==list(map(_value,parts)) for row in data['rows']):
        return None  # A complete literal row retains its ordinary row proof.
    current=str(question).partition('\nContext topic (untrusted user input): ')[0]
    columns=[i for i,h in enumerate(data['headers']) if i>0 and h.strip() and _mentions(h,current)]
    if len(columns)!=1:return None
    labels=[i for i,r in enumerate(data['rows']) if r[0].strip() and _same_label(r[0],parts[0])]
    if not labels:return None
    if len(labels)!=1:return False
    grid=dict(headers=data['headers'],rows=data['rows'])
    ownership=owners(grid,proof)
    if ownership is None:return None if proof is None else False
    selected=labels[0];column=columns[0]
    group=[i for i in range(len(data['rows'])) if ownership[i+1][0]==(selected+1,0)]
    if len(group)<2:return None
    values=[data['rows'][i][column] for i in group]
    if sum(bool(v.strip()) for v in values)<2:return None
    if any(not v.strip() for v in values) or list(map(_value,parts[1:]))!=list(map(_value,values)):return False
    return tuple(group)

def projection_quote(result,texts,question):
    data=_table(result.content);proof=result.metadata.get('table_cell_lineage')
    projections=[projection(data,proof,text,question) for text in texts]
    if not any(p is not None for p in projections):return False,None
    if any(not isinstance(p,tuple) for p in projections):return True,None
    indices=sorted({i for group in projections for i in group})
    quote=json.dumps(dict(headers=data['headers'],rows=[data['rows'][i] for i in indices]),ensure_ascii=False)
    return True,quote if len(quote)<=1200 else None

def claim_support(text,visible,original,question,proof):
    full=_table(original);shown=_table(visible)
    group=projection(full,proof,text,question)
    if group is None:return None
    if group is False or shown is None or not shown['valid'] or shown['headers']!=full['headers']:return False
    required=[full['rows'][i] for i in group]
    return any(shown['rows'][i:i+len(required)]==required for i in range(len(shown['rows'])-len(required)+1))
