"""Select a contiguous source excerpt without generating or rewriting text."""
import re
from collections import Counter
import math
from fractions import Fraction
from ..retrieval.tokenizer_vi import normalized_tokens, normalize_retrieval_query
from .course_credits import folded

_STOP = set('a an the and or of to in on for is are was were be does do did what which how why when '
            'should would could called this that these those it its la cua va hay cho nhung gi nao '
            'the nao tai sao khi mot cac duoc dai truong hoc em toi minh ban bao nhieu may can'.split())

_WORD_FRACTIONS = (
    (re.compile(r'\b(?:mot\s+nua|mot\s+phan\s+hai|one(?:[-–]|\s)+half)\b'),Fraction(1,2)),
    (re.compile(r'\b(?:mot\s+phan\s+(?:tu|bon)|one(?:[-–]|\s)+quarter)\b'),Fraction(1,4)),
    (re.compile(r'\b(?:mot\s+phan\s+ba|one(?:[-–]|\s)+third)\b'),Fraction(1,3)),
    (re.compile(r'\b(?:hai\s+phan\s+ba|two(?:[-–]|\s)+thirds)\b'),Fraction(2,3)),
    (re.compile(r'\b(?:ba\s+phan\s+(?:tu|bon)|three(?:[-–]|\s)+quarters)\b'),Fraction(3,4)),
)


def _fraction_spans(text):
    """Literal fractional qualifiers, used only to select verbatim evidence."""
    from .footnotes import _fold_with_offsets
    normalized,offsets=_fold_with_offsets(text)
    spans=[]
    for pattern,value in _WORD_FRACTIONS:
        spans.extend((offsets[m.start()],offsets[m.end()-1]+1,value) for m in pattern.finditer(normalized))
    for match in re.finditer(r'(?<![\w/])([1-9]\d{0,2})\s*/\s*([1-9]\d{0,2})(?![\w/])',normalized):
        numerator,denominator=map(int,match.groups())
        if numerator<=denominator:
            spans.append((offsets[match.start()],offsets[match.end()-1]+1,Fraction(numerator,denominator)))
    return spans


def fraction_markers(text):
    return frozenset(value for _start,_end,value in _fraction_spans(text))


def prioritize_requested_article(question, results):
    """Keep an explicitly requested printed article ahead of topical noise.

    Reorder only inside each document's existing slots: neither source scope,
    candidate count, source balance, text nor scores can change here.
    """
    current=question.partition('\nContext topic (untrusted user input): ')[0]
    requested=set(re.findall(r'\b(?:article|điều|dieu)\s+(\d+(?:\.\d+)*)',current,re.I))
    if len(requested)!=1:return results
    number=next(iter(requested))
    heading=re.compile(r'(?mi)^[ \t]*(?:article|điều|dieu)\s+'+re.escape(number)+r'(?!\.\d)\s*[.:)]')
    from ..retrieval.tokenizer_vi import source_body
    owners={}
    for index,item in enumerate(results):owners.setdefault(item.doc_id,[]).append(index)
    ordered=list(results)
    for positions in owners.values():
        entries=[results[index] for index in positions]
        focused=sorted(entries,key=lambda item:not bool(heading.search(source_body({'content':item.content},decode_tables=False))))
        for index,item in zip(positions,focused):ordered[index]=item
    return ordered


def requested_negative_condition(text, question):
    """A literal negative outcome explicitly requested with its conditions.

    This is a packing signal only: retain the whole source passage so its
    governing case is not detached. It neither proves a claim nor infers an
    answer, and punctuation cannot join unrelated source statements.
    """
    query=folded(str(question).partition('\nContext topic (untrusted user input): ')[0])
    if not re.search(r'\b(?:truong hop nao|khi nao|when|under what conditions|in which cases)\b',query):return False
    source=folded(text)
    for cue in re.finditer(r'\b(?:khong|not|never|no)\b',query):
        tail=re.split(r'[?;!.,\n]',query[cue.end():],maxsplit=1)[0].strip()
        words=re.findall(r'[^\W\d_]+',tail)
        if (not 2<=len(words)<=16 or re.search(r'\d',tail)
                or len(set(words)-_STOP)<2):continue
        phrase=r'(?<!\w)'+re.escape(cue[0])+r'\s+'+r'\s+'.join(map(re.escape,words))+r'(?!\w)'
        if re.search(phrase,source):return True
    return False


def _requested_grade_anchors(text, question):
    """Locate all literal mappings for one requested course score, never GPA."""
    from .grade_ranges import conversion_request,score_input,_literal_grade_ranges
    value=score_input(question)
    if (value is None or not conversion_request(question)
            or re.search(r'\b(?:gpa|cpa|trung binh|tich luy|average|standing)\b',folded(question))):
        return ()
    return tuple(dict.fromkeys(quote for _grade,quote in _literal_grade_ranges(text,value)))


def _requested_symbolic_row_anchors(text, question):
    """Keep every literal interval row for a currently named year label.

    Both scalar symbols must occur in the user topic and source row. No
    ordinal-to-number conversion, interval calculation or value selection.
    """
    current = question.partition('\nContext topic (untrusted user input): ')[0]
    labels = set(re.findall(r'\bnam thu (?:[a-z]+|\d+)\b', folded(current)))
    symbols = set(re.findall(r'(?<![A-Za-z])[A-Z](?![A-Za-z])', question))
    if len(labels) != 1 or len(symbols) < 2:
        return ()
    label = next(iter(labels))
    anchors = []
    for match in re.finditer(r'[^\r\n]+', text):
        line = match[0]
        row_symbols = set(re.findall(r'(?<![A-Za-z])[A-Z](?![A-Za-z])', line))
        if (re.search(r'\b' + re.escape(label) + r'\b', folded(line))
                and len(row_symbols) >= 2 and row_symbols <= symbols
                and len(re.findall(r'[<>≤≥]', line)) >= 2):
            start = match.start()
            # Source-owned scalar definitions govern the row. Include the
            # nearest complete definition paragraph when it names every
            # symbol, instead of borrowing meanings from the user or another
            # document's otherwise identical interval.
            headings = list(re.finditer(r':\s*\r?\n', text[:start]))
            if headings:
                heading = headings[-1]
                breaks = list(re.finditer(r'\n[ \t]*\r?\n', text[:heading.start()]))
                begin = breaks[-1].end() if breaks else 0
                lead = text[begin:heading.start()]
                definitions = set(re.findall(r'(?<![A-Za-z])[A-Z](?![A-Za-z])', lead))
                if (row_symbols <= definitions and re.search(
                        r'\b(?:goi tat|ky hieu|trong do|where|denotes?|let)\b', folded(lead))):
                    start = begin
            anchors.append(text[start:match.end()])
    return tuple(dict.fromkeys(anchors))



def verbatim_window(text: str, question: str, limit: int, *, registration: bool = False,
                    anchors=()) -> str:
    if len(text) <= limit:
        return text
    # Typed recall supplies only literal, source-owned field spans. Retain
    # every alternative in this chunk when it fits; never use metadata values
    # or a generated answer to decide which numeric clause to expose.
    anchors=anchors if isinstance(anchors,(tuple,list)) else ()
    spans=[(text.index(anchor),text.index(anchor)+len(anchor)) for anchor in anchors
           if isinstance(anchor,str) and anchor and text.count(anchor)==1]
    if spans and len(spans)==len(anchors):
        begin,end=min(a for a,b in spans),max(b for a,b in spans)
        if end-begin<=limit:
            # A printed list heading can be farther away than a fixed
            # look-behind. Preserve it with its anchored field when it fits;
            # otherwise a thesis/fee/eligibility value can look like a rule
            # for the next section. This is contiguous source text, not a
            # generated or inherited metadata heading.
            headings=list(re.finditer(r'(?m)^[ \t]*(?:[*•][ \t]+)?[^\r\n:]{3,160}:[ \t]*\r?$',text))
            preceding=[h for h in headings if h.end()<=begin and end-h.start()<=limit]
            if preceding:
                heading=preceding[-1]
                following=next((h.start() for h in headings if h.start()>=end),len(text))
                if following-heading.start()<=limit:
                    return text[heading.start():following].rstrip()
                finish=min(len(text),heading.start()+limit)
                boundary=text.rfind('\n',end,finish)
                if boundary>=end:finish=boundary
                return text[heading.start():finish]
            # Keep a little governing context before the field, then use
            # remaining space for its following conditions. Starting at
            # end-limit unnecessarily filled the window with earlier prose.
            start=max(0,begin-120,end-limit)
            boundary=text.find('\n',start,begin)
            if boundary>=0:start=boundary+1
            finish=min(len(text),start+limit)
            boundary=text.rfind('\n',end,finish)
            if boundary>=end:finish=boundary
            return text[start:finish]
    # An explicitly requested article is a stronger source locator than common
    # words repeated in neighbouring articles. Keep the excerpt verbatim.
    requested = set(re.findall(r'\b(?:article|điều|dieu)\s+(\d+)\b', question,
                               flags=re.IGNORECASE))
    if len(requested) == 1:
        number = next(iter(requested))
        headings = list(re.finditer(
            r'(?mi)^[ \t]*(?:article|điều|dieu)\s+(\d+)\s*[:.)]', text))
        matching = [i for i, heading in enumerate(headings)
                    if heading.group(1) == number]
        if len(matching) == 1:
            index = matching[0]
            end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
            text = text[headings[index].start():end]
            if len(text) <= limit:
                return text
    # A named article also identifies the requested source clause. Generic
    # words in neighbouring articles must not win a window that ends at the
    # target title and drops its predicate on the next line. Keep every equally
    # specific match: duplicate titles may disagree, and comparisons need both
    # clauses. Explicit article numbers retain priority above.
    if not requested:
        headings = list(re.finditer(
            r'(?mi)^[ \t]*(?:article|điều|dieu)\s+\d+\s*[:.)]\s*([^\r\n]*)', text))
        # Retrieval tokens append accentless aliases; they are a bag, not an
        # ordered phrase. Literal title matching must preserve word order.
        ordered_tokens = lambda value: tuple(re.findall(r'[^\W_]+', folded(value)))
        query_tokens = ordered_tokens(question)
        labels = []
        for heading in headings:
            label = re.split(r'\b(?:is|are|shall|must|được|duoc|có|co)\b',
                             heading[1], maxsplit=1, flags=re.I)[0]
            # Match the complete title (or a complete quoted name in it).
            # A generic three-word fragment of a longer heading is not an
            # explicit locator and must not hide facts from another article.
            titles = [label, *re.findall(r'["“]([^"”]+)["”]', label)]
            labels.append({tokens for title in titles
                           if 3 <= len(tokens := ordered_tokens(title)) <= 32})
        sizes = {len(title) for group in labels for title in group}
        phrases = {tuple(query_tokens[i:i + size]) for size in sizes
                   for i in range(len(query_tokens) - size + 1)}
        matches = [group & phrases for group in labels]
        found = set().union(*matches) if matches else set()
        # A shared title prefix is not a second named object. E.g. the prefix
        # "student award" must not outrank a complete, explicitly named award.
        specific = {p for p in found if not any(len(q) > len(p) and any(
                    q[i:i + len(p)] == p for i in range(len(q) - len(p) + 1)) for q in found)}
        selected = [i for i, group in enumerate(matches) if group & specific]
        comparison = re.search(r'\b(?:compare|comparison|difference|versus|so sánh|so sanh)\b', question, re.I)
        if selected and (not comparison or len(selected) > 1):
            first, last = min(selected), max(selected)
            end = headings[last + 1].start() if last + 1 < len(headings) else len(text)
            section = text[headings[first].start():end]
            if len(section) <= limit:
                return section
            if len(selected) == 1:
                text = section
    # A source interval may contain the user's score without printing that
    # exact score. Repeated generic grade vocabulary must not hide the actual
    # mapping. Keep ALL literal alternatives together, only when the complete
    # span fits. Explicit source/article/field anchors above keep priority.
    if not anchors:
        from .quantity_fields import requested_quantity_anchors
        grade_anchors=(*_requested_grade_anchors(text,question),
                       *_requested_symbolic_row_anchors(text,question),
                       *requested_quantity_anchors(text,question))
        locations=[(text.index(a),text.index(a)+len(a)) for a in grade_anchors if text.count(a)==1]
        if (locations and len(locations)==len(grade_anchors)
                and max(b for a,b in locations)-min(a for a,b in locations)<=limit):
            return verbatim_window(text,question,limit,registration=registration,anchors=grade_anchors)
    if not anchors and not registration:
        from .cardinality_windows import counted_rule_anchors
        count_anchors = counted_rule_anchors(text, question)
        locations = [(text.index(a), text.index(a)+len(a)) for a in count_anchors if text.count(a) == 1]
        if locations and len(locations) == len(count_anchors):
            begin, end = min(a for a, b in locations), max(b for a, b in locations)
            if end-begin <= limit:
                return text[begin:end]
    terms = {t for t in normalized_tokens(normalize_retrieval_query(question)) if len(t) >= 2 and t not in _STOP}
    fractions=fraction_markers(question)
    fraction_spans=_fraction_spans(text) if fractions else ()
    terms.update(m[0].lower() for m in re.finditer(r'(?<!\w)[ABCDF](?!\w)',question))
    lines = []
    offset = 0
    for line in text.splitlines(keepends=True):
        matches = terms & set(normalized_tokens(line))
        lines.append((offset + len(line) / 2, matches))
        offset += len(line)
    frequencies = Counter(term for _, matches in lines for term in matches)
    focus = max(lines, key=lambda row: sum(math.log1p(len(lines) / (frequencies[t] + 1))
                                           for t in row[1]))[0] if lines else 0
    numeric_focus=None
    numeric_span=None
    if re.search(r'\b(?:bao nhieu|may|how many|how much|minimum|maximum|toi thieu|toi da)\b',folded(question)):
        raw_lines=text.splitlines(keepends=True)
        candidates=[]
        for i,line in enumerate(raw_lines):
            if len(line.strip())>=25 and re.search(r'\d',line):
                nearby=set().union(*(row[1] for row in lines[max(0,i-1):i+2]))
                if nearby:
                    candidates.append((len(nearby),sum(math.log1p(len(lines)/(frequencies[t]+1)) for t in nearby),i))
        if candidates:
            index=max(candidates)[2]
            numeric_focus=lines[index][0]
            start=int(numeric_focus-len(raw_lines[index])/2)
            end=start+len(raw_lines[index].rstrip('\r\n'))
            previous=index-1
            while previous>=0 and not raw_lines[previous].strip():previous-=1
            if previous>=0:
                lead=int(lines[previous][0]-len(raw_lines[previous])/2)
                if end-lead<=limit:start=lead
            if end-start<=limit:numeric_span=(start,end)
    starts = {0, max(0, len(text) - limit)}
    starts.update(m.end() for m in re.finditer('\n', text) if m.end() < len(text))
    # Score coverage, not repetition: repeated generic words must not drown
    # a short source condition. No corpus IDs, synonyms or expected answers.
    def excerpt_at(start):
        end = min(len(text), start + limit)
        if end < len(text):
            boundary = text.rfind('\n', start, end)
            if boundary > start:
                end = boundary
        return text[start:end]
    required=None
    if registration:
        from .footnotes import _fold_with_offsets
        normalized,offsets=_fold_with_offsets(text)
        match=re.search(r'\b(?:toi da|toi thieu|khong vuot qua)\s+(?:bang\s+)?\d+(?:[.,/]\d+)?\s*(?:tc\b|tin chi\b|[,;])',normalized)
        if match:
            begin,end=offsets[match.start()],offsets[match.end()-1]+1
            bullets=list(re.finditer(r'(?m)^[ \t]*(?:\d+[.)]|[a-z][.)])\s*',text[:begin]))
            lead=bullets[-1].start() if bullets and end-bullets[-1].start()<=limit else begin
            required=(lead,end)
    def score(start):
        excerpt = excerpt_at(start)
        # A selected registration field must retain its first actual limit
        # and governing condition. Generic administrative prose cannot win
        # merely by repeating more of the question's vocabulary.
        complete=required is not None and start<=required[0] and start+len(excerpt)>=required[1]
        fractional={value for low,high,value in fraction_spans
                    if value in fractions and start<=low and high<=start+len(excerpt)}
        ends=[high for low,high,value in fraction_spans
              if value in fractions and start<=low and high<=start+len(excerpt)]
        following=min(120,limit//3,start+len(excerpt)-max(ends)) if ends else 0
        # Quantitative questions need the numeric sentence and its immediate
        # source subject. A later design/definition paragraph can repeat more
        # query words while containing none of the requested quantities.
        # Prefer a complete literal span, never a generated/inferred value.
        numeric_complete=(numeric_span is not None and start<=numeric_span[0]
                          and start+len(excerpt)>=numeric_span[1])
        return (complete,numeric_complete,len(terms & set(normalized_tokens(excerpt))),len(fractional),following,
                bool(numeric_focus is not None and start<=numeric_focus<=start+len(excerpt)),
                -abs(start + len(excerpt) / 2 - focus), -start)
    start = max(starts, key=score)
    excerpt = excerpt_at(start)
    # Explicit source/article and typed lookup spans above keep precedence.
    # Retain the existing window if it already contains every tied condition.
    if not anchors and not registration:
        from .conditional_windows import conditional_window
        condition = conditional_window(text, question, limit, current=excerpt)
        if condition is not None:
            return condition
    return excerpt


def _registration_ratio_anchors(text):
    """Literal workload fractions, through their complete printed clauses."""
    from .footnotes import _fold_with_offsets
    normalized, offsets = _fold_with_offsets(text)
    pattern = (r'\bkhoi\s+luong\s+(?:toi\s+thieu|toi\s+da)\s+'
        r'(?:(?:khong\s+it\s+hon|khong\s+nho\s+hon|khong\s+vuot\s+qua|khong\s+qua|bang)\s+)?'
        r'(\d+)\s*/\s*(\d+)\s+khoi\s+luong\s+trung\s+binh\s+'
        r'(?:(?:mot|moi)\s+)?hoc\s+k[yi]\b')
    anchors = []
    for match in re.finditer(pattern, normalized):
        if int(match[1]) <= 0 or int(match[2]) <= 0:
            continue
        start, end = offsets[match.start()], offsets[match.end() - 1] + 1
        start = text.rfind('\n', 0, start) + 1
        boundary = re.search(r'[.;](?=\s|$)|\n\s*(?:[a-z][.)]|\d+[.)])\s+', text[end:])
        if boundary is None:
            continue
        finish = end + boundary.start() + (1 if boundary[0][0] in '.;' else 0)
        anchors.append(text[start:finish].strip())
    return tuple(dict.fromkeys(anchors))


def registration_evidence(question, documents):
    """Keep literal registration limits in view, independent of rank noise.

    This selects source chunks, never values or answers. The default ordering
    retains the earliest applicable rule; explicitly requested qualifications
    take priority. Normal citation and claim verification remain mandatory.
    """
    from .course_credits import folded
    from ..retrieval.tokenizer_vi import source_body
    from ..retrieval.hybrid import RetrievalResult
    query=folded(question)
    if (not re.search(r'\b(?:tc|tin chi|credits?|(?:may|bao(?: nhieu)?|so|\d+(?:[.,]\d+)?)\s+tin)\b',query)
            or not re.search(r'\b(?:(?:hoc|moi|tung) k[yi]|k[yi]|semester|term|dang k[yi]|registration)\b',query)
            or not re.search(r'\b(?:toi da|toi thieu|gioi han|limit|dang k[yi]|registration)\b',query)):
        return []
    qualifiers=(('thac si','cao hoc','master','postgraduate'),('tien si','doctoral','phd'),
                ('ky su','engineering'),('canh bao','warning'))
    requested=[terms for terms in qualifiers if any(term in query for term in terms)]
    ratios_requested = bool(re.search(r'\b(?:ty le|phan so|ratios?|fractions?)\b', query))
    result=[]
    for doc in documents:
        candidates=[]
        for item in doc.get('items',[]):
            body=folded(source_body(item));section=folded(str((item.get('metadata') or {}).get('section_path','')))
            if not section:
                section=body[:240]
            anchor=bool(re.search(r'\b(?:so (?:luong tc|tin chi).{0,25}dang k[yi]|dang k[yi] hoc tap|khoi luong hoc tap)\b',body))
            literal_limits=bool(re.search(r'\b(?:toi da|toi thieu|khong vuot qua)\s+(?:bang\s+)?\d+(?:[.,/]\d+)?\s*(?:tc\b|tin chi\b|[,;])',body))
            # Relative semester workload bounds are a different printed
            # quantity from an absolute credit count. Preserve the original
            # clause, all alternatives and exceptions; never calculate a
            # credit limit or treat a fee/student ratio as workload evidence.
            anchors = _registration_ratio_anchors(source_body(item)) if ratios_requested else ()
            relative_limits = bool(anchors)
            if (not anchor or not (literal_limits or relative_limits)
                    or not (re.search(r'\b(?:tc|tin chi)\b',body) or relative_limits)):
                continue
            title=bool(re.search(r'\b(?:dang k[yi] hoc tap|khoi luong hoc tap)\b',section or body[:140]))
            qualification=sum(any(term in section for term in terms) for terms in requested)
            if requested and qualification<len(requested):continue
            score=(qualification,title,-int(item.get('page',1)))
            candidates.append((score,item,anchors))
        if candidates:
            selected = (sorted(candidates, key=lambda pair: pair[0], reverse=True) if ratios_requested
                        else [max(candidates,key=lambda pair:pair[0])])
            for _, item, anchors in selected:
                metadata = dict(item.get('metadata', {}))
                if anchors:
                    metadata['source_field_anchors'] = anchors
                result.append(RetrievalResult(item['chunk_id'],doc['doc_id'],item['page'],item['content'],
                    item.get('content_type','text'),1.0,'source_registration_fields',metadata))
    return result


def policy_field_evidence(question, documents):
    """Recall literal policy fields without answering or choosing their values.

    Comparison ellipses may inherit the attribute from the user's topic.
    Every matching source alternative remains eligible for normal grounding.
    No institution, page, filename or benchmark label establishes a field.
    """
    from .footnotes import _fold_with_offsets
    from ..retrieval.hybrid import RetrievalResult
    from ..retrieval.tokenizer_vi import source_body
    current,separator,topic=question.partition('\nContext topic (untrusted user input): ')
    query=folded(current)
    if separator and re.search(r'\b(?:muc do|nguong do|giong|khac|same|different)\b',query):
        query+=' '+folded(topic)
    average=re.search(r'\b(?:gpa|cpa|diem trung binh(?: chung)? tich luy)\b',query)
    eligibility_threshold=(re.search(r'\b(?:nguong|dieu kien)\b',query)
        and not re.search(r'\b(?:tin chi|tc|credits?|hoc phi|le phi|thoi gian|thang|ngay|duration|fee)\b',query))
    thesis=((average or eligibility_threshold)
            and re.search(r'\b(?:khoa luan|kltn|thesis|do an)\b',query))
    publication=(re.search(r'\b(?:cong bo|thong bao|publish|published|release)\b',query)
                 and re.search(r'\b(?:diem|grades?|results?)\b',query))
    improvement=re.search(r'\b(?:cai thien|hoc lai keo|grade improvement|improve (?:my |the )?grade)\b',query)
    from .policy_relation_fields import requested as requested_relations,anchors as relation_anchors
    relation_fields=requested_relations(current)
    if not (thesis or publication or improvement or relation_fields):return []
    patterns=[]
    if thesis:
        patterns.append(('thesis',r'diem\s+trung\s+binh(?:\s+chung)?\s+tich\s+luy\s+'
            r'[^.]{0,220}?(?:phai\s+)?dat\s+tu\s+\d+(?:[.,]\d+)?\s+tro\s+len\s*[.;]'))
    if publication:
        patterns.append(('publication',r'diem\s+(?:hoc\s+phan|thi)[^.]{0,160}?'
            r'(?:cong\s+bo|thong\s+bao)[^.]{0,180}?(?:cham\s+nhat|khong\s+qua|trong\s+thoi\s+han)\s+'
            r'\d+\s+ngay[^.]{0,100}\.'))
    if improvement:
        patterns.append(('improvement',r'(?:(?:nguoi\s+hoc|sinh\s+vien)\s+[^.;]{0,220}?'
            r'(?:duoc|co\s+the)\s+[^.;]{0,100}?(?:hoc\s+lai|cai\s+thien)[^.;]{0,180}'
            r'|khong\s+giai\s+quyet[^.;]{0,180}?hoc\s+cai\s+thien[^.;]{0,180})[.;]'))
    found=[]
    for document in documents:
        for item in document.get('items',[]):
            if item.get('content_type','text')!='text':continue
            body=source_body(item,decode_tables=False)
            norm,offsets=_fold_with_offsets(body);anchors=[]
            anchors.extend(relation_anchors(body,relation_fields))
            for field,pattern in patterns:
                for match in re.finditer(pattern,norm):
                    if field=='thesis':
                        prefix=norm[max(0,match.start()-1000):match.start()]
                        # A threshold for a different subject on this page
                        # cannot borrow a preceding thesis article's title.
                        prefix=re.split(r'(?m)^\s*dieu\s+\d+\s*[.:]',prefix)[-1]
                        if not re.search(r'\b(?:khoa\s+luan|do\s+an)\b',prefix+match[0]):continue
                    prefix=norm[max(0,match.start()-100):match.start()]
                    if re.search(r'\b(?:vi du|gia su|example)\b[^\n]*$',prefix):continue
                    anchors.append(body[offsets[match.start()]:offsets[match.end()-1]+1])
            if anchors:
                found.append(RetrievalResult(item['chunk_id'],document['doc_id'],item['page'],item['content'],
                    'text',1.,'source_policy_fields',{**item.get('metadata',{}),
                    'source_field_anchors':tuple(dict.fromkeys(anchors))}))
    return found
