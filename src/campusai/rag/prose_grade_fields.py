import re

from .course_credits import folded


def contains(statement,value):
    kind=statement[0]
    if kind=='interval':
        return statement[1]<=value and (value<=statement[2] if statement[3] else value<statement[2])
    bound=statement[1]
    return {'lt':value<bound,'le':value<=bound,'gt':value>bound,'ge':value>=bound}.get(kind,False)


def fields(quote,value):
    from .grade_ranges import NUMBER,_range_statements
    if not isinstance(quote,str) or quote.lstrip().startswith(('{','[')):return None
    expression=(r'(?:(?:tu|from)\s+)?'+NUMBER+r'\s*(?:den(?:\s+can)?|to|[-–—÷])\s*'+NUMBER
        +r'|(?:duoi|below|under|tren|above|at least|at most|it nhat|toi da|[<>]=?|[≤≥])\s*'+NUMBER)
    pattern=re.compile(r'(?<![\w+\-])([ABCDF][+\-]?)\s*\(([^()\n]+)\)\s*:?[ \t]*([^\n]*)')
    catalog={};primary=set()
    for match in pattern.finditer(quote):
        raw=folded(match[2]).strip()
        if not re.fullmatch(expression,raw):continue
        ranges=_range_statements(raw)
        if len(ranges)!=1:continue
        category=folded(match[3].strip())
        fact=({'':match[2]},(category,) if category else ())
        if match[1] in catalog and catalog[match[1]]!=fact:return {},set()
        catalog[match[1]]=fact
        if contains(ranges[0],value):primary.add(match[1])
    return (catalog,primary) if catalog else None
