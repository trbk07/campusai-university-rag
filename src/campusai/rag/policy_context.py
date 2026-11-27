"""Optional context from a closed policy item in an already cited source.

Structure selects the scope; literal source text supplies every added claim.
The caller must validate the expanded citation and all claims normally.
"""
import json
import re
import unicodedata
from dataclasses import replace
from fractions import Fraction

from .course_credits import folded
from .policies import explicit_comparison_request, sanitize_evidence_text
from .source_citations import sparse_prose_quote, sparse_prose_text, wrapped_prose
from ..retrieval.tokenizer_vi import source_body


def _compact(text):
    text = unicodedata.normalize('NFC', text).casefold()
    # These are equivalent mathematical spellings, not fuzzy claim matches.
    text = text.replace('≥', '>=').replace('≤', '<=')
    return ' '.join(text.split()).strip(' .;')


def _words(text):
    stop = set(('a an the of to for and or in is are be with as '
                'la va cua cho cac nhung mot duoc theo trong tai co da thi nay khi').split())
    words = set(re.findall(r'\w+', folded(text))) - stop
    return {word[:-1] if re.fullmatch(r'[a-z]{4,}s', word) and not word.endswith('ss') else word for word in words}


def _covered(text, answer):
    words, available = _words(text), _words(answer)
    numbers = lambda value: {m.replace(',', '.') for m in re.findall(r'\d+(?:[.,]\d+)?(?:/\d+(?:[.,]\d+)?)?', value)}
    labels = lambda value: set(re.findall(r'(?<!\w)[A-Z][+-]?(?!\w)', value))
    return (numbers(text) <= numbers(answer) and labels(text) <= labels(answer)
            and len(words & available) / max(1, len(words)) >= .8)


def _basis_scope(text):
    """A complete literal opening, never an inferred prerequisite."""
    match=re.match(r'^(?:tren co so|on the basis of)\s+([^,;.!?]{3,400}),\s*\S',folded(text))
    if (not match or len(_words(match[1]))<2 or re.search(
            r'\b(?:vi du|gia su|example|illustration)\b',match[1])):
        return None
    return match[1]


def _missing_qualifier(text, answer):
    norm=folded(text)
    basis=_basis_scope(text)
    if basis is not None and not _words(basis)<=_words(answer):
        return True
    if (len(re.findall(r'\b(?:danh cho|ap dung|doi voi|provided that|eligible|applies to)\b',norm))!=1
            or re.search(r'\b(?:trong khi|whereas)\b',norm)):
        return False
    qualifiers=re.findall(r'\b(?:danh cho|doi voi|ap dung cho|applies to|provided that)\s+'
        r'(.+?)(?=\bva (?:duoc|phai|co the)\b|[.;]|$)',norm)
    return any(not _words(scope)<=_words(answer) for scope in qualifiers)


def basis_denial_conflict(answer, claims, citations):
    """Veto a literal denial of an anchored same-owner source basis.

    Appending a correct quote cannot repair an explicitly contrary summary.
    Multiple owners, paraphrases and quoted explanatory denials keep their
    existing verification paths rather than guessing a negation's scope.
    """
    if len({citation.doc_id for citation in citations}) != 1:
        return False
    visible = ' '.join(folded(answer).split())
    for citation in citations:
        related = [claim for claim in claims if claim.status == 'supported'
                   and claim.citation_ids == (citation.chunk_id,)]
        if not any(_compact(claim.text) in _compact(citation.quote) for claim in related):
            continue
        quote = re.sub(r'^\d+[.)]\s+', '', ' '.join(citation.quote.split()))
        basis = _basis_scope(quote)
        if basis is None:
            continue
        denied = (r'\b(?:khong (?:can|bat buoc|yeu cau)|khong dua tren|'
            r'without|no need for|not based on|does not require)\s+(?:su\s+|the\s+)?'
            + re.escape(basis) + r'(?=[,.;!?]|$|\s+(?:de|for|to)\b)')
        if re.search(denied, visible):
            return True
    return False


def _bounds(text):
    patterns = {'lower': r'toi thieu|minimum|at least', 'upper': r'toi da|maximum|at most'}
    found = {}
    for key, cue in patterns.items():
        values = set()
        for match in re.finditer(r'\b(?:' + cue + r')\s+(?:(?:bang|la|of|is)\s+)?'
                                 r'(\d+(?:[.,]\d+)?(?:/\d+(?:[.,]\d+)?)?)', folded(text)):
            try:
                parts = [Fraction(part.replace(',', '.')) for part in match[1].split('/')]
                values.add(parts[0] / parts[1] if len(parts) == 2 else parts[0])
            except (ValueError, ZeroDivisionError):
                continue
        found[key] = values
    return found


def _closed_items(body, *, leaf_only=True):
    marker = re.compile(r'(?m)^[ \t]*(?P<label>\d+|[a-zđ])[.)](?!\d)[ \t]*(?:\n[ \t]*)?')
    # Preserve offsets into the original quote while recognizing PDF line
    # boundaries in LF, CRLF and CR text alike.
    markers = list(marker.finditer(body.replace('\r', '\n')))
    alphabets=('abcdefghijklmnopqrstuvwxyz','abcdđefghijklmnopqrstuvwxyz')
    def follows(first,second):
        if first.isdigit() and second.isdigit():return int(second)==int(first)+1
        return any(first in order and second in order and order.index(second)==order.index(first)+1 for order in alphabets)
    for index, start in enumerate(markers):
        label = start['label']
        parent=None
        if not label.isdigit():
            parents=[i for i,m in enumerate(markers[:index]) if m['label'].isdigit()]
            if parents:
                position=parents[-1]
                siblings=''.join(m['label'] for m in markers[position+1:index+1])
                if any(order.startswith(siblings) for order in alphabets):parent=markers[position]['label']
        for end in markers[index + 1:]:
            # The next parent closes its final lettered child only when the
            # actual a/b/c... siblings establish the hierarchy. An orphaned
            # last child or a chunk boundary is not evidence of completion.
            if end['label'].isdigit() != label.isdigit():
                if label.isdigit():continue
                if parent is None or not follows(parent,end['label']):break
            elif not follows(label,end['label']):break
            item = body[start.end():end.start()].strip()
            if (len(item) <= 1200 and (not leaf_only or not marker.search(item.replace('\r', '\n'))) and not re.search(
                    r'(?mi)^\s*(?:điều|article|section|chapter)\s+\d+\b', item)
                    # Accent folding conflates "vị đủ" with "ví dụ".
                    # Unaccented example cues need a clause boundary.
                    and not re.search(r'\b(?:ví dụ|giả sử|example|illustration)\b',item,re.I)
                    and not re.search(r'(?:^|[.:;!?])\s*(?:vi du|gia su)\b',folded(item))
                    and sanitize_evidence_text(item) == '\n'.join(item.splitlines())):
                yield body[start.start():end.start()].strip(), item
            break


def _prose_runs(result):
    if result.content_type != 'table':
        yield source_body({'content': result.content}, decode_tables=False), None
        return
    try:
        table = json.loads(result.content[result.content.index('{"headers"'):])
        headers, rows = table['headers'], table['rows']
    except (ValueError, KeyError, TypeError):
        return
    if (len(headers)==1 and rows and all(isinstance(row,list) and len(row)==1
            and isinstance(row[0],str) for row in rows) and wrapped_prose(rows)):
        # Some extractors serialize line-wrapped paragraphs as a one-column
        # table, even with a nonempty header from the preceding paragraph.
        # Closed policy markers still establish scope; never flatten a
        # populated multi-column relationship through this path.
        yield '\n'.join(row[0] for row in rows), table
        return
    # Never flatten populated table relationships into neighbouring prose.
    for column, header in enumerate(headers):
        if not isinstance(header, str) or header.strip(): continue
        run = []
        for row in [*rows, None]:
            if (isinstance(row, list) and len(row) == len(headers)
                    and all(isinstance(cell, str) for cell in row)
                    and row[column].strip()
                    and all(not cell.strip() for i, cell in enumerate(row) if i != column)):
                run.append(row)
            else:
                prose = sparse_prose_text(table, run) if run else None
                if prose is not None: yield prose, table
                run = []


def _policy_quote(table, text):
    """Bind a prose policy span to unique, contiguous original table rows."""
    if len(table.get('headers',[]))!=1:
        return sparse_prose_quote(table,[text])[1]
    rows=table.get('rows',[])
    if not rows or not all(isinstance(row,list) and len(row)==1
                           and isinstance(row[0],str) for row in rows):return None
    pieces=[' '.join(row[0].split()) for row in rows]
    joined=' '.join(pieces);target=' '.join(text.split())
    matches=list(re.finditer(re.escape(target),joined)) if target else []
    if len(matches)!=1:return None
    begin,end=matches[0].span();selected=[];offset=0
    for row,piece in zip(rows,pieces):
        if offset+len(piece)>begin and offset<end:selected.append(row)
        offset+=len(piece)+1
    quote=json.dumps(selected,ensure_ascii=False)
    return quote if selected and len(quote)<=1200 else None


def _closed_star_criteria(body):
    """A following same-level requirements heading closes a bullet group.

    An end-of-chunk or an isolated footnote does not prove completion. Keep
    the original heading, conditions and exact source span together.
    """
    markers=list(re.finditer(r'(?m)^[ \t]*\*[ \t]+([^\r\n]+)\n',body.replace('\r','\n')))
    for start,end in zip(markers,markers[1:]):
        if not all(re.search(r'\b(?:dieu kien|conditions?|requirements?)\b',folded(m[1])) for m in [start,end]):
            continue
        quoted=body[start.start():end.start()].strip()
        if (len(quoted)<=1200 and sanitize_evidence_text(quoted)=='\n'.join(quoted.splitlines())
                and not re.search(r'\b(?:ví dụ|giả sử|example|illustration)\b',quoted,re.I)
                and not re.search(r'(?:^|[.:;!?])\s*(?:vi du|gia su)\b',folded(quoted))):
            yield quoted,quoted


def _retained_prose_quote(body, previous, addition, anchors):
    """Expand a literal quote without dropping old proof or changing branch.

    A repeated claim in a later sibling cannot move the accepted anchor. The
    selected closed item must contain its occurrence inside the old quote.
    """
    body=unicodedata.normalize('NFC',body)
    def occurrences(text):
        parts=unicodedata.normalize('NFC',text).split()
        return list(re.finditer(r'\s+'.join(re.escape(p) for p in parts),body)) if parts else []
    old,new=occurrences(previous),occurrences(addition)
    if len(old)!=1 or len(new)!=1:return None
    left,right=max(old[0].start(),new[0].start()),min(old[0].end(),new[0].end())
    if left>=right or not any(left<=m.start() and m.end()<=right
        for claim in anchors for m in occurrences(claim.text)):
        return None
    quote=body[min(old[0].start(),new[0].start()):max(old[0].end(),new[0].end())].strip()
    return quote if len(quote)<=1200 else None


def policy_item_context(question, answer, claims, citations, results, language):
    """Add at most one missing condition/permission from the same closed item.

    An open chunk, a paraphrased anchor, a comparison, or several plausible
    items cannot license an addition. Optional failure leaves the answer intact.
    """
    if explicit_comparison_request(question) or re.search(
            r'\b(?:chi (?:can|muon)|only|do not add|khong can|khong neu|dung neu)\b', folded(question)):
        return None
    candidates = []
    for citation in citations:
        related = [claim for claim in claims if citation.chunk_id in claim.citation_ids]
        if not related or any(claim.citation_ids != (citation.chunk_id,) for claim in related): continue
        source = next((item for item in results if item.chunk_id == citation.chunk_id), None)
        if source is None: continue
        for body, table in _prose_runs(source):
            # Use the smallest structurally closed node containing all cited
            # claims. A multi-item answer may need their common parent; using
            # one child's quote would silently drop the other claims' proof.
            items=[(quoted,item) for quoted,item in _closed_items(body,leaf_only=False)
                   if all(_compact(claim.text) in _compact(item) for claim in related)]
            # A separate lookup fact can share this citation without sharing
            # the governing policy leaf. Bind a policy to its already quoted
            # anchor, retaining the complete old quote for the other facts.
            partial_anchors=not items and table is None
            if partial_anchors:
                items=[(quoted,item) for quoted,item in _closed_items(body)
                       if any(_compact(claim.text) in _compact(item) for claim in related)]
            shortest=min((len(quoted) for quoted,_ in items),default=None)
            for quoted, item in items:
                if not partial_anchors and len(quoted)!=shortest:continue
                compact = _compact(item)
                anchored=[claim for claim in related if _compact(claim.text) in compact]
                if not anchored:continue
                if partial_anchors:
                    retained=_retained_prose_quote(body,citation.quote,quoted,anchored)
                    if retained is None:continue
                # Do not translate a source sentence by guessing. Other
                # languages continue through the ordinary generation path.
                vietnamese = bool(re.search(r'[ăâđêôơưáàảãạấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]', item, re.I))
                if vietnamese != language.startswith('vi'): continue
                scopes = [item]
                if re.search(r'(?m)^\s*(?:\d+|[a-zđ])[.)]\s*', item):
                    # The common parent keeps every existing citation proof,
                    # but its children have different governing subjects.
                    # Never join a sentence tail from one child to the next.
                    scopes = [leaf for _,leaf in _closed_items(quoted)
                              if any(_compact(claim.text) in _compact(leaf) for claim in anchored)]
                sentences = [sentence for scope in scopes for sentence in re.split(
                    r'(?<=[.!?;])\s+(?=[A-ZÀ-Ỹ])', ' '.join(scope.split()))]
                anchor = ' '.join(claim.text for claim in anchored)
                denied = bool(re.search(r'\b(?:khong (?:duoc|giai quyet|cho phep)|cannot|not permitted)\b', folded(anchor)))
                permission_cue=r'duoc dang k[yi]|duoc phep' if language.startswith('vi') else r'may|can'
                grants_permission=bool(re.search(r'\b(?:'+permission_cue+r')\b',folded(anchor))) and not denied
                def action_related(sentence):
                    shared=(_words(anchor)&_words(sentence))-{'may','can','must','not','khong','phai'}
                    short_action=(grants_permission and all(len(word)>=3 for word in shared)
                        and not shared&{'nguoi','sinh','vien','person','student','visitor','people'})
                    return len(shared)>=3 or len(shared)==2 and (all(len(word)>=5 for word in shared) or short_action)
                extras = []
                for sentence in sentences:
                    norm = folded(sentence)
                    # Keep an eligibility qualifier in the very sentence
                    # containing the accepted fact. A short copied suffix
                    # (e.g. a deadline) must not drop its governing subject.
                    same_sentence=(all(_compact(claim.text) in _compact(sentence) for claim in anchored)
                        and (len(re.findall(r'\b(?:danh cho|ap dung|doi voi|provided that|eligible|applies to)\b',norm))==1
                             or _basis_scope(sentence) is not None)
                        and not re.search(r'\b(?:trong khi|whereas)\b',norm))
                    missing_scope=same_sentence and _missing_qualifier(sentence,answer)
                    condition = re.search(r'\b(?:tuy nhien|voi dieu kien|can dam bao|chi ap dung|provided that|subject to|only applies)\b', norm)
                    optional = (re.search(r'^(?:ngoai|in addition to|besides)\b', norm)
                                and re.search(r'\b(?:co the|may|can)\b', norm))
                    permission = (denied and re.search(r'\b(?:duoc dang k[yi]|duoc phep|may|can)\b', norm)
                                  and not re.search(r'\b(?:khong|not|cannot)\b', norm))
                    if (not (condition or optional or permission or same_sentence)
                            or _covered(sentence, answer) and not missing_scope or not action_related(sentence)): continue
                    extras.append(sentence)
                # Outcomes and exclusions may follow an accepted fact in the
                # same short closed leaf. Preserve the whole item verbatim;
                # never borrow an adjacent sibling or invent a summary.
                leaf = scopes[0] if len(scopes)==1 else None
                if (leaf and 2<=len(sentences)<=3 and len(leaf)<=650
                        and not re.search(r'(?m)^\s*(?:\d+|[a-zđ])[.)]\s*',leaf)
                        and all(action_related(sentence) for sentence in sentences if not _words(sentence)<=_words(answer))
                        and (not _covered(leaf,answer) or not _words(leaf)<=_words(answer))):
                    extras=[' '.join(leaf.split())]
                if len(extras) != 1: continue
                if table is not None:
                    quote = _policy_quote(table, quoted)
                else:
                    quote = retained if partial_anchors else quoted
                if not quote or len(quote) > 1200: continue
                identities = {claim.claim_id for claim in claims}; index = 1
                while 'policy_context_' + str(index) in identities: index += 1
                extra = {'claim_id': 'policy_context_' + str(index), 'text': extras[0],
                         'citation_ids': [citation.chunk_id]}
                prefix = 'Related rule in the same source item' if language.startswith('en') else 'Quy định cùng mục'
                expanded = answer + '\n\n' + prefix + ': ' + extras[0]
                updated = tuple(replace(ref, quote=quote) if ref.chunk_id == citation.chunk_id else ref for ref in citations)
                candidates.append((expanded, updated, [extra]))
    return candidates[0] if len(candidates) == 1 else None


def closed_obligation_context(question, answer, claims, citations, results, language):
    """Keep a later conditional obligation in the same cited, closed leaf.

    Punctuation and OCR accents may differ in the already verified anchor,
    but its complete word sequence must occur in one source item. A sibling
    item cannot supply a consequence, and the original quote is never narrowed.
    """
    sequence=lambda text:' '.join(re.findall(r'\w+',folded(text)))
    candidates=[]
    for citation in citations:
        source=next((r for r in results if r.chunk_id==citation.chunk_id),None)
        related=[c for c in claims if c.citation_ids==(citation.chunk_id,) and c.status=='supported']
        if source is None or source.content_type=='table' or not related:continue
        for _,item in _closed_items(citation.quote):
            anchors=[claim for claim in related if sequence(claim.text) in sequence(item)]
            if not anchors:continue
            for sentence in re.split(r'(?<=[.!?;])\s+(?=[A-ZÀ-Ỹ])',' '.join(item.split())):
                norm=folded(sentence)
                if (not re.match(r'^(?:sau khi|neu|after|if)\b',norm)
                        or not re.search(r'\b(?:neu|if)\b',norm)
                        or not re.search(r'\b(?:phai|must|shall|required)\b',norm)
                        or len(sentence)>600 or _covered(sentence,answer)):
                    continue
                if not any(len(_words(claim.text)&_words(sentence))>=3 for claim in anchors):continue
                vietnamese=bool(re.search(r'[ăâđêôơưáàảãạấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]',sentence,re.I))
                if vietnamese!=language.startswith('vi'):continue
                identities={claim.claim_id for claim in claims};index=1
                while 'obligation_context_'+str(index) in identities:index+=1
                extra=dict(claim_id='obligation_context_'+str(index),text=sentence,citation_ids=[citation.chunk_id])
                prefix='Related rule in the same source item' if language.startswith('en') else 'Quy định cùng mục'
                candidates.append((answer+'\n\n'+prefix+': '+sentence,citations,[extra]))
    return candidates[0] if len(candidates)==1 else None


def verified_field_context(question, answer, claims, citations, language):
    """Expose paired bounds or a dated document reference already proved.

    Use the diagnostic claim's printed context, never document metadata or a
    date merely found elsewhere on the page. No new claim is manufactured.
    """
    from .presentation import calendar_presentation
    if explicit_comparison_request(question) or re.search(
            r'\b(?:chi (?:can|muon)|only|do not add|khong can|khong neu|dung neu)\b', folded(question)):
        return None
    candidates = []
    def references(text):
        return {_compact(match[0]).rstrip('.') for match in re.finditer(
            r'(?<!\w)\d{1,8}/[A-ZĐ][A-ZĐ0-9.-]*(?:/[A-ZĐ0-9.-]+)*(?!\w)', text, re.I)}
    for claim in claims:
        text = ' '.join(claim.text.split())
        norm = folded(text)
        if claim.status != 'supported' or len(claim.citation_ids) != 1 or len(text) > 650: continue
        vietnamese = bool(re.search(r'[ăâđêôơưáàảãạấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]', text, re.I))
        if (vietnamese != language.startswith('vi')
                or _covered(text, answer) and not _missing_qualifier(text,answer)): continue
        same_sentence = not re.search(r'[.!?;]\s+[A-ZÀ-Ỹ]', text)
        source_bounds, shown_bounds = _bounds(text), _bounds(answer)
        paired = (same_sentence and all(source_bounds.values())
                  and any(not values <= shown_bounds[key] for key, values in source_bounds.items())
                  and len(_words(text) & _words(answer)) >= 4)
        dates = calendar_presentation(text)[1]
        refs = references(text)
        dated_reference = (re.search(r'\b(?:ban hanh kem theo|issued (?:with|under))\b', norm)
                           and len(refs) == 1 and refs == references(answer)
                           and len(dates) == 1 and next(iter(dates))[0] == 'date'
                           and not calendar_presentation(answer)[1])
        scoped=(same_sentence and text.endswith(('.', ';')) and _missing_qualifier(text,answer)
                and len(_words(text)&_words(answer))>=3)
        if paired or dated_reference or scoped:
            prefix = 'Source context' if language.startswith('en') else 'Thông tin cùng nguồn'
            candidates.append((answer + '\n\n' + prefix + ': ' + text, citations, []))
    return candidates[0] if len(candidates) == 1 else None


def grade_family_context(question, answer, claims, citations, language):
    """Distinguish a requested grade from its one printed +/- counterpart.

    A modifier and its value must both be printed in the same visible mapping;
    they cannot be derived from another school's scale or an uncited row.
    """
    query = folded(question)
    requested = set(re.findall(r'\b(?:diem(?: chu)?|grade|letter)\s+([a-z][+-]?)(?!\w)', query))
    if len(requested) != 1: return None
    grade = next(iter(requested)).upper(); candidates = []
    pattern = re.compile(r'(?mi)^[ \t]*([A-Z][+-]?)[ \t]+(?:quy\s+đổi\s+thành|converts?\s+to)'
                         r'\s+\d+(?:[.,]\d+)?[ \t]*[;.]?[ \t]*$')
    for citation in citations:
        matches = [match for match in pattern.finditer(citation.quote) if match[1][0].upper() == grade[0]]
        if len(matches) != 2 or len({match[1].upper() for match in matches}) != 2: continue
        base = [match for match in matches if match[1].upper() == grade]
        sibling = [match for match in matches if match[1].upper() != grade]
        if not base or not sibling: continue
        if not any(claim.citation_ids == (citation.chunk_id,) and _compact(claim.text) == _compact(base[0][0])
                   for claim in claims): continue
        text = sibling[0][0].strip()
        vietnamese = 'quy đổi' in text.casefold()
        if vietnamese != language.startswith('vi') or _covered(text, answer): continue
        index = 1; identities = {claim.claim_id for claim in claims}
        while 'grade_context_' + str(index) in identities: index += 1
        extra = {'claim_id': 'grade_context_' + str(index), 'text': text, 'citation_ids': [citation.chunk_id]}
        prefix = 'Distinct grade in the same scale' if language.startswith('en') else 'Phân biệt với mức điểm cùng thang'
        candidates.append((answer + '\n\n' + prefix + ': ' + text, citations, [extra]))
    return candidates[0] if len(candidates) == 1 else None


def application_checklist_context(question, answer, claims, citations, results, language):
    """Keep an explicitly printed application checklist beside its cited rule.

    Only a closed bullet list immediately following the accepted fact qualifies.
    Every attachment remains literal source text, checked again by the caller.
    """
    candidates=[]
    for citation in citations:
        related=[claim for claim in claims if citation.chunk_id in claim.citation_ids]
        source=next((row for row in results if row.chunk_id==citation.chunk_id),None)
        if (not related or source is None or source.content_type=='table'
                or any(claim.citation_ids!=(citation.chunk_id,) for claim in related)):
            continue
        body=source_body({'content':source.content},decode_tables=False)
        lines=[];offset=0
        for line in body.splitlines(keepends=True):
            lines.append((offset,offset+len(line),line.strip()))
            offset+=len(line)
        for index,(start,end,heading) in enumerate(lines):
            if not re.fullmatch(r'(?:ho so|giay to|documents|paperwork)\b.{0,120}:',folded(heading)):
                continue
            if language.startswith('vi') != bool(re.match(r'(?:ho so|giay to)\b',folded(heading))):
                continue
            prefix=body[max(0,start-650):start]
            if (not all(_compact(claim.text) in _compact(prefix) for claim in related)
                    or len(_words(heading)&_words(' '.join(c.text for c in related)))<2):
                continue
            entries=[];current=[];list_end=end;closed=False
            for line_start,line_end,text in lines[index+1:]:
                if not text:continue
                bullet=re.match(r'^[+•–—-]\s+(.+)',text)
                if bullet:
                    if current:
                        if not current[-1].endswith(('.', ';')):break
                        entries.append(' '.join(current))
                    current=[bullet[1]]
                elif current and not current[-1].endswith(('.', ';')):
                    current.append(text)
                else:
                    if current:entries.append(' '.join(current))
                    closed=bool(current)
                    break
                list_end=line_end
                if list_end-start>900 or len(entries)>=6:break
            if not closed or not 2<=len(entries)<=6:continue
            quote=citation.quote
            # Retain every existing claim and its exact source proof when
            # expanding; an unrelated earlier or later rule cannot be dropped.
            anchor=body.rfind(quote,0,start)
            if anchor<0:continue
            quote=body[anchor:list_end].strip()
            if (len(quote)>1200 or sanitize_evidence_text(quote)!='\n'.join(quote.splitlines())
                    or re.search(r'\b(?:ví dụ|giả sử|example|illustration)\b',quote,re.I)):
                continue
            extras=[text for text in entries if not _covered(text,answer)]
            if not extras:continue
            identities={claim.claim_id for claim in claims};extra=[];number=1
            for text in extras:
                while 'checklist_context_'+str(number) in identities:number+=1
                ident='checklist_context_'+str(number);identities.add(ident)
                extra.append({'claim_id':ident,'text':text,'citation_ids':[citation.chunk_id]})
            label='Documents listed in the source' if language.startswith('en') else 'Hồ sơ theo tài liệu'
            expanded=answer+'\n\n'+label+':\n'+'\n'.join('- '+text for text in extras)
            updated=tuple(replace(ref,quote=quote) if ref.chunk_id==citation.chunk_id else ref for ref in citations)
            candidates.append((expanded,updated,extra))
    return candidates[0] if len(candidates)==1 else None


def criterion_scope_context(question, answer, claims, citations, results, language):
    """Remind a personal-decision question to check the remaining criteria.

    This is guidance, not a new personal classification. A closed source group
    must actually contain multiple criteria, with the accepted fact in just
    one child item; an isolated threshold cannot establish that scope.
    """
    query = folded(question)
    if (not (re.search(r'\b(?:em|minh|toi|e|t|my|i|me|du kien nay)\b', query)
                 or re.search(r'\b(?:cpa|gpa|dieu kien|canh bao)\b',query))
            or not re.search(r'\b(?:bi|duoc|ko|khong|can|bao nhieu|la gi|eligible|will|am|can|what)\b', query)
            or re.search(r'\b(?:dieu kien khac|kiem tra them|xet them|other criteria|other conditions)\b', folded(answer))):
        return None
    candidates = []
    for citation in citations:
        related = [claim for claim in claims if citation.chunk_id in claim.citation_ids]
        if not related or any(claim.citation_ids != (citation.chunk_id,) for claim in related): continue
        source = next((item for item in results if item.chunk_id == citation.chunk_id), None)
        if source is None or source.content_type == 'table': continue
        body = source_body({'content': source.content}, decode_tables=False)
        starred=list(_closed_star_criteria(body))
        for quoted, item in starred or _closed_items(body, leaf_only=False):
            markers = list(re.finditer(r'(?m)^[ \t]*(?:[a-zđ][)]|[-–—•~])\s+', item.replace('\r','\n')))
            if len(markers) < 2: continue
            heading = item[:markers[0].start()]
            if not re.search(r'\b(?:dieu kien|danh gia|conditions?|criteria|assessment|eligibility|requirements?)\b', folded(heading)):
                continue
            children = [item[marker.end():markers[i+1].start() if i+1 < len(markers) else len(item)]
                        for i, marker in enumerate(markers)]
            matches = [child for child in children if any(_compact(claim.text) in _compact(child) for claim in related)]
            if (not matches or len(matches)==len(children)
                    or not all(any(_compact(claim.text) in _compact(child) for child in matches) for claim in related)):
                continue
            vietnamese = bool(re.search(r'\b(?:dieu kien|danh gia)\b', folded(heading)))
            if vietnamese != language.startswith('vi'): continue
            guidance = ('This checks the criterion you described. To assess your full situation, check the other criteria in the same source section.'
                        if language.startswith('en') else
                        'Đây là đối chiếu theo điều kiện bạn vừa nêu. Để kết luận đầy đủ, cần kiểm tra cả các điều kiện khác trong cùng mục nguồn.')
            updated = tuple(replace(ref, quote=quoted) if ref.chunk_id == citation.chunk_id else ref for ref in citations)
            expanded=answer + '\n\n' + guidance;extra=[]
            # A closed, explicitly headed requirements group can expose its
            # other criteria, not just an unspecified caveat. This is source
            # text, not a personal eligibility conclusion or a new rule.
            simultaneous = bool(re.search(
                r'\b(?:dap ung du cac dieu kien|eligibility conditions|all (?:of the following )?(?:conditions|requirements))\b',
                folded(heading)))
            if starred or simultaneous and len(quoted) <= 1000:
                others=[child.strip() for child in children if child not in matches]
                if (0<len(others)<=3 and sum(map(len, others))<=800
                        and all(len(child)<=500 and child.endswith(('.', ';'))
                        for child in others)):
                    identities={claim.claim_id for claim in claims};index=1
                    for text in others:
                        if _covered(text,answer):continue
                        while 'criterion_context_'+str(index) in identities:index+=1
                        ident='criterion_context_'+str(index);identities.add(ident)
                        extra.append({'claim_id':ident,'text':text,'citation_ids':[citation.chunk_id]})
                    if extra:expanded+='\n'+'\n'.join('- '+claim['text'] for claim in extra)
            candidates.append((expanded, updated, extra))
    return candidates[0] if len(candidates) == 1 else None


def _context_excluded(question):
    return bool(re.search(r'\b(?:chi (?:can|muon|neu|tra loi|xet)|only|do not add|khong can|khong neu|khong them|dung neu|dung them)\b',folded(question)))


def comparison_permission_result_context(question, answer, claims, citations, results, language):
    """Keep one linked result of a literal permission in its own closed item.

    The comparison still never combines rules across sources. Repeating the
    accepted permission beside its source result identifies which rule owns
    the addition without manufacturing an institution or filename label.
    """
    if not explicit_comparison_request(question) or _context_excluded(question):return None
    candidates=[]
    permission=re.compile(r'\b(?:co the|duoc phep|duoc dang k[yi]|may|can)\b')
    for citation in citations:
        related=[c for c in claims if citation.chunk_id in c.citation_ids]
        source=next((r for r in results if r.chunk_id==citation.chunk_id),None)
        if (source is None or not related or any(c.status!='supported' or c.citation_ids!=(citation.chunk_id,) for c in related)):
            continue
        for body,table in _prose_runs(source):
            for quoted,item in _closed_items(body):
                sentences=re.split(r'(?<=[.!?;])\s+(?=[A-ZÀ-Ỹ])',' '.join(item.split()))
                if len(sentences)!=2 or len(item)>650:continue
                first,following=sentences
                if not all(_compact(c.text)==_compact(first) for c in related):continue
                if (not permission.search(folded(first)) or re.search(r'\b(?:khong|chua|not|cannot|never)\b',folded(first))
                        or permission.search(folded(following)) or _covered(following,answer)):
                    continue
                shared=(_words(first)&_words(following))-{'may','can','must','nguoi','sinh','vien','student','person'}
                if not (len(shared)>=3 or len(shared)==2 and all(len(w)>=5 for w in shared)):continue
                vietnamese=bool(re.search(r'[ăâđêôơưáàảãạấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]',item,re.I))
                if vietnamese!=language.startswith('vi'):continue
                quote=_policy_quote(table,quoted) if table is not None else quoted
                if not quote:continue
                updated=tuple(replace(c,quote=quote) if c.chunk_id==citation.chunk_id else c for c in citations)
                identities={c.claim_id for c in claims};index=1
                while 'permission_result_'+str(index) in identities:index+=1
                extra={'claim_id':'permission_result_'+str(index),'text':following,'citation_ids':[citation.chunk_id]}
                prefix='From the same cited permission' if language.startswith('en') else 'Quy định đi liền với quyền đã trích dẫn'
                candidates.append((answer+'\n\n'+prefix+': '+first+' '+following,updated,[extra]))
    return candidates[0] if len(candidates)==1 else None


def definition_contrast_context(question, answer, claims, citations, results, language):
    """Distinguish one source-defined counterpart with the SAME arguments.

    Both definitions must be children of one closed parent, have source labels,
    and explicitly contrast a parenthetical predicate. No equivalence between
    relations or new eligibility decision is inferred.
    """
    if explicit_comparison_request(question) or _context_excluded(question):return None
    candidates=[]
    variables=lambda text:set(re.findall(r'(?<!\w)[A-Z](?!\w)',text))
    negation=re.compile(r'\b(?:khong|chua|not|never)\b')
    fillers=set('voi muc diem co the phai may can must have has be been not khong chua never'.split())
    def predicate(text):
        groups=re.findall(r'\(([^()]{1,180})\)',text)
        if len(groups)!=1:return None
        group=folded(groups[0]);negative=list(negation.finditer(group))
        if len(negative)>1:return None
        words={w for w in _words(group)-fillers if len(w)>=3}
        return bool(negative),words
    for citation in citations:
        related=[c for c in claims if citation.chunk_id in c.citation_ids]
        source=next((r for r in results if r.chunk_id==citation.chunk_id),None)
        if source is None or not related or any(c.status!='supported' or c.citation_ids!=(citation.chunk_id,) for c in related):continue
        for body,table in _prose_runs(source):
            for quoted,parent in _closed_items(body,leaf_only=False):
                if not all(_compact(c.text) in _compact(parent) for c in related):continue
                children=[item for _,item in _closed_items(quoted)]
                definitions=[]
                for item in children:
                    match=re.match(r'^([^:\n]{3,80}):\s*(.+)',item,re.S)
                    if match:definitions.append((match[1],match[2],item))
                anchors=[d for d in definitions if all(_compact(c.text) in _compact(d[1]) for c in related)]
                if len(anchors)!=1:continue
                label,anchor,_item=anchors[0];arguments=variables(anchor);scope=predicate(anchor)
                terms=_words(label)-{'hoc','phan','module','course','subject','relation','dinh','nghia'}
                shared=terms&_words(question)
                if (len(arguments)<2 or scope is None or scope[0] or not scope[1]
                        or not (len(shared)>=2 or any(len(w)>=5 for w in shared))):continue
                contrasts=[]
                for other_label,other,item in definitions:
                    opposite=predicate(other)
                    if (other_label!=label and variables(other)==arguments and opposite is not None
                            and opposite[0] and scope[1]&opposite[1]):
                        contrasts.append(item)
                if len(contrasts)!=1:continue
                text=' '.join(contrasts[0].split())
                # Lexical coverage cannot establish a definition contrast:
                # opposite qualifiers can otherwise share nearly every word.
                # Resolve all alternatives before checking for an exact repeat.
                if _compact(text) in _compact(answer):continue
                vietnamese=bool(re.search(r'[ăâđêôơưáàảãạấầẩẫậắằẳẵặếềểễệốồổỗộớờởỡợứừửữự]',text,re.I))
                if vietnamese!=language.startswith('vi'):continue
                quote=_policy_quote(table,quoted) if table is not None else quoted
                if not quote:continue
                updated=tuple(replace(c,quote=quote) if c.chunk_id==citation.chunk_id else c for c in citations)
                identities={c.claim_id for c in claims};index=1
                while 'definition_contrast_'+str(index) in identities:index+=1
                extra={'claim_id':'definition_contrast_'+str(index),'text':text,'citation_ids':[citation.chunk_id]}
                prefix='Distinct definition in the same source' if language.startswith('en') else 'Phân biệt thuật ngữ trong cùng nguồn'
                candidates.append((answer+'\n\n'+prefix+': '+text,updated,[extra]))
    return candidates[0] if len(candidates)==1 else None


def complete_policy_context(question, answer, claims, citations, results, language):
    if explicit_comparison_request(question):
        return comparison_permission_result_context(question,answer,claims,citations,results,language)
    if re.search(
            r'\b(?:chi (?:can|muon)|only|do not add|khong can|khong neu|dung neu)\b', folded(question)):
        return None
    primary = (closed_obligation_context(question, answer, claims, citations, results, language)
            or policy_item_context(question, answer, claims, citations, results, language)
            or application_checklist_context(question, answer, claims, citations, results, language)
            or verified_field_context(question, answer, claims, citations, language)
            or definition_contrast_context(question,answer,claims,citations,results,language)
            or grade_family_context(question, answer, claims, citations, language))
    scope = criterion_scope_context(question, answer, claims, citations, results, language)
    if primary is None: return scope
    if scope is None: return primary
    # A restored leaf rule must not suppress the independently proved reminder
    # that its parent contains other criteria. Preserve both only when the
    # parent citation still contains every existing literal source proof.
    parent = {citation.chunk_id: citation for citation in scope[1]}
    if (set(parent) == {citation.chunk_id for citation in primary[1]}
            and all(_compact(citation.quote) in _compact(parent[citation.chunk_id].quote)
                    for citation in primary[1])):
        expanded = primary[0] + scope[0][len(answer):]
        if len(expanded) <= 1600:
            return expanded, scope[1], [*primary[2], *scope[2]]
    return primary
