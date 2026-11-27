import re

from .course_credits import folded
from .grade_scalar_rows import headed_table,row_application


LABEL=re.compile(r'(?<!\w)[ABCDF][+-]?(?![\w+\-])')


def literal_rows_supported(texts,quote,question):
    if len(set(LABEL.findall(' '.join(texts))))<2:return None
    parsed=headed_table(quote)
    if parsed is None:return None
    from .grade_ranges import NUMBER,decimal,_range_statements,score_input
    table,letter,columns=parsed
    value=score_input(question)
    if value is None:return None
    proof=row_application(quote,value)
    if proof is None:return False
    def canonical(cell):
        cell=' '.join(folded(cell).split())
        if re.fullmatch(NUMBER,cell):return ('scalar',decimal(cell))
        ranges=_range_statements(cell.replace('→','-'))
        return ('range',tuple(ranges)) if ranges else ('literal',cell)
    originals=[tuple(canonical(cell) for cell in row if cell.strip()) for row in table['rows']]
    selected=set()
    for text in texts:
        labels=LABEL.findall(text)
        cells=tuple(canonical(cell.strip()) for cell in text.split('|') if cell.strip())
        if len(labels)!=1 or cells not in originals:return False
        selected.update(labels)
    return proof['grade'] in selected


def application_view(answer,quotes,question,*,doc_ids=None):
    labels=set(LABEL.findall(answer))
    if len(labels)<2:return None
    if doc_ids is not None and len(set(doc_ids))!=1:return None
    from .grade_ranges import NUMBER,decimal,_range_statements,score_input,requested_scales
    from .footnotes import _fold_with_offsets
    from .typed_numeric import mask
    value=score_input(question)
    if value is None:return None
    catalog={};primary=set()
    for quote in quotes:
        parsed=headed_table(quote)
        if parsed is None:
            from .prose_grade_fields import fields as prose_fields
            prose=prose_fields(quote,value)
            if prose is None:return None
            facts,applied=prose
            if not facts:return False
            primary.update(applied)
            for grade,fact in facts.items():
                if grade in catalog and catalog[grade]!=fact:return False
                catalog[grade]=fact
            continue
        table,letter,columns=parsed
        proof=row_application(quote,value)
        if proof:primary.add(proof['grade'])
        for row in table['rows']:
            grade=row[letter].strip()
            if not LABEL.fullmatch(grade):continue
            fields={scale:cell for scale,i in columns.items() if (cell:=row[i].strip())}
            fact=(fields,tuple(folded(c.strip()) for i,c in enumerate(row) if i!=letter and i not in columns.values() and c.strip()))
            if grade in catalog and catalog[grade]!=fact:return False
            catalog[grade]=fact
    if len(primary)!=1 or not primary<=labels or not labels<=catalog.keys():return False
    normalized,offsets=_fold_with_offsets(answer)
    boundaries=list(re.finditer(r'[;!?]|\.(?!\d)|\b(?:con|whereas|trong khi)\b|'
        r'\b(?:va|and)\s+(?=(?:muc\s+)?(?:diem chu|letter grade|grade)\s+[abcdf][+\-]?(?!\w))',normalized))
    spans=[];start=0;clauses=[]
    for boundary in boundaries:
        clauses.append((start,boundary.start()));start=boundary.end()
    clauses.append((start,len(normalized)))
    scale=r'(?:thang(?: diem)?|scale|he)\s*(\d+)(?!\w|[.,]\d)'
    interval=re.compile(r'(?<![\w.,])(?:tu\s+|from\s+)?'+NUMBER+r'\s*(?:den(?:\s+can)?|to|÷|–|—|-)\s*'+NUMBER+r'(?!\w|[.,]\d)')
    numbers=re.compile(r'(?<![\w.,])'+NUMBER+r'(?!\w|[.,]\d)')
    for left,right in clauses:
        clause=normalized[left:right]
        if not clause.strip():continue
        original=answer[offsets[left]:offsets[right-1]+1]
        grades=set(LABEL.findall(original))
        if len(grades)!=1:return False
        fields,categories=catalog[next(iter(grades))]
        for parenthesis in re.finditer(r'\(([^()]*)\)',clause):
            category=re.sub(r'^(?:ket qua|xep loai|result|outcome)\s*(?:(?:la|is)\s+)?','',parenthesis[1].strip())
            if category and not re.search(r'\d',category) and category not in categories:return False
        named_category=re.search(r'\b(?:ket qua|xep loai|classification|outcome|result)\s*(?:(?:la|is)\s+)?([^,;.!?()]+)',clause)
        if named_category and named_category[1].strip() not in categories:return False
        polarity=clause
        for category in categories:
            if not category:continue
            named=r'\b(?:ket qua|result|outcome|xep loai)\s*(?:(?:la|is)\s+)?'+re.escape(category)+r'\b'
            polarity=re.sub(named,' category-outcome ',polarity)
            polarity=re.sub(r'\(\s*'+re.escape(category)+r'\s*\)',' category-outcome ',polarity)
        if re.search(r'\b(?:khong|chua|chang|not|never)\b',polarity):return False
        outcome=re.search(r'\b(?:ket qua|result|outcome)\s*(?:(?:la|is)\s+)?(khong dat|dat|pass|fail)\b',clause)
        if outcome and outcome[1] not in categories:return False
        covered=[]
        def mark(begin,end):
            covered.extend((begin+m.start(),begin+m.end()) for m in numbers.finditer(clause[begin:end]))
        def seen(begin,end):return any(a<=begin and end<=b for a,b in covered)
        def scalar_supported(raw,axis):
            if axis not in fields:return False
            cell=fields[axis]
            if re.fullmatch(NUMBER,cell):return decimal(raw)==decimal(cell)
            ranges=_range_statements(cell)
            from .prose_grade_fields import contains
            return len(ranges)==1 and contains(ranges[0],decimal(raw))
        for match in interval.finditer(clause):
            claimed=set(_range_statements(match[0]))
            axes={axis for axis,cell in fields.items() if claimed and claimed==set(_range_statements(cell))}
            if not axes:return False
            suffix=re.match(r'\s*(?:(?:tren|o|on)\s+)?'+scale,clause[match.end():])
            if suffix:
                if suffix[1] not in axes:return False
                mark(match.end(),match.end()+suffix.end())
            mark(*match.span())
        unary=re.compile(r'(?<!\w)(?:duoi|below|under|tren|above|at least|at most|it nhat|toi da|[<>]=?|[≤≥])\s*'+NUMBER+r'(?!\w|[.,]\d)')
        for match in unary.finditer(clause):
            if set(_range_statements(match[0])) not in [set(_range_statements(cell)) for cell in fields.values()]:return False
            mark(*match.span())
        pair=re.compile(r'(?<![\w.,])('+NUMBER+r')\s*(?:(?:diem|points?)\s+)?(?:\(\s*)?(?:(?:tren|o|on)\s+)?'+scale)
        for match in pair.finditer(clause):
            if seen(*match.span(1)):continue
            if not scalar_supported(match[1],match[2]):return False
            mark(*match.span())
        prefix=re.compile(scale+r'\s*(?:la|is|:|=)\s*('+NUMBER+r')(?!\w|[.,]\d)')
        for match in prefix.finditer(clause):
            if not scalar_supported(match[2],match[1]):return False
            mark(*match.span())
        target=requested_scales(question)
        output=re.compile(r'\b(?:diem(?: so)? quy doi|converted points?|tuong ung(?: voi)?)\s*(?:(?:la|is)\s+)?('+NUMBER+r')(?!\w|[.,]\d)')
        for match in output.finditer(clause):
            if seen(*match.span(1)):continue
            if len(target)!=1:return False
            axis=next(iter(target))
            if axis not in fields or not re.fullmatch(NUMBER,fields[axis]) or not scalar_supported(match[1],axis):return False
            mark(*match.span())
        incoming=re.compile(r'\b(?:diem(?: hoc phan| mon(?: hoc)?)?|score)\s*(?:(?:la|of)\s+)?('+NUMBER+r')(?!\w|[.,]\d)')
        for match in incoming.finditer(clause):
            if seen(*match.span(1)):continue
            axes=[axis for axis,cell in fields.items() if _range_statements(cell) and scalar_supported(match[1],axis)]
            if len(axes)!=1 or decimal(match[1])!=value:return False
            mark(*match.span())
        numeric=list(numbers.finditer(clause))
        if not numeric or any(not seen(*match.span()) for match in numeric):return False
        spans.extend((left+match.start(),left+match.end()) for match in numeric)
    return mask(answer,offsets,spans)
