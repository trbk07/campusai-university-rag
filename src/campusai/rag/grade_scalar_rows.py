import json
import re

from .course_credits import folded


def headed_table(quote):
    from .grade_ranges import _letter_header
    try:table=json.loads(str(quote)[str(quote).index('{"headers"'):])
    except (ValueError,TypeError):return None
    if not isinstance(table,dict):return None
    headers=table.get('headers');rows=table.get('rows')
    if (not isinstance(headers,list) or not headers or not isinstance(rows,list) or not rows
            or any(not isinstance(h,str) for h in headers)
            or any(not isinstance(row,list) or len(row)!=len(headers)
                   or any(not isinstance(cell,str) for cell in row) for row in rows)):
        return None
    names=[' '.join(folded(h).split()) for h in headers]
    letters=[i for i,name in enumerate(names) if _letter_header(name)]
    if len(letters)!=1:return None
    columns={}
    for i,name in enumerate(names):
        match=re.fullmatch(r'(?:thang diem|diem he|scale)\s*(\d+)',name)
        if not match:continue
        if match[1] in columns:return None
        columns[match[1]]=i
    return (table,letters[0],columns) if columns else None


def row_application(quote,value):
    from .grade_ranges import INTERVAL,GRADE,NUMBER,decimal
    parsed=headed_table(quote)
    if parsed is None or value is None:return None
    table,letter,columns=parsed
    candidates=[]
    for row in table['rows']:
        grade=row[letter].strip()
        if not GRADE.fullmatch(grade):continue
        for scale,column in columns.items():
            interval=INTERVAL.fullmatch(folded(row[column]).strip().replace('→','-'))
            if interval and decimal(interval[1])<=value<=decimal(interval[2]):
                scalars={name:decimal(row[i].strip()) for name,i in columns.items()
                         if re.fullmatch(NUMBER,row[i].strip())}
                candidates.append(dict(grade=grade,scalars=scalars,input_scale=scale))
    return candidates[0] if len(candidates)==1 else None


def scalar_grade_fields_supported(text,quotes,question,scale,grade):
    from .grade_ranges import NUMBER,decimal,_range_statements,requested_scales,score_input
    fields=[]
    for quote in quotes or ():
        parsed=headed_table(quote)
        if parsed is None:continue
        table,letter,columns=parsed
        if scale not in columns:continue
        for row in table['rows']:
            if row[letter].strip()!=grade:continue
            cell=row[columns[scale]].strip()
            if re.fullmatch(NUMBER,cell):fields.append((decimal(cell),row))
    if not fields or len({value for value,row in fields})!=1:return False
    if re.search(r'\b(?:khoang|interval|range|can tren|can duoi|upper bound|lower bound)\b',folded(question)):
        return False
    ranges=set(_range_statements(text))
    if ranges and requested_scales(text):
        value=score_input(question)
        proofs=[p for quote in quotes if (p:=row_application(quote,value)) and p['grade']==grade]
        if not proofs:return False
        source_scales={p['input_scale'] for p in proofs}
        incoming=(r'\b(?:diem(?: hoc phan| mon(?: hoc)?)?|score|marks?)\s+(?:tu\s+|from\s+)?'
            +NUMBER+r'\s*(?:den|to|÷|–|—|-)\s*'+NUMBER+r'(?!\w|[.,]\d)')
        explicit_scale=r'(?:thang(?: diem)?|scale)\s*(\d+)(?!\w|[.,]\d)'
        view=folded(text)
        covered=set()
        for match in re.finditer(incoming,view):
            suffix=re.match(r'\s*(?:tren\s+|on\s+)?'+explicit_scale,view[match.end():])
            prefix=re.search(explicit_scale+r'\s*[:,]?\s*$',view[:match.start()])
            if any(m and m[1] not in source_scales for m in (prefix,suffix)):return False
            covered.update(_range_statements(match[0]))
        if not ranges<=covered:return False
    allowed=set().union(*(set(_range_statements(cell)) for value,row in fields for cell in row))
    return ranges<=allowed


def without_converted_output(text):
    from .grade_ranges import NUMBER
    pattern=(r'\b(?:tuong ung|quy doi|maps? to|converts? to)\s+'
             r'(?:(?:voi|la|thanh|to|is)\s+)?'+NUMBER+
             r'\s+(?:diem|points?)\s+(?:tren|on)\s+(?:thang(?: diem)?|scale)\s*\d+(?!\w|[.,]\d)')
    text=re.sub(pattern,' converted-output ',text)
    joined=(r'\b(?:la|thanh|is|grade(?: of)?)\s+[abcdf][+-]?\s+(?:va|and)\s+'
            +NUMBER+r'\s+(?:diem|points?)\s+(?:tren|on)\s+(?:thang(?: diem)?|scale)\s*\d+(?!\w|[.,]\d)')
    return re.sub(joined,' converted-output ',text)


def input_scale_view(answer,quotes,value):
    from .grade_ranges import NUMBER,decimal
    from .footnotes import _fold_with_offsets
    from .typed_numeric import mask
    proofs=[proof for quote in quotes if (proof:=row_application(quote,value))]
    if not proofs:return answer
    text,offsets=_fold_with_offsets(answer)
    pattern=(r'(?<![\w.,])('+NUMBER+r')\s*(?:\(\s*)?(?:(?:diem|points?)\s+)?'
        r'(?:(?:tren|on)\s+)?(?:thang(?: diem)?|scale)\s*(\d+)(?!\w|[.,]\d)')
    spans=[m.span(2) for m in re.finditer(pattern,text)
           if decimal(m[1])==value and all(p['input_scale']==m[2] for p in proofs)]
    return mask(answer,offsets,spans)


def scalar_application_supported(answer,quotes,question,value):
    from .grade_ranges import NUMBER,decimal,requested_scales
    proofs=[proof for quote in quotes if (proof:=row_application(quote,value))]
    if not proofs:return True
    targets=requested_scales(question)
    pattern=(r'(?<![\w.,])('+NUMBER+r')\s+(?:(?:diem|points?)\s+)?'
             r'(?:tren|on)\s+(?:thang(?: diem)?|scale)\s*(\d+)(?!\w|[.,]\d)')
    for match in re.finditer(pattern,folded(answer)):
        output=decimal(match[1]);scale=match[2]
        if output==value and all(proof['input_scale']==scale for proof in proofs):continue
        if scale not in targets:return False
        if any(proof['scalars'].get(scale)!=output for proof in proofs):return False
    if len(targets)==1:
        target=next(iter(targets))
        if all(target in proof['scalars'] for proof in proofs):
            output_pattern=(r'\b(?:diem(?: so)? quy doi|converted (?:grade )?points?|grade points?|'
                r'tuong ung(?: voi)?|quy doi thanh)\s*(?:(?:la|is)\s+|[:=]\s*)?'
                r'('+NUMBER+r')(?!\w|[.,]\d)')
            for match in re.finditer(output_pattern,folded(answer)):
                if any(proof['scalars'][target]!=decimal(match[1]) for proof in proofs):return False
    return True
