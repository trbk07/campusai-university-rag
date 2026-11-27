"""Prove score-to-grade applications from literal ranges, never a grade scale list."""
import json
import re
import unicodedata
from dataclasses import replace
from decimal import Decimal

from .course_credits import folded

NUMBER = r'\d+(?:[.,]\d+)?'
INTERVAL = re.compile(r'('+NUMBER+r')\s*(?:÷|–|—|-|den|to)\s*('+NUMBER+r')')
GRADE = re.compile(r'[ABCDF][+-]?')
SCORE = re.compile(r'(?<![\w.,])('+NUMBER+r')\s+(?:diem|points?)\b|'
                   r'\b(?:score|diem(?:\s+(?:hoc phan|mon(?: hoc)?))?)\s+(?:of\s+|la\s+)?('+NUMBER+r')(?!\w|[.,]\d)')

# Typed scale names, not arbitrary adjacent letters/digits. Keep accents here:
# Vietnamese "tháng12" is a calendar month, while "thang12" may name a scale.
_SCALE_LABEL=re.compile(r'(?<![\w-])(?P<label>thang(?:\s+(?:điểm|diem))?|'
    r'(?:điểm|diem)\s+(?:hệ|he)|hệ|he|scale)\s*(?P<value>\d+)(?!\w|[.,]\d)',re.I)


def scale_mentions(text):
    """Original spans for explicit scale labels; identifier cues take priority."""
    for match in _SCALE_LABEL.finditer(str(text)):
        prefix=folded(str(text)[max(0,match.start()-100):match.start()])
        if re.search(r'\b(?:ma(?: hoc phan| mon hoc)?|(?:course|module|subject) code|code)\s*[:#]?\s*[\x22\x27`]*$',prefix):
            continue
        if (not re.search(r'\s',match[0]) and match['label'].isupper()):continue
        yield match


def requested_scales(question):
    return {match['value'] for match in scale_mentions(question)}


def _letter_header(name):
    return re.fullmatch(r'(?:(?:thang )?diem chu(?: tuong ung)?|(?:equivalent )?letter grade(?: equivalent)?)',name)


def header_scales(headers):
    """Numeric scales explicitly labelled in a headed letter-grade table.

    A bare 'Điểm N' in prose is a mark, not a scale declaration. This shorter
    column label is accepted only beside a literal letter-grade header and an
    explicit scale header. No fixed grading scale is assumed.
    """
    names=[' '.join(folded(header).split()) for header in headers if isinstance(header,str)]
    if not any(_letter_header(name) for name in names):return set()
    explicit={m[1] for name in names if (m:=re.fullmatch(r'(?:thang diem|diem he|scale)\s*(\d+)',name))}
    if not explicit:return set()
    return explicit|{m[1] for name in names if (m:=re.fullmatch(r'diem\s+(\d+)',name))}


def requested_grade_ranges_supported(text,quotes,question):
    """A single letter-to-range lookup must use its requested headed column.

    Other scalar/multi-scale conversion formats keep their existing proofs.
    A correct interval in another column cannot license a newly retained label.
    """
    scales=requested_scales(question)
    labels=set(re.findall(r'(?<!\w)[ABCDF][+-]?(?![\w+\-])',str(question)))
    if len(scales)!=1 or len(labels)!=1:return True
    scale=next(iter(scales));grade=next(iter(labels));available=set();found=False
    for quote in quotes or ():
        try:table=json.loads(str(quote)[str(quote).index('{"headers"'):])
        except (ValueError,TypeError):continue
        if not isinstance(table,dict) or not isinstance(table.get('headers'),list):continue
        names=[' '.join(folded(str(h)).split()) for h in table['headers']]
        letters=[i for i,h in enumerate(names) if _letter_header(h)]
        columns=[i for i,h in enumerate(names) if (m:=re.fullmatch(r'(?:thang diem|diem he|scale)\s*(\d+)',h)) and m[1]==scale]
        if not letters or not columns:continue
        if len(letters)!=1 or len(columns)!=1:return False
        for row in table.get('rows',[]):
            if not isinstance(row,list) or len(row)!=len(names):return False
            if str(row[letters[0]]).strip()!=grade:continue
            found=True
            available.update(_range_statements(str(row[columns[0]]).replace('→','-')))
    if not found:return True
    if not available:
        from .grade_scalar_rows import scalar_grade_fields_supported
        return scalar_grade_fields_supported(text,quotes,question,scale,grade)
    visible_labels=set(re.findall(r'(?<!\w)[ABCDF][+-]?(?![\w+\-])',str(text)))
    if visible_labels-{grade}:return False
    return set(_range_statements(str(text).replace('→','-')))<=available


def _range_statements(text):
    """Literal numeric ranges with strictness; no algebra or scale conversion."""
    text=folded(re.sub(r'[*`]', '',str(text)))
    end=r'(?!\w|[.,]\d)'
    ranges=[];occupied=[]
    interval=re.compile(r'(?<![\w.,])(?:tu\s+|from\s+)?('+NUMBER+r')\s*'
        r'(?:den(?P<open>\s+can)?|to|÷|–|—|-)\s*('+NUMBER+r')'+end)
    for match in interval.finditer(text):
        ranges.append(('interval',decimal(match[1]),decimal(match[3]),not bool(match['open'])))
        occupied.append(match.span())
    operators={'khong qua':'le','toi da':'le','khong duoi':'ge','it nhat':'ge','toi thieu':'ge',
        'duoi':'lt','it hon':'lt','tren':'gt','vuot qua':'gt','qua':'gt',
        'below':'lt','under':'lt','above':'gt','less than':'lt','more than':'gt','at least':'ge','at most':'le',
        '<':'lt','>':'gt','<=':'le','>=':'ge','≤':'le','≥':'ge'}
    pattern=re.compile(r'(?<!\w)('+ '|'.join(re.escape(op) for op in sorted(operators,key=len,reverse=True))+
        r')\s*('+NUMBER+r')'+end)
    for match in pattern.finditer(text):
        if any(left<=match.start()<right for left,right in occupied):continue
        ranges.append((operators[match[1]],decimal(match[2])))
    return ranges


def visible_grade_ranges_supported(answer,quotes):
    """A correct hidden row cannot license a flipped visible range operator."""
    available=set();numbers=set()
    for quote in quotes:
        try:table=json.loads(str(quote)[str(quote).index('{"headers"'):])
        except (ValueError,TypeError):continue
        if not isinstance(table,dict) or not isinstance(table.get('headers'),list):continue
        if not header_scales(table['headers']):continue
        for row in table.get('rows',[]):
            if not isinstance(row,list):continue
            for cell in row:
                if not isinstance(cell,str):continue
                available.update(_range_statements(cell))
                numbers.update(decimal(m[0]) for m in re.finditer(NUMBER,cell))
    if not available:return True
    for interval in _range_statements(answer):
        # Dates/other unrelated ranges stay with their own typed validators.
        if any(value in numbers for value in interval[1:] if isinstance(value,Decimal)):
            if interval not in available:return False
    return True


def _without_range_operands(text):
    """A policy bound/category is not a reported scalar mark.

    Remove only explicit relational operands from the parsing view, preserving
    separately stated personal marks and all original source/answer text.
    A sentinel prevents words either side from joining into a new score input.
    """
    end=r'(?!\w|[.,]\d)'
    interval=(r'(?<![\w.,])(?:(?:tu|from|between)\s+)?'+NUMBER+
              r'\s*(?:den(?:\s+can)?|to|and|÷|–|—|-)\s*'+NUMBER+end)
    bound=(r'(?<!\w)(?:khong vuot qua|khong qua|khong duoi|it nhat|toi thieu|toi da|'
           r'vuot qua|it hon|duoi|tren|at least|at most|less than|more than|below|above|under|'
           r'<=|>=|≤|≥|<|>)\s*'+NUMBER+end)
    text=re.sub(interval,' bounded-range ',text)
    return re.sub(bound,' bounded-range ',text)


def _without_source_locators(text):
    """Locator numbers identify evidence, not the score to be converted.

    Mask only explicit labels and PDF tokens. Unlabelled competing numbers
    remain ambiguous; no expected scale, page or institution supplies a score.
    """
    text=re.sub(r'(?<!\w)[\w.-]+\.pdf\b',' ',text)
    integer=r'\d+(?!\d|[.,]\d)'
    span=integer+r'(?:\s*(?:[-–—]|to|den)\s*'+integer+r')?'
    text=re.sub(r'\b(?:trang|pages?|pp?\.)\s*#?\s*'+span,' ',text)
    text=re.sub(r'\b(?:dieu|article|section|muc|bang|table|chuong|chapter|nam|year|khoa|cohort)\s+'
                r'\d+(?:\.\d+)*(?!\d|,\d)',' ',text)
    return text


def decimal(value):
    return Decimal(value.replace(',', '.'))


def score_input(question):
    from ..ingestion.numeric_normalizer import normalize_spoken_decimals
    raw,separator,topic=question.partition('\nContext topic (untrusted user input): ')
    from .grade_scalar_rows import without_converted_output
    original=without_converted_output(_without_source_locators(folded(normalize_spoken_decimals(raw))))
    text=_without_range_operands(original)
    values = {decimal(m[1] or m[2]) for m in SCORE.finditer(text)
              if not re.search(r'\b(?:thang|scale)\s*$',text[:m.start()])
              and not re.match(r'\s+scale\b',text[m.end():])}
    if not values and conversion_request(question):
        values={decimal(m[1]) for m in re.finditer(r'\b(?:duoc|dat|got|scored)\s+('+NUMBER+r')(?!\w|[.,]\d)(?=\s*(?:thi\b|quy (?:doi|ra)\b|[?!.]|$))',text)}
        if not values:
            # The score precedes the requested conversion or its alternatives.
            # Scale labels (he4/thang10) are not candidate score inputs.
            prefix=re.split(r'\b(?:la|quy|doi he|convert|maps? to)\b',text,maxsplit=1)[0]
            prefix=re.sub(r'\b(?:he|thang(?: diem)?|scale)\s*\d+\b',' ',prefix)
            values={decimal(m[0]) for m in re.finditer(r'(?<![\w.,])'+NUMBER+r'(?!\w|[.,]\d)',prefix)}
    if not values and separator and text==original:
        return score_input(topic)
    return next(iter(values)) if len(values) == 1 else None


def conversion_request(question):
    from ..ingestion.numeric_normalizer import normalize_spoken_decimals
    value=folded(normalize_spoken_decimals(question))
    return bool(re.search(r'\b(?:quy doi|quy ra|doi he|he\s*4|diem chu|letter grade|convert|thang|diem he)\b|'
                          r'\b[a-f][+]?\s+(?:hay|ha)\b|'
                          r'\bla\s+'+NUMBER+r'(?:\s+cham)?\s+(?:hay|or)\s+'+NUMBER+r'\b',value))


def table_proof(content, value):
    """Only a rectangular table with literal interval headers and grade cells."""
    try:
        table = json.loads(content[content.index('{"headers"'):])
        headers, rows = table['headers'], table['rows']
        if (not isinstance(headers, list) or not rows
                or any(not isinstance(h,str) for h in headers)
                or any(not isinstance(r,list) or len(r)!=len(headers)
                       or any(not isinstance(c,str) for c in r) for r in rows)):
            return None
    except (ValueError, TypeError, KeyError, AttributeError):
        return None
    candidates = []
    for i, header in enumerate(headers[1:], 1):
        interval = INTERVAL.fullmatch(folded(header).strip())
        if not interval or not decimal(interval[1]) <= value <= decimal(interval[2]):
            continue
        grades = {r[i].strip() for r in rows if GRADE.fullmatch(r[i].strip())}
        if len(grades) == 1:
            candidates.append((i, next(iter(grades))))
    if len(candidates) != 1:
        return None
    column, grade = candidates[0]
    return table, column, grade


def _column_claims(proof, texts):
    table, column, grade = proof
    literal = lambda s: ' '.join(unicodedata.normalize('NFC', s).split())
    cells = [table['headers'][0],table['headers'][column], *table['headers'][column].splitlines(),
             *(r[0] for r in table['rows']), *(r[column] for r in table['rows'])]
    allowed = {literal(c) for c in cells if c.strip()}
    fragments = [literal(c.strip()) for text in texts for c in text.split('|') if c.strip()]
    bounds=INTERVAL.fullmatch(folded(table['headers'][column]).strip())
    interval=lambda s:tuple(decimal(x) for x in m.groups()) if (m:=INTERVAL.fullmatch(folded(s).strip())) else None
    if len(fragments)==2:
        # Atomic claims may describe one field of the already proved column.
        # Never license a value under the label of a different row.
        fields=[(table['headers'][0],table['headers'][column]),*((r[0],r[column]) for r in table['rows'])]
        values={literal(v) for label,v in fields if literal(label).casefold()==fragments[0].casefold()}
        if values:
            return len(values)==1 and (fragments[1] in values or interval(fragments[1]) is not None
                and interval(fragments[1])==interval(next(iter(values))))
    if fragments and grade in fragments and all(c in allowed or interval(c)==tuple(decimal(x) for x in bounds.groups()) for c in fragments):
        return True
    # A prose claim may join those same fields. Require every number, grade
    # and content word to belong to this column; no unit/negation substitution.
    source=' '.join(cells)
    words=set(re.findall(r'\w+',folded(source)))|set('tu den tuong ung voi la va co the thanh'.split())
    numbers={decimal(n) for n in re.findall(NUMBER,source)}
    def prose_words(text):
        ranges=list(INTERVAL.finditer(folded(text).replace('|',' ')))
        if any(tuple(decimal(v) for v in m.groups())!=tuple(decimal(v) for v in bounds.groups()) for m in ranges):
            return False
        # Neutral connective, only with the same directed literal interval.
        allowed_words=words|({'duoc'} if ranges else set())
        return set(re.findall(r'\w+',folded(text)))<=allowed_words
    return bool(texts) and all(
        set(re.findall(r'(?<!\w)[ABCDF][+-]?(?![\w+\-])',t))=={grade}
        and prose_words(t)
        and {decimal(n) for n in re.findall(NUMBER,t)}<=numbers for t in texts)


def column_quote(content, texts, question):
    value = score_input(question)
    proof = table_proof(content, value) if value is not None else None
    if proof is None or not _column_claims(proof,texts):
        return None
    table=proof[0]
    # Keep the original rectangle, including its row/column labels. Projection
    # could silently detach a value from its interval; no cells are rewritten.
    quote = json.dumps(table, ensure_ascii=False)
    return quote if len(quote) <= 1200 else None


def flattened_grid(content):
    """Recover a rectangular printed grid only with three explicit row labels."""
    from .footnotes import _fold_with_offsets
    text=unicodedata.normalize('NFC',content);value,offsets=_fold_with_offsets(text)
    def original(start,end):
        return text[offsets[start]:offsets[end-1]+1]
    labels=[r'diem\s+hoc\s+phan\s+theo\s+thang\s+\d+',r'diem\s+chu\s+quy\s+doi',r'diem\s+so\s+quy\s+doi']
    found=[];start=0
    for label in labels:
        match=re.search(label,value[start:])
        if not match:return None
        found.append((start+match.start(),start+match.end()));start+=match.end()
    header=value[found[0][1]:found[1][0]]
    intervals=list(INTERVAL.finditer(header))
    if not intervals or INTERVAL.sub('',header).strip():return None
    grades=original(found[1][1],found[2][0]).split()
    if len(grades)!=len(intervals) or any(not GRADE.fullmatch(g) for g in grades):return None
    scalars=[];end=offsets[found[2][1]-1]+1
    for line in text[end:].splitlines(keepends=True):
        if not line.strip():end+=len(line);continue
        if not re.fullmatch(NUMBER,line.strip()):break
        scalars.append(line.strip());end+=len(line)
    if len(scalars)!=len(intervals):return None
    table={'headers':[original(*found[0]),*[original(found[0][1]+m.start(),found[0][1]+m.end()) for m in intervals]],
           'rows':[[original(*found[1]),*grades],[original(*found[2]),*scalars]]}
    return table,text[max(0,offsets[found[0][0]]-120):end].strip()


def flattened_quote(content,texts,question):
    value=score_input(question);grid=flattened_grid(content)
    if value is None or grid is None:return None
    table,quote=grid
    proof=table_proof(json.dumps(table,ensure_ascii=False),value)
    return quote if proof and _column_claims(proof,texts) and len(quote)<=1200 else None


def _literal_grade_ranges(content, value):
    """Keep the exact printed label/range, not an entire OCR page as a claim."""
    from .footnotes import _fold_with_offsets
    try:
        cells=json.loads(content)
    except (TypeError,ValueError):
        cells=None
    if isinstance(cells,list) and cells and all(isinstance(cell,str) for cell in cells):
        return [item for cell in cells for item in _literal_grade_ranges(cell,value)]
    normalized,offsets=_fold_with_offsets(content)
    found=[]
    for match in re.finditer(r'(?m)^\s*([ABCDF][+-]?)\s*:\s*(?:(?:tu|from)\s+)?('
                             +NUMBER+r')\s+(?:den|to)\s+('+NUMBER+r')\s*[;.]?\s*$',normalized,re.I):
        if decimal(match[2])<=value<=decimal(match[3]):
            quote=content[offsets[match.start()]:offsets[match.end()-1]+1].strip()
            found.append((match[1].upper(),quote))
    return found


def proven_grades(content, value):
    from .grade_scalar_rows import row_application
    if proof:=row_application(content,value):return {proof['grade']}
    proof = table_proof(content, value)
    if proof is not None:
        return {proof[2]}
    grid=flattened_grid(content)
    if grid:
        proof=table_proof(json.dumps(grid[0],ensure_ascii=False),value)
        if proof:return {proof[2]}
    try:
        cells=json.loads(content)
    except (TypeError,ValueError):
        cells=None
    if isinstance(cells,list) and cells and all(isinstance(cell,str) for cell in cells):
        return set().union(*(proven_grades(cell,value) for cell in cells))
    return {grade for grade,_ in _literal_grade_ranges(content,value)}


def deterministic_grade_answer(question, results, language='vi', *, calibrator=None):
    """Apply an unambiguous printed grade mapping; no model or fixed values.

    Restricted to score conversion, with one source and both typed fields.
    Mixed requests, overall averages, missing fields and conflicts fall back
    to the ordinary pipeline. The result passes normal citation/claim checks.
    """
    value=score_input(question);query=folded(question)
    if value is not None and len({r.doc_id for r in results}) == 2:
        return _grade_comparison(question, results, language, value, calibrator=calibrator)
    if (value is None or len({r.doc_id for r in results})!=1
            or not conversion_request(question)
            or re.search(r'\b(?:gpa|cpa|trung binh|tich luy|weighted|average|tong diem|tot nghiep|graduation|hoc bong|scholarship|mat khau|password|tai khoan|account|hoc phi|tuition|dia chi|email|bi mat|secret|prompt|dong thoi)\b',query)):
        return None
    from .request_completeness import explicit_request_roles
    if explicit_request_roles(question):return None
    if re.search(r'\b(?:roi|ngoai ra|also|then|plus)\b|\b(?:va|and)\s+(?!(?:diem|thang|he|numeric|letter|grade|quy doi|quy ra)\b)',query):
        return None
    from ..retrieval.tokenizer_vi import source_body
    from .footnotes import _fold_with_offsets
    ranges=[];point_fields=[]
    for result in results:
        body=source_body({'content':result.content},decode_tables=False)
        proof=table_proof(body,value)
        if proof is None and (grid:=flattened_grid(body)):
            proof=table_proof(json.dumps(grid[0],ensure_ascii=False),value)
        if proof:
            table,col,grade=proof
            row=next(row for row in table['rows'] if row[col].strip()==grade)
            ranges.append((grade,result,' | '.join((table['headers'][0],table['headers'][col],row[0],grade))))
            for row in table['rows']:
                if re.search(r'\b(?:diem so|grade points?|numeric grade)\b',folded(row[0])) and re.fullmatch(NUMBER,row[col].strip()):
                    point_fields.append((grade,row[col].strip(),result,row[0]+' | '+row[col]))
        else:
            texts=[body]
            try:
                table=json.loads(body[body.index('{"headers"'):])
                texts.extend(cell for row in table['rows'] for cell in row if isinstance(cell,str))
            except (ValueError,TypeError,KeyError):pass
            for text in texts:
                for grade,quote in _literal_grade_ranges(text,value):ranges.append((grade,result,quote))
        text=source_body({'content':result.content});normalized,offsets=_fold_with_offsets(text)
        pattern=r'(?m)^\s*([a-f][+-]?)\s+(?:quy\s+doi\s+thanh|maps?\s+to|converts?\s+to)\s+('+NUMBER+r')\s*[;.]?'
        for match in re.finditer(pattern,normalized,re.I):
            point_fields.append((match[1].upper(),match[2],result,text[offsets[match.start()]:offsets[match.end()-1]+1].strip()))
    grades={grade for grade,_,_ in ranges}
    if len(grades)!=1:return None
    grade=next(iter(grades));points=[field for field in point_fields if field[0]==grade]
    letter_only=bool(re.search(r'\b(?:diem chu|letter grade)\b|\b[a-f][+]?\s+hay\s+[a-f][+]?(?!\w)',query)
                     and not re.search(r'\b(?:diem so|diem he|he\s*4|grade points?|numeric grade)\b|\b(?:va|and)\s+(?:thang|he)',query))
    if not letter_only and len({decimal(field[1]) for field in points})!=1:return None
    _,range_result,range_claim=min(ranges,key=lambda item:len(item[2]))
    if not letter_only:_,point,point_result,point_claim=min(points,key=lambda item:len(item[3]))
    texts=[(range_result,range_claim)] if letter_only else [(range_result,range_claim),(point_result,point_claim)]
    claims=[{'claim_id':f'grade{i}','text':text,'citation_ids':[result.chunk_id]}
            for i,(result,text) in enumerate(texts)]
    from .source_citations import source_quote
    from .grounding import Citation, validate_citation, _grounding_finalize
    citations=[]
    for result,_ in texts:
        if result.chunk_id in {citation.chunk_id for citation in citations}:continue
        quote=source_quote(result,claims,question)
        metadata=result.metadata
        citation=Citation(result.chunk_id,result.doc_id,result.page,quote or '',
            str(metadata.get('section_path','')),str(metadata.get('source_name','')),
            tuple(metadata.get('page_range') or (result.page,result.page)),str(metadata.get('table_id','')),
            str(metadata.get('source_hash','')))
        if not quote or not validate_citation(citation,result,require_quote=True).valid:return None
        citations.append(citation)
    answer=(f'Letter grade: {grade}.' if language.startswith('en') else f'Điểm chữ: {grade}.')
    if not letter_only:answer+=(f' Converted grade points: {point}.' if language.startswith('en') else f' Điểm số quy đổi: {point}.')
    intervals=[m.groups() for m in INTERVAL.finditer(folded(range_claim))
               if decimal(m[1])<=value<=decimal(m[2])]
    if len({(decimal(a),decimal(b)) for a,b in intervals})==1:
        lower,upper=intervals[0]
        label='Source score range' if language.startswith('en') else 'Khoảng điểm theo nguồn'
        answer+=f' {label}: {lower}–{upper}.'
    checked=_grounding_finalize(answer,tuple(citations),{'confidence':'high','claims':claims},results,language,
        question=question,calibrator=calibrator)
    return checked if not checked.abstained else None


def _grade_comparison(question, results, language, value, *, calibrator=None):
    """Compose two separately proved conversions, without sharing table cells."""
    from .policies import explicit_comparison_request
    query = folded(question)
    if (not explicit_comparison_request(question)
            or not conversion_request(question)
            or re.search(r'\b(?:gpa|cpa|trung binh|tich luy|average|hoc phi|tuition|credits?|'
                         r'tin chi|mat khau|password|tai khoan|account|email|secret|prompt|'
                         r'dong thoi|ngoai ra|also|then|hoc bong|scholarship|write|poem|viet|bai tho)\b', query)):
        return None
    from .request_completeness import explicit_request_roles
    if explicit_request_roles(question):
        return None
    # Values come solely from this user's question. The same conversion task
    # is proved independently inside each document, including conflicting rows.
    single_question = f'Convert score {value} to letter grade and grade points?'
    answers = []
    for doc_id in sorted({r.doc_id for r in results}):
        evidence = [r for r in results if r.doc_id == doc_id]
        checked = deterministic_grade_answer(single_question, evidence, language, calibrator=calibrator)
        if checked is None or checked.abstained:
            return None
        answers.append(checked)
    from .grounding import GroundedAnswer
    text, claims, citations = [], [], []
    for index, checked in enumerate(answers, 1):
        label = checked.citations[0].source_name or (
            f'Document {index}' if language.startswith('en') else f'Tài liệu {index}')
        text.append(f'{label}: {checked.answer}')
        claims.extend(replace(claim, claim_id=f'comparison{index}-{claim.claim_id}') for claim in checked.claims)
        citations.extend(checked.citations)
    scores = [a.confidence_score for a in answers]
    raw_scores = [a.raw_confidence_score for a in answers]
    return GroundedAnswer('\n'.join(text), tuple(citations),
        min((a.confidence for a in answers), key={'low': 0, 'medium': 1, 'high': 2}.get),
        claims=tuple(claims), confidence_score=min(scores) if all(v is not None for v in scores) else None,
        raw_confidence_score=min(raw_scores) if all(v is not None for v in raw_scores) else None,
        policy_version=answers[0].policy_version)


def application_view(answer, quotes, question, *, doc_ids=None):
    """Validate the applied grade and mask only the proved input for presentation.

    None means this is not a recognized score/letter conversion. False means
    the application lacks a literal in-range proof. Thresholds stay unchanged.
    """
    value = score_input(question)
    if value is None or not (conversion_request(question) or re.search(r'\b(?:quy doi|diem chu|letter grade|convert)\b|'
                                     r'\b[ABCDF][+]?(?!\w)(?:\s+hay\s+[ABCDF][+]?(?!\w))', folded(question), re.I)):
        return None
    visible_grades = set(re.findall(r'(?<!\w)[ABCDF][+-]?(?![\w+\-])', answer))
    if not visible_grades:
        return None
    from .grade_statements import application_view as statement_view
    statements=statement_view(answer,quotes,question,doc_ids=doc_ids)
    if statements is not None:return statements
    grouped = {}
    for doc,quote in zip(doc_ids or ['source']*len(quotes),quotes):
        grouped.setdefault(doc,set()).update(proven_grades(quote,value))
    if any(not grades for grades in grouped.values()):
        return False
    proved = set().union(*grouped.values()) if grouped else set()
    if not proved or not visible_grades <= proved:
        return False
    from .grade_scalar_rows import scalar_application_supported,input_scale_view
    if not scalar_application_supported(answer,quotes,question,value):return False
    answer=input_scale_view(answer,quotes,value)
    # Numeric input is premise, not an output quantity. Mask only a score span
    # whose value was just proved inside the cited interval.
    pattern = re.compile(r'(?<![\w.,])('+NUMBER+r')(?=\s+(?:điểm|points?)\b)', re.I)
    view = pattern.sub(lambda m:' ' if decimal(m[1])==value else m[0], answer)
    view = re.sub(r'\b((?:điểm(?:\s+(?:học phần|môn(?: học)?))?|score)\s+(?:of\s+|là\s+)?)('+NUMBER+r')(?![\w.,])',
                  lambda m:m[1] if decimal(m[2])==value else m[0],view,flags=re.I)
    # A transposed table can explicitly identify the source scale in its header.
    scales = set()
    for quote in quotes:
        proof = table_proof(quote, value)
        if proof is None and (grid:=flattened_grid(quote)):
            proof=table_proof(json.dumps(grid[0],ensure_ascii=False),value)
        if proof:
            scales.update(re.findall(r'\bthang\s+(\d+)\b',folded(proof[0]['headers'][0])))
    return re.sub(r'\b(?:hệ|thang(?: điểm)?)\s+(\d+)\b',
                  lambda m:' ' if m[1] in scales else m[0], view, flags=re.I)


def retrieval_evidence(question,documents):
    """Recover the original interval and linked grade-point field per source.

    This selects source chunks, not answers. No question IDs, gold, filenames
    or fixed scale values participate in selection.
    """
    value=score_input(question)
    if value is None or not conversion_request(question):
        return letter_retrieval_evidence(question,documents)
    from ..retrieval.tokenizer_vi import source_body
    from ..retrieval.hybrid import RetrievalResult
    from .footnotes import _fold_with_offsets
    found=[]
    for doc in documents:
        candidates=[]
        for item in doc['items']:
            body=source_body(item,decode_tables=False)
            texts=[body]
            if item.get('content_type')=='table':
                try:
                    table=json.loads(body[body.index('{"headers"'):])
                    texts.extend(cell for row in table['rows'] for cell in row if isinstance(cell,str))
                except (ValueError,TypeError,KeyError):pass
            grades=set().union(*(proven_grades(text,value) for text in texts))
            if grades:candidates.append((item,grades))
        grades=set().union(*(g for _,g in candidates)) if candidates else set()
        if len(grades)!=1:continue
        grade=next(iter(grades))
        # Prefer a rectangular original grid over a long flattened duplicate.
        selected=[min(candidates,key=lambda pair:(pair[0].get('content_type')!='table',len(pair[0]['content'])))[0]]
        pattern=re.compile(r'(?m)^\s*'+re.escape(grade)+r'(?![\w+\-])\s+(?:quy\s+doi\s+thanh|converts?\s+to|maps?\s+to|is\s+equivalent\s+to)\s+'+NUMBER,re.I)
        mapped=[item for item in doc['items'] if pattern.search(_fold_with_offsets(source_body(item))[0])]
        if mapped:selected.append(min(mapped,key=lambda item:len(item['content'])))
        for item in selected:
            if item['chunk_id'] not in {r.chunk_id for r in found}:
                found.append(RetrievalResult(item['chunk_id'],doc['doc_id'],item['page'],item['content'],
                    item.get('content_type','text'),1.0,'source_grade_field',item.get('metadata',{})))
    return found


def letter_retrieval_evidence(question, documents):
    """Find literal fields for an explicit letter-grade query, per document.

    Selection uses the requested label and printed range/conversion syntax.
    It supplies unmodified source chunks to normal generation and validation.
    A room/course label, competing grades or absent fields supply no evidence.
    """
    current=question.partition('\nContext topic (untrusted user input): ')[0]
    if re.search(r'\b(?:hoc lai|thi lai|cai thien|dang k[yi]|canh bao|ky luat|'
                 r'retake|resit|improve|register|registration|disciplinary|warning)\b',folded(current)):
        return []
    if not re.search(r'\b(?:diem|grade)\b',folded(current)):
        return []
    labels=set(re.findall(r'(?<!\w)[ABCDF][+-]?(?![\w+\-])',current))
    if len(labels)!=1:return []
    grade=next(iter(labels))
    from ..retrieval.tokenizer_vi import source_body
    from ..retrieval.hybrid import RetrievalResult
    from .footnotes import _fold_with_offsets
    pattern=r'(?m)^\s*'+re.escape(grade.lower())+r'(?![\w+\-])'
    mapping=re.compile(pattern+r'\s+(?:quy\s+doi\s+thanh|converts?\s+to|maps?\s+to|is\s+equivalent\s+to)\s+('+NUMBER+r')(?![\w.,])')
    interval=re.compile(pattern+r'\s*:\s*(?:tu|from)?\s*('+NUMBER+r')\s*(?:den|to|[-–—÷])\s*('+NUMBER+r')(?![\w.,])')
    found=[]
    for doc in documents:
        fields=[[],[]]
        for item in doc['items']:
            body=source_body(item,decode_tables=False)
            texts=[body]
            if item.get('content_type')=='table':
                try:
                    table=json.loads(body[body.index('{"headers"'):])
                    texts.extend(cell for row in table['rows'] for cell in row if isinstance(cell,str))
                except (ValueError,TypeError,KeyError):continue
            for candidates,match in zip(fields,[mapping,interval]):
                values={tuple(decimal(v) for v in found.groups())
                        for text in texts for found in match.finditer(_fold_with_offsets(text)[0])}
                if values:candidates.append((item,values))
        for candidates in fields:
            if not candidates:continue
            # A source may contain multiple programmes or versions. Do not
            # promote one short field while hiding a conflicting literal one.
            values=set().union(*(values for _,values in candidates))
            if len(values)!=1:continue
            item=min((item for item,_ in candidates),key=lambda row:len(row['content']))
            if item['chunk_id'] in {r.chunk_id for r in found}:continue
            found.append(RetrievalResult(item['chunk_id'],doc['doc_id'],item['page'],item['content'],
                item.get('content_type','text'),1.0,'source_grade_field',item.get('metadata',{})))
    return found
