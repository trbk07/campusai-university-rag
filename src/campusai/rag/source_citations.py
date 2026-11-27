"""Resolve model-selected source IDs to original evidence, never model coordinates."""
import json
import re
import unicodedata
from decimal import Decimal
from .policies import sanitize_evidence_text
from .source_windows import verbatim_window
from ..retrieval.tokenizer_vi import normalized_tokens, source_body
from .course_credits import COURSE_CODE, course_code_key, folded

_TABLE_IDENTIFIER = re.compile(r'(?<![A-Za-z0-9])[A-Za-z]{1,6}\d{1,12}[A-Za-z]?(?![A-Za-z0-9])')
_LIST_ITEM_MARKER = re.compile(r'\s{0,40}(?:[a-zđ]\)|\d{1,2}[.)])\s+', re.I)
_LIST_EXCEPTION_OPENING = re.compile(
    r'(?:trường hợp đặc biệt|truong hop đac biet|truong hop dac biet|'
    r'ngoại lệ|ngoai le|special cases?|exception(?:al)?(?: cases?)?)\b', re.I)


def _wrapped_line(previous, following, *, min_following=10):
    return (len(previous) >= 25 and len(following) >= min_following and following[0].islower()
            and previous.rstrip()[-1] not in '.;:?!'
            and not re.match(r'^[^:]{1,45}:', following))


def wrapped_prose(rows, *, min_following=10):
    """Some PDF extractors encode wrapped prose as a one-column table."""
    return (len(rows) > 1 and all(isinstance(r,list) and len(r)==1 and isinstance(r[0],str) for r in rows)
            and any(_wrapped_line(a[0],b[0],min_following=min_following) for a,b in zip(rows,rows[1:])))


def attached_exception_end(source, start, action):
    """Keep an immediately following exception about the same explicit action."""
    paragraph_break=bool(re.search(r'\n\s*\n\s*$',action))
    tail=source[start:]
    stop=re.search(r'[.!?;](?:\s+|$)',tail)
    if stop is None:return start
    exception=tail[:stop.end()]
    if len(exception)>600:
        return start
    list_item=re.match(r'\s{0,40}(?:[a-zđ]\)|\d{1,2}[.)])\s+',exception,re.I)
    explicit_sibling_exception=bool(list_item and _LIST_EXCEPTION_OPENING.match(
        exception[list_item.end():]))
    if not explicit_sibling_exception and not re.match(
            r'\s*(?:khong ap dung|ngoai tru|this (?:rule |condition )?does not apply|except)\b',folded(exception)):
        following=tail[stop.end():]
        next_item=_LIST_ITEM_MARKER.match(following)
        if not next_item:
            return start
        body=following[next_item.end():]
        if not _LIST_EXCEPTION_OPENING.match(body):
            return start
        item_end=re.search(r'[;!?]|\.(?:\s+|$)',body)
        end=next_item.end()+(item_end.end() if item_end else min(len(body),600))
        if end-next_item.start()>600:
            return start
        return start+stop.end()+end
    if explicit_sibling_exception:
        return start+stop.end()
    if paragraph_break:
        return start
    shared=set(normalized_tokens(action))&set(normalized_tokens(exception))
    return start+stop.end() if len(shared)>=3 else start


def sparse_prose_text(table, selected):
    """Read a contiguous prose run in one unheaded, otherwise empty column.

    Preserve genuine table relationships: populated neighbour cells, named
    column headers, disjoint rows and ambiguous repetitions cannot be prose.
    """
    headers,rows=table.get('headers',[]),table.get('rows',[])
    if (not isinstance(headers,list) or len(headers)<2 or any(not isinstance(h,str) for h in headers)
            or not isinstance(rows,list) or not selected
            or any(not isinstance(row,list) or len(row)!=len(headers) or any(not isinstance(c,str) for c in row)
                   for row in selected)):return None
    columns={i for row in selected for i,cell in enumerate(row) if cell.strip()}
    if len(columns)!=1:return None
    column=next(iter(columns))
    if headers[column].strip() or not wrapped_prose([[row[column]] for row in selected],min_following=2):return None
    if sum(rows[i:i+len(selected)]==selected for i in range(len(rows)-len(selected)+1))!=1:return None
    return '\n'.join(row[column] for row in selected)


def sparse_prose_quote(table, texts):
    """Locate literal sparse-column claims, or fail closed on partial prose.

    Lexical overlap only recognizes that a claim targets prose. It never
    proves the claim; complete literal matching and original rows do that.
    """
    headers,rows=table.get('headers',[]),table.get('rows',[])
    if len(headers)<2 or not texts:return False,None
    compact=lambda value:' '.join(unicodedata.normalize('NFC',value).casefold().split())
    candidates=[];applicable=False
    for column,header in enumerate(headers):
        if header.strip():continue
        runs=[];run=[]
        for index,row in enumerate(rows):
            if (isinstance(row,list) and len(row)==len(headers) and all(isinstance(c,str) for c in row)
                    and row[column].strip() and all(not c.strip() for i,c in enumerate(row) if i!=column)):
                run.append(index)
            else:
                if run:runs.append(run)
                run=[]
        if run:runs.append(run)
        for run in runs:
            pieces=[compact(rows[i][column]) for i in run];joined=' '.join(pieces);bounds=[];offset=0
            if wrapped_prose([[rows[i][column]] for i in run],min_following=2):
                available=set(normalized_tokens(joined))
                for text in texts:
                    terms=set(normalized_tokens(text))
                    if len(terms)>=4 and len(terms&available)/len(terms)>=.7:applicable=True
            for piece in pieces:
                bounds.append((offset,offset+len(piece)));offset+=len(piece)+1
            spans=[]
            for text in texts:
                matches=list(re.finditer(re.escape(compact(text)),joined))
                if len(matches)!=1:break
                spans.append(matches[0].span())
            if len(spans)!=len(texts):continue
            begin=min(start for start,end in spans);end=max(end for start,end in spans)
            selected=[rows[run[i]] for i,(left,right) in enumerate(bounds) if right>begin and left<end]
            if sparse_prose_text(table,selected) is not None:
                quote=json.dumps({'headers':headers,'rows':selected},ensure_ascii=False)
                if len(quote)<=1200:candidates.append(quote)
    return applicable or bool(candidates),candidates[0] if len(candidates)==1 else None


def relocate_literal_page_references(payload, results):
    """Resolve a wrong page ID only through unique literal same-PDF proof.

    Called only after the complete authorized source was checked. Original
    provider captures stay unchanged. Unknown IDs, repeated text, edited claims
    and cross-document matches retain the normal verification path.
    """
    claims, citations = payload.get('claims'), payload.get('citations')
    if not isinstance(claims, list) or not isinstance(citations, list) or payload.get('abstained'):
        return payload
    by_id = {r.chunk_id: r for r in results}
    compact = lambda text: ' '.join(unicodedata.normalize('NFC', text).casefold().split())
    remap = {}
    for citation in citations:
        if not isinstance(citation, dict) or set(citation) != {'chunk_id'}:
            continue
        identity = citation['chunk_id']
        original = by_id.get(identity)
        selected = [c['text'] for c in claims if identity in c.get('citation_ids', [])]
        if original is None or original.content_type != 'text' or not selected:
            continue
        if all(compact(text) in compact(original.content) for text in selected):
            continue
        candidates = [r for r in results if r.doc_id == original.doc_id and r.content_type == 'text'
                      and all(compact(text) in compact(r.content) for text in selected)]
        if len(candidates) == 1:
            remap[identity] = candidates[0].chunk_id
    if not remap:
        return payload
    return {**payload,
        'claims': [{**c, 'citation_ids': [remap.get(i, i) for i in c.get('citation_ids', [])]} for c in claims],
        'citations': [{**c, 'chunk_id': remap.get(c.get('chunk_id'), c.get('chunk_id'))}
                      if isinstance(c, dict) else c for c in citations]}


def _claim_spans(source, text):
    """Locate a whole literal clause, with a unique diacritic-only fallback.

    This selects original text; it does not prove or rewrite the claim. Keep
    punctuation, values, operators and every word, including negation. An
    accent collision cannot choose between differently named source objects.
    """
    pattern=r'\s+'.join(re.escape(part) for part in
        ' '.join(unicodedata.normalize('NFC',text).split()).split())
    if not pattern:return []
    exact=[m.span() for m in re.finditer(pattern,source,re.I)]
    if exact:return exact
    from .footnotes import _fold_with_offsets
    view,offsets=_fold_with_offsets(source)
    needle,_=_fold_with_offsets(unicodedata.normalize('NFC',text))
    pattern=r'\s+'.join(re.escape(part) for part in needle.split())
    matches=list(re.finditer(pattern,view))
    if len(matches)!=1:return []
    m=matches[0]
    return [(offsets[m.start()],offsets[m.end()-1]+1)]


def source_quote_anchor(result, claims, quote):
    """Literal support inside a wider quote that retains governing context."""
    texts=[c['text'] for c in claims if isinstance(c,dict) and isinstance(c.get('text'),str)
        and result.chunk_id in c.get('citation_ids',[])]
    if result.content_type!='text' or not texts:return None
    matches=[_claim_spans(quote,text) for text in texts]
    if any(len(spans)!=1 for spans in matches):
        from .paraphrase_anchors import material_page_anchor
        return material_page_anchor(result,claims,quote)
    start=min(spans[0][0] for spans in matches);end=max(spans[0][1] for spans in matches)
    return quote[start:end]


def source_quote(result, claims, question=''):
    quote=_source_quote(result,claims,question)
    if quote is not None and result.content_type=='table':
        from .table_category import expand_quote
        return expand_quote(result,quote,question) or quote
    return quote


def _source_quote(result, claims, question=''):
    texts = [c['text'] for c in claims if isinstance(c, dict) and isinstance(c.get('text'), str)
             and result.chunk_id in c.get('citation_ids', [])]
    if not texts:
        return None
    body = sanitize_evidence_text(source_body({'content': result.content}, decode_tables=False))
    if result.content_type=='text':
        from .grade_ranges import flattened_quote
        converted=flattened_quote(body,texts,question)
        if converted is not None:
            return converted
    if result.content_type == 'table':
        start = body.find('{"headers"')
        try:
            table = json.loads(body[start:]) if start >= 0 else None
        except ValueError:
            table = None
        if not isinstance(table, dict) or not isinstance(table.get('rows'), list):
            return None
        rows = [row for row in table['rows'] if isinstance(row, list) and row
                and all(isinstance(cell, str) for cell in row)]
        if not rows:
            return None
        headers = table.get('headers', [])
        if not isinstance(headers, list) or any(not isinstance(header, str) for header in headers):
            return None
        from .prose_headers import quote as prose_header_quote
        applicable,quote=prose_header_quote(table,texts)
        if applicable:return quote
        from .vertical_table_projection import projection_quote as vertical_quote
        applicable,quote=vertical_quote(result,texts,question)
        if applicable:return quote
        from .grade_ranges import column_quote
        from .table_projection import projection_quote
        projected, quote = projection_quote(body, texts, question)
        if projected:
            return quote
        converted = column_quote(body, texts, question)
        if converted is not None:
            return converted
        prose,quote=sparse_prose_quote(table,texts)
        if prose:return quote
        from .year_cells import binding
        cells = [binding(text, body, question,
                         numeric_cells=result.metadata.get('numeric_cell_policy') == 'ruled-ocr-numeric-v1')
                 for text in texts]
        if any(cell is not None for cell in cells):
            if any(cell is None or not cell.supported for cell in cells):
                return None
            selected = sorted({cell.row for cell in cells})
            quote = json.dumps({'headers': headers, 'rows': [table['rows'][i] for i in selected]},
                               ensure_ascii=False)
            return quote if len(quote) <= 1200 else None
        from .semester_citations import scoped_quote
        scoped, quote = scoped_quote(result, table['rows'], headers, texts, question)
        if scoped:
            return quote
        identity_columns = [i for i, header in enumerate(headers) if isinstance(header, str)
                            and (folded(header) in {'course code', 'ma hoc phan', 'ma so hoc phan', 'ma so',
                                                   'ma hp', 'mahp', 'ma mon', 'subject code',
                                                   'ma xet tuyen', 'admission code', 'programme code',
                                                   'program code', 'discipline code'}
                                 or re.fullmatch(r'ma nganh\d*', folded(header)))]
        programme_columns = [i for i, header in enumerate(headers)
                             if folded(header) in {'chuong trinh', 'programme', 'program'}]
        degree = r'(?:cu nhan|ky su|thac si|tien si|bachelor|engineer|master|doctorate)'
        scopes = {}
        if len(programme_columns) == 1:
            column = programme_columns[0]
            start = None
            for i, row in enumerate(rows):
                cell = folded(row[column]) if column < len(row) else ''
                if cell:
                    start = i if re.fullmatch(degree, cell) else None
                if start is not None:
                    scopes[i] = (start, folded(rows[start][column]))
        def degree_request(text):
            value = folded(text)
            match = re.search(r'\b(?:chuong trinh|programme|program)\s+('+degree+r')\b', value)
            match = match or re.match(r'^('+degree+r')(?:\s*\||\s+t[oố]t nghiep|\s*$)', value)
            return match[1] if match else None
        requested_degree = degree_request(question)
        selected = set()
        for text in texts:
            terms = set(normalized_tokens(text))
            codes = {course_code_key(m[0]) for m in re.finditer(r'(?<!\w)' + COURSE_CODE + r'(?!\w)', text, re.I)}
            # Short programme identifiers such as CN2 and D01 are not course
            # codes. Resolve them through declared table identity columns so
            # lexical overlap with a neighbouring row cannot choose the quote.
            codes.update(m.group().upper() for m in _TABLE_IDENTIFIER.finditer(text))
            pools = []
            if len(headers) == 1 and all(len(row) == 1 for row in rows):
                # A one-column record may carry its identity before a colon.
                # A matching number in another named record is not evidence.
                labels = [(i, folded(row[0].split(':',1)[0])) for i,row in enumerate(rows)
                          if ':' in row[0] and 2 <= len(row[0].split(':',1)[0]) <= 80]
                requested = [(i,label) for i,label in labels
                             if re.search(r'(?<!\w)'+re.escape(label)+r'(?!\w)',folded(question))]
                if not requested:
                    requested = [(i,label) for i,label in labels
                                 if re.search(r'(?<!\w)'+re.escape(label)+r'(?!\w)',folded(text))]
                if requested:
                    pools.extend([[i] for i,_label in requested])
            for code in sorted(codes):
                matching = []
                for i, row in enumerate(rows):
                    columns = identity_columns if identity_columns else range(len(row))
                    cells = (row[column] for column in columns if column < len(row))
                    if any(code in {m.group().upper() for m in _TABLE_IDENTIFIER.finditer(cell)}
                           or course_code_key(cell.strip()) == code for cell in cells):
                        matching.append(i)
                if matching:
                    pools.append(matching)
            claim_degree = degree_request(text)
            if requested_degree and claim_degree and requested_degree != claim_degree:
                return None
            target_degree = requested_degree or claim_degree
            numbers = lambda value: {Decimal(n.replace(',', '.')) for n in
                re.findall(r'(?<!\w)\d+(?:[.,]\d+)?', value)}
            required_numbers = numbers(text)
            for pool in pools or [range(len(rows))]:
                eligible = [i for i in pool if not target_degree or not scopes
                            or (i in scopes and scopes[i][1] == target_degree)]
                if len(pools) <= 1:
                    eligible = [i for i in eligible if required_numbers <= numbers(' '.join(rows[i]))]
                if not eligible:
                    return None
                selected.add(max(eligible, key=lambda i: len(terms & set(normalized_tokens(' '.join(rows[i]))))))
        if len(headers) == 1 and wrapped_prose(rows):
            expanded = set(selected)
            for index in selected:
                left = right = index
                while left > 0 and index-left < 4 and _wrapped_line(rows[left-1][0],rows[left][0]):
                    left -= 1
                while right+1 < len(rows) and right-index < 4 and _wrapped_line(rows[right][0],rows[right+1][0]):
                    right += 1
                expanded.update(range(left,right+1))
            selected = expanded
        ordered = [row for i, row in enumerate(rows) if i in selected]
        # Bind a visible row to its physical semester scope when the PDF
        # provides one. Keep row boundaries in JSON; never paraphrase cells.
        scope = result.metadata.get('table_scope')
        markers = []
        selected_scopes = {scopes[i][0] for i in selected if i in scopes}
        if scopes and len(selected_scopes) == 1 and len(selected & scopes.keys()) == len(selected):
            start = next(iter(selected_scopes))
            # Empty programme cells inherit only the nearest original group.
            # Keep every intervening original row so the visible quotation
            # proves that scope; never replace an engineer row with a master
            # label or silently synthesize a filled-in source cell.
            scope = rows[start][programme_columns[0]]
            quote = json.dumps({'scope': scope, 'headers': headers,
                                'rows': rows[start:max(selected)+1]}, ensure_ascii=False)
        elif scope and result.metadata.get('table_scope_provenance') == 'explicit_pdf_marker':
            quote = json.dumps({'scope': str(scope), 'headers': headers, 'rows': ordered}, ensure_ascii=False)
        else:
            for index, row in enumerate(rows):
                text = ' '.join(cell for cell in row if cell.strip()).strip()
                match = re.fullmatch(r'(?i)semester\s+(\d+)', text)
                if match:
                    markers.append((index, text, match[1]))
            if markers:
                requested = re.search(r'(?i)\bsemester\s+(\d+)\b', question)
                target = min(selected)
                applicable = [item for item in markers if item[0] <= target]
                marker = next((item for item in reversed(applicable)
                               if not requested or item[2] == requested[1]), None)
                if marker and (not requested or marker[2] == requested[1]):
                    end = max(selected)
                    # A scope switch before the selected row means the exact
                    # section cannot be established from this table chunk.
                    if any(marker[0] < other[0] <= end and other[2] != marker[2]
                           for other in markers):
                        return None
                    quote = json.dumps({'scope': marker[1], 'headers': headers,
                                        'rows': rows[marker[0]:end + 1]}, ensure_ascii=False)
                else:
                    quote = json.dumps(ordered[0] if len(ordered) == 1 else ordered, ensure_ascii=False)
            else:
                quote = json.dumps(ordered[0] if len(ordered) == 1 else ordered, ensure_ascii=False)
        # Grade mappings need their original column labels as well as the
        # selected row. Otherwise a verified scale label in the answer looks
        # like a new unsupported output number after row-only projection.
        from .grade_ranges import header_scales,requested_scales,requested_grade_ranges_supported
        if header_scales(headers) & requested_scales(question) and not scope and not markers:
            quote=json.dumps({'headers':headers,'rows':ordered},ensure_ascii=False)
            from .grade_statements import literal_rows_supported
            literal=literal_rows_supported(texts,quote,question)
            if literal is False:return None
            if literal is None and not requested_grade_ranges_supported(' '.join(texts),[quote],question):return None
        # Preserve every selected whole row or reject; never drop a claim's
        # evidence or stitch cells together to fit the public quote limit.
        return quote if len(quote) <= 1200 else None
    # An exact source-faithful claim identifies its own passage. A lexical
    # window can otherwise pick an earlier paragraph with common words and
    # hide the actual supporting condition from the public citation.
    compact=lambda value:' '.join(unicodedata.normalize('NFC',value).split())
    source=unicodedata.normalize('NFC',body)
    from .subsection_citations import repeated_scope_quote
    scoped,quote=repeated_scope_quote(source,texts,question,_claim_spans,attached_exception_end)
    if scoped:return quote
    boundaries=list(re.finditer(r'[.!?](?:\s+|$)',source))
    question_ids = set(re.findall(r'\b[A-Z][A-Z0-9]{1,11}\b', question))
    def sentence_bounds(span):
        left=max((m.end() for m in boundaries if m.end()<=span[0]),default=0)
        right=next((m.end() for m in boundaries if m.end()>=span[1]),len(source))
        right=attached_exception_end(source,right,source[left:right])
        return left,right
    matches=[]
    for text in texts:
        candidates=_claim_spans(source,text)
        # Repeated clauses can describe different entities in the same chunk.
        # Prefer the occurrence whose own source sentence names the requested
        # identifier; a SAT question must not quote an identical HSA condition.
        def occurrence_rank(span):
            left,right=sentence_bounds(span)
            present=set(re.findall(r'\b[A-Z][A-Z0-9]{1,11}\b',source[left:right]))
            return len(question_ids & present),-span[0]
        matches.append(max(candidates,key=occurrence_rank) if candidates else None)
    if all(matches):
        start=min(m[0] for m in matches);end=max(m[1] for m in matches)
        left=max((m.end() for m in boundaries if m.end()<=start),default=0)
        right=next((m.end() for m in boundaries if m.end()>=end),len(source))
        original_right=right
        right=attached_exception_end(source,right,source[left:right])
        # A period in a short article heading is a locator boundary, not a
        # separate supporting sentence. Keep that actual adjacent heading.
        headings = list(re.finditer(r'(?mi)^[ \t]*(?:(?:article|\u0111i\u1ec1u|dieu)\s+\d+[.:)]|'
                                    r'\d+(?:\.\d+)+\.?)[ \t]*(?:\n[ \t]*)?', source[:left]))
        if headings and not source[headings[-1].end():left].strip():
            if right - headings[-1].start() <= 1200:
                left = headings[-1].start()
        from .source_list_context import governing_list_start
        parent=governing_list_start(source,left)
        if parent is not None:
            if right-parent>1200:return None
            left=parent
        quote=source[left:right].strip()
        if len(quote)>1200:
            if right>original_right:return None  # Never drop the discovered exception to fit.
            quote=source[start:end].strip()
        return quote if len(quote)<=1200 else None
    return verbatim_window(body, ' '.join(texts), 1200).strip() or None
