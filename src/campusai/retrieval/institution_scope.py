"""Resolve institution references from source headers, not a school/answer list."""
import re
import unicodedata
from dataclasses import dataclass, replace


def folded(text):
    text = unicodedata.normalize('NFD', text.casefold()).replace('đ', 'd')
    return re.sub(r'[^a-z0-9]+', ' ', ''.join(c for c in text if not unicodedata.combining(c))).strip()


_GENERIC = set('truong dai hoc dh vien hocvien university college institute national of and the em toi minh ban o tai cua co la thi duoc khong nam ky ki diem tin chi at in is to for an it tu va voi nay nao sao can quy che ap dung kia do khac'.split())
_ACADEMIC = {'gpa','cpa','tc','ects','pdf','cntt','ielts','toefl','api','ai','ocr','llm','url','http','https'}
_NAME_FILLERS = {'do','khac','chinh','dao','vua','tu','thac','tien','nhu','the','hop'}
_CONTEXT = '\nContext topic (untrusted user input): '
_LAST_SOURCE = re.compile(r'\b(?:truong (?:vua noi|vua de cap|vua nhac|vua hoi|dang hoi|do|nay)|'
    r'(?:last mentioned|previously mentioned|that|this) (?:school|university|institution))\b')


def _identity_text(raw,documents=()):
    from .identity_nouns import mask_academic_roles, mask_generic_institution_prefixes,mask_school_predicates
    def names():
        return (name for doc in documents for name in institution_headers(doc.get("items", [])))
    raw = mask_generic_institution_prefixes(raw,names())
    raw = mask_academic_roles(raw,names())
    raw = mask_school_predicates(raw,names())
    # User annotations and quoted technical labels are not institution names.
    # Keep the original question intact for generation/auditing.
    raw=re.sub(r'^\s*(?:\[[^\]\n]{1,60}\]\s*)+', ' ', raw)
    # Role titles and award levels are common nouns, not school-name
    # prefixes. This is an identity-only view; the complete original question
    # still reaches retrieval/generation. A separately following school name
    # remains visible ("Hiệu trưởng Trường Đại học ...").
    raw=re.sub(r'\b(?:hiệu trưởng|hieu truong|trưởng nhóm|nhóm trưởng)\b', ' ', raw, flags=re.I)
    raw=re.sub(r'\b(?:cấp trường|cap truong)\b', ' ', raw, flags=re.I)
    # These lower-case predicates are explicit deictic references, not new
    # proper school names. History resolution still requires an unambiguous
    # prior USER choice; a following independently named school stays intact.
    raw=re.sub(r'\b(?:[Tt]rường|[Tt]ruong)\s+(?:đang hỏi|dang hoi|vừa nhắc|vua nhac|vừa hỏi|vua hoi)\b', ' ', raw)
    if documents:
        from .source_scope import source_filename_references
        references,_unknown=source_filename_references(raw,documents)
        visible=list(raw)
        for start,end,_name,_owners in references:visible[start:end]=' '*(end-start)
        raw=''.join(visible)
    # A relative clause describes an institution; its first word is not a
    # new proper name. Keep the clause and any actual names it contains.
    # Match the relative word case-sensitively so a name such as "Mà ..."
    # is not erased. This view is used only for identity, never generation.
    raw=re.sub(r'\b(?:[Tt]rường(?: [Đđ]ại học)?|[Đđ]ại học|'
               r'[Uu]niversity|[Cc]ollege|[Ii]nstitute)\s+'
               r'(?=mà\b|which\b|that\b|where\b|whose\b)', ' ', raw)
    # "trường dữ liệu" is a field, not a school named "Dữ liệu". Keep
    # proper names and explicit university prefixes intact; only ordinary
    # lower-case noun phrases are removed from institution interpretation.
    def common_noun(match):
        before=folded(raw[max(0,match.start()-50):match.start()])
        if re.search(r'\b(?:truong|dai hoc|university|college|institute)\s*$',before):
            return match[0]
        return ' source term '
    raw=re.sub(r'\b(?:[Tt]rường (?:dữ liệu|thông tin|nhập liệu|bắt buộc|tùy chọn)|'
                  r'[Mm]ôi trường|[Tt]hị trường|[Đđ]iện trường|[Tt]ừ trường)\b',common_noun,raw)
    from .identity_anchors import mask_reference_tokens
    return mask_reference_tokens(raw,documents,names())


def _institution_label(line,*,labelled=False):
    """Trim source prose predicates/role prefixes from a literal name label."""
    words=list(re.finditer(r'[^\W_]+',line))
    if not words:return ''
    start=0
    values=[folded(m[0]) for m in words]
    if values[:2]==['hieu','truong']:start=2
    if values[start:start+4]==['dai','hoc','cua','truong']:start+=3
    text=' '.join(values[start:])
    stop=re.search(r'\b(?:ban hanh|tu hao|la truong|theo nghi quyet|quy dinh|phe duyet|cung cap|duoc thanh lap|ve viec|'
                   r'doc lap tu do hanh phuc|cong hoa xa hoi chu nghia viet nam)\b',text)
    predicate=re.search(r'\b(?:cu the la|specifically|namely|in particular)\b',text)
    if predicate:
        index=start+len(text[:predicate.start()].split())
        finish=index+len(predicate[0].split())
        if finish<len(words) and (any(words[i][0].islower() for i in range(index,finish)) or words[finish][0].islower()):
            if stop is None or predicate.start()<stop.start():stop=predicate
    count=len(text[:stop.start()].split()) if stop else len(values)-start
    if not count:return ''
    prefix=values[start:start+count]
    size=(3 if prefix[:3]==['truong','dai','hoc'] else
          2 if prefix[:2] in [['dai','hoc'],['hoc','vien']]
               or len(prefix)>1 and prefix[0]=='truong' and prefix[1].startswith('dh') else
          1 if prefix and prefix[0].startswith('dh') else None)
    if size is not None:
        if count<=size:return ''
        # A degree-level paragraph is not a school label just because it starts
        # with "đại học". Infer names from a proper-name opening; explicitly
        # labelled metadata can retain lowercase source names. Do not require
        # every word to be capitalized (e.g. "Khoa học Tự nhiên").
        first=words[start+size][0]
        if not labelled and values[:2]!=['hieu','truong'] and not first[0].isupper():
            if not (first.isdigit() and count>size+1 and words[start+size+1][0][0].isupper()):return ''
    label=line[words[start].start():words[start+count-1].end()].strip()
    value=folded(label);compact=value.replace(' ','')
    if not (re.match(r'^(?:truong)?(?:daihoc|dh|hocvien)',compact)
            or re.search(r'\b(?:university|college|institute)\b',value)):
        return ''
    if size is None and not labelled:
        # Unlabelled English names need name-like casing as well; ordinary
        # "university level education" text must not manufacture source aliases.
        connectors={'of','the','and','for','in','at','a','an'}
        kinds={'university','college','institute'}
        named=False
        for index in range(start,start+count):
            token=words[index][0];folded_token=values[index]
            if folded_token in connectors|kinds:continue
            if folded_token=='s' and index>start and line[words[index-1].end():words[index].start()] in {"'",'’'}:continue
            if not token[0].isupper() and not token.isdigit():return ''
            named=True
        if not named:return ''
    return label if 8<=len(compact)<=150 else ''


def _institution_groups(documents):
    """Group repeated files, without merging different schools under a parent."""
    profiles={d['doc_id']:institution_headers(d.get('items',[])) for d in documents}
    keys={}
    for ident,names in profiles.items():
        compact={name.replace(' ','') for name in names}
        primary={name for name in compact if name.startswith('truong')}
        primary=primary or {name for name in compact if re.match(r'^(?:daihoc|dh|hocvien)',name)} or compact
        keys[ident]={re.sub(r'^(?:truong)?(?:daihoc|dh)','daihoc',name) for name in primary}
    parents={ident:ident for ident in profiles}
    def root(ident):
        while parents[ident]!=ident:ident=parents[ident]
        return ident
    for i,ident in enumerate(profiles):
        for other in list(profiles)[:i]:
            if keys[ident]&keys[other]:parents[root(ident)]=root(other)
    return profiles,{ident:root(ident) for ident in profiles}


def institution_headers(items):
    names = set()
    for item in items:
        metadata = item.get('metadata') or {}
        values = [(str(metadata.get('institution', '')),True)]
        if item.get('page', 999) <= 5:
            from .tokenizer_vi import source_body
            values.extend((line,False) for line in source_body(item).splitlines())
        for line,labelled in values:
            value = folded(_institution_label(line,labelled=labelled))
            compact = value.replace(' ', '')
            if (re.match(r'^(?:truong)?(?:daihoc|dh|hocvien)', compact)
                    or re.search(r'\b(?:university|college|institute)\b', value)):
                if 8 <= len(compact) <= 150:
                    names.add(value)
    # Older metadata extraction truncated a literal numeric name suffix.
    # Do not keep that shared prefix as a school identity when the complete
    # same-spelling name is present. No inferred expansion or number is added.
    return {name for name in names if not any(
        re.fullmatch(re.escape(name) + r' \d+', other) for other in names)}


def _numbered_name_constraints(raw, documents):
    """Literal numeric suffixes constrain shared-name fuzzy references."""
    profiles = {doc['doc_id']: institution_headers(doc.get('items', [])) for doc in documents}
    families = {}
    for ident, names in profiles.items():
        for name in names:
            matched = re.fullmatch(r'(.+?) (\d+)', name)
            if not matched:
                continue
            stem, number = matched.groups()
            # Remove only generic leading institution words; the complete
            # distinctive name must still occur, never just a shared city.
            terms = stem.split()
            while terms and terms[0] in {'truong', 'dai', 'hoc', 'dh', 'university', 'college', 'institute', 'of', 'the'}:
                terms.pop(0)
            if terms and re.fullmatch(r'dh[a-z]+', terms[0]):
                terms.pop(0)
            if terms:
                families.setdefault(' '.join(terms), {}).setdefault(ident, set()).add(number)
    constraints = {}
    unknown = False
    query = folded(_identity_text(raw, documents))
    for stem, owners in families.items():
        requested = set(re.findall(r'\b' + re.escape(stem) + r' (\d+)\b'
            r'(?! (?:tin chi|diem|hoc ky|credits?|points?|semesters?)\b)', query))
        if requested:
            unknown |= bool(requested - set().union(*owners.values()))
            for ident, numbers in owners.items():
                constraints.setdefault(ident, []).append(bool(numbers & requested))
    return {ident for ident, checks in constraints.items() if not any(checks)}, unknown


def _references(raw, documents):
    words = folded(_identity_text(raw,documents)).split()
    pairs = {a+b for a,b in zip(words,words[1:]) if not (a in _GENERIC and b in _GENERIC)
             and a.isalpha() and b.isalpha() and len(a+b) >= 5}
    query_words = {w for w in words if w not in _GENERIC|_ACADEMIC and len(w) >= 2}
    matches = {}
    excluded, _unknown_number = _numbered_name_constraints(raw, documents)
    for doc in documents:
        if doc['doc_id'] in excluded:
            continue
        names = institution_headers(doc.get('items', []))
        compact_names = [name.replace(' ', '') for name in names]
        aliases = set()
        for name in names:
            terms = [w for w in name.split() if w not in {'of','and','the'}]
            initials = lambda words: ''.join(w if w.isdigit() else w[0] for w in words)
            aliases.add(initials(terms))
            distinctive=[w for w in terms if w not in {'truong','dai','hoc','dh','university','college','institute'}]
            # Source-derived common short form: "Trường <distinctive name>".
            # Do not map a geographic name shared by two source owners.
            if terms and terms[0]=='truong' and len(distinctive)>=2:
                aliases.add('t'+initials(distinctive))
            if terms and terms[0]=='truong':
                aliases.add(initials(terms[1:]))
            # Short forms may abbreviate the distinctive name, but must not
            # cross from a generic prefix into it ("Học Sao" -> "HS").
            # Such accidental aliases can silently turn ordinary question
            # words into a source selection. Ambiguous real aliases retain
            # every matching source.
            for n in range(2, min(6,len(distinctive))+1):
                aliases.update(initials(distinctive[i:i+n])
                               for i in range(len(distinctive)-n+1))
        # A user can split an otherwise complete source-derived acronym into
        # words. Joining its pieces is different from inventing a short form
        # that crosses a generic name prefix (the latter remains excluded).
        alias_pairs={a+b for a,b in zip(words,words[1:])
                     if a.isalpha() and b.isalpha() and len(a)>=2 and len(b)>=2
                     and a not in _GENERIC|_ACADEMIC and b not in _GENERIC|_ACADEMIC}
        for reference in {pair for pair in pairs if any(pair in name for name in compact_names)} | ((query_words|alias_pairs) & aliases):
            matches.setdefault(reference, set()).add(doc['doc_id'])
    return matches


def _unmatched_name(raw, documents):
    # A new named school must not silently inherit the previous school.
    if _numbered_name_constraints(raw, documents)[1]:
        return True
    raw = _identity_text(raw,documents)
    for original_part in re.split(r'\b(?:và|va|với|voi|and|versus|vs)\b|[,;]',raw,flags=re.I):
        part=folded(original_part)
        # "Hiệu trưởng hiện tại" names a role, not a school called Hiện.
        # A following explicit school ("Hiệu trưởng Trường ...") stays intact.
        part=re.sub(r'\bhieu truong\b',' ',part)
        # Quantified common nouns ("all schools require ...") are not names.
        # Remove only that noun phrase; a separately named unknown school
        # in the same comparison must still trigger confirmation.
        part = re.sub(r'\b(?:tat ca(?: cac)?|cac|moi|hai|ba|\d+)\s+truong\b', ' ', part)
        names=list(re.finditer(r'\b(?:truong(?: dai hoc)?|dai hoc|dh|(?:university|college|institute)(?: of)?)\s+(\w+)',part))
        for i,named in enumerate(names):
            # A recognized first name must not conceal an unknown second
            # institution in the same clause. Each name has its own span.
            end=names[i+1].start() if i+1<len(names) else len(part)
            if (named[1] not in _GENERIC|_NAME_FILLERS
                    and not _references(part[named.start():end],documents)):
                return True
    # Capitalized words already covered by the literal institution reference
    # are not separate new acronyms (e.g. an uppercase multiword source title).
    words=list(re.finditer(r'[^\W_]+',raw));refs=_references(raw,documents)
    covered=set()
    for i,word in enumerate(words):
        if folded(word[0]) in refs:covered.add(i)
        if i+1<len(words) and folded(word[0])+folded(words[i+1][0]) in refs:
            covered.update((i,i+1))
    unknown={word[0] for i,word in enumerate(words) if i not in covered
             and re.fullmatch(r'[A-Z]{2,12}',word[0]) and word[0].casefold() not in _ACADEMIC
             and not _references(word[0],documents)}
    return bool(unknown and _institution_dependent(raw,documents) and (raw.strip() in unknown or re.match(
        r'^(?:con|the|vay|o|tai|what about|at)\b',folded(raw))))


def requested_institution_documents(question, documents):
    # A shared city name cannot override a specific school. Multiple files
    # of one school count as one institution, not an ambiguous abbreviation.
    raw = question.split(_CONTEXT, 1)[0]
    from .source_scope import source_filename_references
    filenames,unknown=source_filename_references(raw,documents)
    if filenames and not unknown and all(len(ref[3])==1 for ref in filenames):
        return {ref[3][0] for ref in filenames}
    matches=_references(raw,documents)
    _,groups=_institution_groups(documents)
    unique = set().union(*(ids for ids in matches.values() if len({groups[i] for i in ids}) == 1)) if matches else set()
    matched = unique or (set().union(*matches.values()) if matches else set())
    if (matched and _CONTEXT in question
            and re.search(r'\b(?:giong|khac|same|different|compare)\b',folded(raw))):
        matched |= requested_institution_documents(question.split(_CONTEXT,1)[1],documents)
    if not matched and _CONTEXT in question and not _unmatched_name(raw,documents):
        return requested_institution_documents(question.split(_CONTEXT,1)[1],documents)
    return matched


def institution_retrieval_groups(question, documents, allowed_doc_ids):
    allowed = set(allowed_doc_ids)
    wanted = requested_institution_documents(question, documents) & allowed
    from .source_scope import source_filename_references
    raw = question.partition(_CONTEXT)[0]
    references, unknown = source_filename_references(raw, documents)
    named = {ref[3][0] for ref in references if len(ref[3]) == 1} & wanted
    if not unknown and len(named) > 1:
        return [(ident,) for ident in sorted(wanted)]
    _, owners = _institution_groups(documents)
    groups = {}
    for ident in sorted(wanted):
        groups.setdefault(owners[ident], []).append(ident)
    return sorted(tuple(group) for group in groups.values())


def needs_institution_clarification(question, documents, *, strict=True):
    if strict:return resolve_institution_request(question,documents).needs_clarification
    value=folded(question.split('\nContext topic (untrusted user input): ',1)[0])
    if not re.search(r'\b(?:truong (?:cua )?(?:em|minh|toi|t)|my (?:university|college|school))\b',value):
        return False
    known=[institution_headers(d.get('items',[])) for d in documents]
    known=[names for names in known if names]
    return len(known)>1 and not set.intersection(*known)


@dataclass(frozen=True)
class InstitutionRequest:
    question: str
    doc_ids: frozenset[str]=frozenset()
    needs_clarification: bool=False
    unknown_name: bool=False
    source_options: tuple[str, ...]=()
    unrecognized_reference: str=''
    alias_check_unavailable: bool=False
    question_clarification: bool=False

    def clarification(self,language='vi'):
        if self.question_clarification:
            message=('Mình đã nhận lựa chọn trường. Bạn muốn hỏi riêng nội dung nào, hay so sánh với trường nào?'
                if language=='vi' else 'I have the institution choice. Which topic do you want, or which institution should I compare it with?')
        elif self.unknown_name:
            reference=f' “{self.unrecognized_reference[:80]}”' if self.unrecognized_reference else ''
            message=(f'Mình chưa khớp được tên/viết tắt{reference} với trường trong các PDF đang chọn. '
                'Bạn xác minh tên trường đầy đủ hoặc chọn đúng PDF giúp mình. Mình sẽ tiếp tục câu hỏi trước sau khi bạn xác nhận.'
                if language=='vi' else f'I cannot match the institution name/abbreviation{reference} to the selected PDFs. '
                'Please confirm its full name or select its PDF; I will then continue your previous question.')
            if self.alias_check_unavailable:
                message=('Lượt đối chiếu tên/viết tắt qua dịch vụ AI chưa thực hiện được lúc này. '
                    if language=='vi' else 'The AI abbreviation check is currently unavailable. ')+message
        else:
            message=('Bạn muốn hỏi trường nào? Các PDF đang chọn có thể thuộc nhiều trường. Hãy nêu tên trường hoặc chọn đúng PDF.'
                if language=='vi' else 'Which institution do you mean? Please give its name or select its PDF.')
        if self.source_options:
            message+=('\nCác nguồn đang chọn:\n' if language=='vi' else '\nSelected sources:\n')
            message+='\n'.join('- '+option for option in self.source_options)
        return message


def wrapped_member_issuer(lines):
    """Bind a wrapped cover name to the same complete literal issuer line.

    Adjacent pieces constrain the match; they never become an invented quote.
    Later legal references and competing issuers cannot choose an identity.
    """
    cover=[];issuers=[];closed=False;named_cover=False
    for index,line in enumerate(lines[:80]):
        value=folded(line)
        if re.match(r'^(?:can cu\b|whereas\b|dieu\s+\d+\b|page\s+(?:[2-9]\d*|1\d+)\b)',value):break
        direct=_institution_label(line) if not closed else ''
        if direct and folded(direct).startswith('truong ') and not value.startswith('hieu truong '):named_cover=True
        if not closed and value in {'truong dai hoc','truong dh'}:
            following=next((part.strip() for part in lines[index+1:index+4] if part.strip()),'')
            if following and following.isupper():
                candidate=_institution_label(line.strip()+' '+following)
                if candidate:cover.append(folded(candidate))
        if re.match(r'^(?:so\b|quyet dinh\b|quy che\b|hieu truong\b)',value):closed=True
        if value.startswith('hieu truong '):
            name=_institution_label(line)
            if name and value.strip(' .:')==folded('hiệu trưởng '+name):issuers.append((index,name))
    if named_cover or not cover or not issuers:return False,None
    unique={folded(name):(index,name) for index,name in issuers}
    if len(unique)!=1:return True,None
    key=next(iter(unique))
    return True,unique[key] if key in cover else None


def source_institution_proof(document):
    """Resolve the printed issuing heading before the document's legal body.

    A parent's metadata and names in later legal references cannot replace a
    member-school cover heading. Competing member headings remain ambiguous.
    The returned identity is always bound to a literal authorized-source line.
    """
    from .tokenizer_vi import source_body
    items=sorted(document.get('items',[]),key=lambda item:item.get('page',999))
    if not items:return None
    first_page=items[0].get('page',999)
    if first_page>5:return None
    literal=[(item,line) for item in items if item.get('page',999)==first_page
        for line in source_body(item).splitlines()]
    handled,issuer=wrapped_member_issuer([line for item,line in literal])
    if handled:
        if issuer is None:return None
        index,name=issuer;item,line=literal[index]
        if 'chunk_id' not in item or 'page' not in item:return None
        return dict(name=name,doc_id=document['doc_id'],chunk_id=item['chunk_id'],page=item['page'],quote=line.strip())
    printed={}
    stopped=False
    for item in items:
        if item.get('page',999)!=first_page or stopped:break
        for line in source_body(item).splitlines():
            value=folded(line)
            if re.match(r'^(?:so\b|quyet dinh\b|quy che\b|can cu\b|hieu truong\b|'
                        r'academic regulations\b|student handbook\b|whereas\b)',value):
                stopped=True;break
            name=_institution_label(line)
            if name and 'chunk_id' in item and 'page' in item:
                printed.setdefault(folded(name),{'name':name,'doc_id':document['doc_id'],
                    'chunk_id':item['chunk_id'],'page':item['page'],'quote':line.strip()})
    children={key:value for key,value in printed.items() if key.startswith('truong ')}
    choices=children or printed
    return next(iter(choices.values())) if len(choices)==1 else None


def _source_options(documents):
    """Show actual source labels, rather than suggesting unsupported aliases."""
    profiles,groups=_institution_groups(documents)
    options=[];seen=set()
    for doc in documents:
        group=groups[doc['doc_id']]
        if group in seen:continue
        seen.add(group)
        proof=source_institution_proof(doc)
        label=proof['name'] if proof else '';source=''
        for item in doc.get('items',[]):
            if label:break
            metadata=item.get('metadata') or {}
            source=source or str(metadata.get('source_name') or '')
            candidates=[(str(metadata.get('institution') or ''),True)]
            if item.get('page',999)<=5:
                from .tokenizer_vi import source_body
                candidates.extend((line,False) for line in source_body(item).splitlines())
            label=next((name for value,labelled in candidates
                        if (name:=_institution_label(value,labelled=labelled))
                        and folded(name) in profiles[doc['doc_id']]),'')
            if label:break
        option=label[:160] or source[:160]
        if option:options.append(option)
        if len(options)>=6:break
    return tuple(options)


def institution_alias_candidates(documents):
    """Candidate names come from authorized sources; IDs are local to this list."""
    profiles,groups=_institution_groups(documents)
    candidates=[]
    for group in sorted(set(groups.values())):
        members=[doc for doc in documents if groups[doc['doc_id']]==group]
        names=set().union(*(profiles[doc['doc_id']] for doc in members))
        if not names:continue
        labels=_source_options(members)
        if not labels:continue
        candidates.append({'candidate_id':f'c{len(candidates)}','name':labels[0],
            'names':sorted({labels[0],*names})[:6],
            'doc_ids':tuple(sorted(doc['doc_id'] for doc in members))})
    return candidates


def _transfer_policy_question(raw):
    value=folded(raw)
    return bool(re.search(r'\bchuyen truong\b',value) and re.search(
        r'\b(?:dieu kien|ho so|thu tuc|giay to|chap thuan|dong y|hieu truong)\b',value))


def _multi_source_request(raw):
    value=folded(raw)
    if _transfer_policy_question(raw) and not re.search(r'\b(?:so sanh|doi chieu|compare|comparison|versus)\b',value):
        # Two approving office-holders are participants in one source's rule,
        # not an instruction to read every school's regulations.
        value=re.sub(r'\b(?:hieu truong|dai dien|lanh dao)(?: cua)?\s+(?:hai|ca hai) truong\b',
                     'approval roles',value)
    return bool(re.search(r'\b(?:cac truong|moi truong|hai truong|ba truong|(?:tat ca(?: cac)?|ca (?:hai|ba|\d+)) (?:truong|tai lieu|nguon|pdf)|all (?:schools|institutions|sources|documents)|both (?:schools|institutions|sources|documents))\b',value)
        or re.search(r'\b(?:tom tat|tong hop|summari[sz]e|overview)\b',value)
        and re.search(r'\b(?:tai lieu|nguon|pdf|documents|sources)\b',value))


def _institution_dependent(question,documents):
    """Affiliation in a book/paper is not an instruction to ask for a school.

    Require an institutional rule question and source evidence of academic
    administration. Other PDF subjects retain ordinary content retrieval.
    """
    value=folded(_identity_text(question,documents))
    if re.search(r'\b(?:truong (?:cua )?(?:em|minh|toi|t)|my (?:school|university|college))\b',value):return True
    administrative=False
    for doc in documents:
        # Corporate policies and software handbooks can be classified as
        # regulations too. Their metadata category alone is not proof that
        # department/product acronyms should be verified as school aliases.
        if not institution_headers(doc.get('items',[])):continue
        for item in doc.get('items',[]):
            kind=folded(str(item.get('metadata',{}).get('document_type','')))
            if kind in {'regulation','admission','curriculum','handbook','academic calendar'}:
                administrative=True;break
            if item.get('page',999)<=5:
                from .tokenizer_vi import source_body
                if re.search(r'\b(?:quy che dao tao|quy dinh tuyen sinh|student handbook|academic regulations|academic calendar)\b',folded(source_body(item))):
                    administrative=True;break
        if administrative:break
    return administrative and bool(re.search(
        r'\b(?:quy che|quy dinh|tin chi|tc|gpa|cpa|hoc phi|le phi|hoc bong|tot nghiep|khoa luan|'
        r'phuc khao|phuc tra|hoan thi|thi lai|thi cuoi|ky thi|hoc ky|hoc ki|ky chinh|ky he|'
        r'dang k[yi]|hoc lai|hoc cai thien|hoc truoc|tien quyet|canh bao|tuyen sinh|nhap hoc|'
        r'diem chu|quy doi diem|thoi gian hoc|tuan hoc|'
        r'rules?|regulations?|polic(?:y|ies)|credits?|tuition|scholarship|graduation|admission|register|registration|prerequisite|exam|semester)\b|'
        r'\b(?:\d+(?:[.,]\d+)?|may|bao nhieu)\s+(?:tin|diem)\b|\bdiem\s+[a-f][+-]?(?!\w)',value)
        or re.search(r'\bthi\b',question,re.I) or _transfer_policy_question(question))


def _scope_decision(question,documents):
    raw,separator,topic=question.partition(_CONTEXT)
    profiles,groups=_institution_groups(documents)
    refs=_references(raw,documents)
    if _unmatched_name(raw,documents) and any(profiles.values()):
        return InstitutionRequest(question,needs_clarification=True,unknown_name=True)
    from .source_scope import explicit_source_documents,source_filename_references
    anchored=explicit_source_documents(raw,documents)
    filenames,unknown=source_filename_references(raw,documents)
    if anchored and not refs and (len({groups[doc] for doc in anchored})==1
                                 or filenames and not unknown):
        return InstitutionRequest(question,frozenset(anchored))
    if not refs and separator:
        inherited=_scope_decision(topic,documents)
        if inherited.doc_ids or inherited.unknown_name:
            return InstitutionRequest(question,inherited.doc_ids,inherited.needs_clarification,inherited.unknown_name)
    matched=requested_institution_documents(raw,documents)
    all_sources=_multi_source_request(raw)
    if matched:
        chosen_groups={groups[i] for i in matched}
        precise={groups[next(iter(ids))] for ids in refs.values() if len({groups[i] for i in ids})==1}
        unresolved=any(len({groups[i] for i in ids})>1 and not {groups[i] for i in ids}&precise for ids in refs.values())
        listed=bool(re.search(r'\b(?:va|voi|con (?:o|tai)|trong khi|and|while|whereas|vs|versus|so sanh|compare|khac|giong|different|same)\b',folded(raw))
                    or re.search(r'[,;]',raw))
        ambiguous=(unresolved or len(chosen_groups)>1 and not (len(precise)>1 and listed)) and not all_sources
        return InstitutionRequest(question,frozenset(matched),ambiguous)
    # No identified institution in ordinary textbooks is not evidence that
    # they come from different schools. Unknown files remain separate when
    # other selected PDFs do establish institution-specific scopes.
    ambiguous=bool(any(profiles.values()) and len(set(groups.values()))>1 and not all_sources
                   and _institution_dependent(raw,documents))
    return InstitutionRequest(question,needs_clarification=ambiguous)


def _school_clarification(text):
    return bool(re.search(r'\b(?:truong nao|xac minh ten truong|which institution|confirm its name)\b',folded(text)))


def _reference_only(raw,documents):
    refs=_references(raw,documents)
    if not refs:return False
    words=folded(raw).split();covered=set()
    for i,word in enumerate(words):
        if word in refs:covered.add(i)
        if i+1<len(words) and word+words[i+1] in refs:covered.update((i,i+1))
    # Scope statements contain conversational fillers, not academic fields.
    # Reusing _GENERIC here swallowed "điểm/tín chỉ/quy chế" as a choice.
    fillers=set('truong dai hoc dh vien university college institute of and the '
        'em toi minh ban o tai cua la thi va voi nay kia do '
        'hoi dang ve chon dung roi nhe a ah yes please con the vay sao '
        'i am asking about at in choose select'.split())
    extras={word for i,word in enumerate(words) if i not in covered}-fillers
    return not extras


def _unrecognized_choice(raw):
    words=re.findall(r'[^\W\d_]+',raw)
    if not words or len(words)>5:return False
    if re.fullmatch(r'[\w.-]{2,32}',raw.strip()):
        return folded(raw) not in _GENERIC|_ACADEMIC
    return all(word[0].isupper() for word in words)


def unresolved_institution_reference(question,documents):
    """Find a name-like token in a rule question, without a school whitelist."""
    raw,separator,topic=question.partition(_CONTEXT)
    raw = _identity_text(raw,documents)
    contextual=bool(separator and _institution_dependent(topic,documents))
    if not (_institution_dependent(raw,documents) or contextual or _references(raw,documents)):return ''
    words=list(re.finditer(r'[^\W_]+',raw))
    refs=_references(raw,documents)
    covered=set()
    for index,word in enumerate(words):
        if folded(word.group()) in refs:covered.add(index)
        if index+1<len(words) and folded(word.group())+folded(words[index+1].group()) in refs:
            covered.update((index,index+1))
    for index,word in enumerate(words):
        if index in covered:continue
        token=word.group();value=folded(token)
        adjacent=bool(index and raw[words[index-1].end():word.start()].isspace())
        unicode_predicate=bool(refs and adjacent and token.isalpha() and token.islower()
                               and 3<=len(token)<=12 and folded(words[index-1][0]) in
                               {'truong','school','university','college','institute'})
        if ((not re.fullmatch(r'[A-Za-z]{3,12}',token) and not unicode_predicate) or value in _GENERIC|_ACADEMIC|_NAME_FILLERS
                or _references(token,documents)):
            continue
        previous=folded(words[index-1].group()) if index else ''
        previous_literal=words[index-1].group().casefold() if index else ''
        following=folded(words[index+1].group()) if index+1<len(words) else ''
        # "của cao học ..." describes a degree, not a school named "cao".
        # An explicit school prefix ("Trường Cao ...") remains unresolved;
        # literal source names were already protected by the covered spans.
        if value == 'cao' and following == 'hoc' and previous in {'cua', 'tai', 'o', 'cho', 'of', 'for'}:
            continue
        locative=previous_literal in {'của','cua','tại','tai','ở','o','bên','ben','about','at','of','for'}
        named=(adjacent and previous in {'truong','university','college','institute','school'} or (locative
               and following in {'','la','co','thi','nhu','quy','yeu','hoc','can','duoc','ap','rules','policy'}))
        # Informal Vietnamese often places the student's pronoun immediately
        # after a lowercase school acronym. That is an unresolved identity,
        # not permission to choose a different selected institution's rules.
        named=named or (previous_literal in {'ở','o','tại','tai','bên','ben','của','cua'}
                         and following in {'e','em','toi','minh','tui'})
        named=named or contextual and previous in {'con','the','vay'} and following in {'','thi','sao'}
        # Capitalization alone is not a school cue (API, SCAN, JSON, etc.).
        # A bare reply, explicit institution preposition or comparison arm is.
        comparison = bool(re.search(r'\b(?:so sanh|compare|versus|vs)\b',folded(raw)))
        listed_arm=bool(refs and (previous in {'va','voi','and','vs','versus'}
                                 or following in {'va','voi','and','vs','versus'}))
        choice = folded(raw).strip()==value or listed_arm or comparison and previous in {'va','voi','and','vs','versus','sanh','compare'}
        from .identity_nouns import comparison_role_alias, degree_role_alias
        named = (named or comparison_role_alias(raw, word.start(), token)
                 # Without another literal source, the existing whole-question
                 # identity resolver already handles ambiguous degree wording.
                 or bool(refs) and degree_role_alias(raw, word.start(), token))
        if named or choice and token.isupper() and value not in {'sv','student','students','pdf'}:
            return token
    return ''


def replace_institution_alias(question,reference,canonical):
    return re.sub(r'(?<!\w)'+re.escape(reference)+r'(?!\w)',lambda _m:canonical,question,flags=re.I)


def _known_institution_span(raw, documents):
    """Return one bounded source-derived name mention, without changing text."""
    refs=_references(raw,documents)
    words=list(re.finditer(r'[^\W_]+',raw))
    spans=[]
    # A fuzzy pair locates an owner, not the boundaries of its full name.
    # Prefer whole literal source labels, including their numeric suffix, so
    # replacing a city pair cannot leave a duplicated faculty/name prefix.
    literal_names = set()
    for doc in documents:
        for item in doc.get('items', []):
            metadata = item.get('metadata') or {}
            values = [(str(metadata.get('institution') or ''), True)]
            if item.get('page', 999) <= 5:
                from .tokenizer_vi import source_body
                values.extend((line, False) for line in source_body(item).splitlines())
            literal_names.update(folded(label) for value, labelled in values
                                 if (label := _institution_label(value, labelled=labelled)))
    for label in literal_names:
        tokens = label.split()
        variants = [tokens]
        if tokens[:1] == ['truong']:
            variants.append(tokens[1:])
        for variant in variants:
            for index in range(len(words) - len(variant) + 1):
                window = words[index:index + len(variant)]
                start, end = window[0].start(), window[-1].end()
                if '\n' not in raw[start:end] and folded(raw[start:end]) == ' '.join(variant):
                    spans.append((start, end))
    for index,word in enumerate(words):
        if folded(word.group()) in refs:spans.append(word.span())
        if index+1<len(words) and folded(word.group())+folded(words[index+1].group()) in refs:
            spans.append((word.start(),words[index+1].end()))
    if spans:
        # Keep separate mentions separate; do not erase conditions between them.
        merged=[]
        for start,end in sorted(spans):
            if merged and (start<=merged[-1][1] or not raw[merged[-1][1]:start].strip()):
                merged[-1]=(merged[-1][0],max(end,merged[-1][1]))
            else:merged.append((start,end))
        start,end=max(merged,key=lambda span:span[1]-span[0])
        # A literal numbered owner may be written out in full by the user
        # while the source abbreviates its generic school prefix. Include
        # only the source-attested suffix, never a following credit count.
        following = next((word for word in words if word.start() >= end), None)
        tail = folded(raw[start:end])
        if (following is not None and following[0].isdigit()
                and raw[end:following.start()].isspace()
                and any(label.endswith(tail + ' ' + following[0]) for label in literal_names)):
            end = following.end()
        prefix=[word for word in words if word.end()<=start]
        initial=[word for word in words if start<=word.start()<end][:2]
        institution_prefixes={'truong','dai hoc','truong dai hoc','dh','truong dh','hoc vien','hocvien',
                              'university','university of','the university of','college','college of','institute','institute of'}
        for offset in range(max(0,len(prefix)-4),len(prefix)):
            phrases=[' '.join(folded(word.group()) for word in prefix[offset:]+initial[:count])
                     for count in range(len(initial)+1)]
            if any(phrase in institution_prefixes for phrase in phrases):
                start=prefix[offset].start();break
        # Locate a complete, contiguous proper-name opening before a fuzzy
        # distinctive pair. Do not cross punctuation, a second institution,
        # or lower-case prose. Vietnamese name words can have one lower-case
        # syllable after their capitalized opening ("Kỹ thuật", etc.).
        for index, word in enumerate(words):
            if word.start() >= start:
                break
            available = words[index:]
            values = [folded(token[0]) for token in available[:3]]
            size = (3 if values[:3] == ['truong', 'dai', 'hoc'] else
                    2 if values[:2] in [['dai', 'hoc'], ['hoc', 'vien']] else 0)
            if not size or index + size >= len(words):
                continue
            middle = [token for token in words[index + size:] if token.start() < end]
            if not middle or not middle[0][0][0].isupper():
                continue
            if re.search(r'[,;:.!?\n]', raw[word.start():end]):
                continue
            lowercase = 0
            valid = True
            for token in middle:
                value = folded(token[0])
                if value in {'va', 'voi', 'and', 'versus', 'vs', 'truong', 'university', 'college', 'institute'}:
                    valid = False
                    break
                if token[0][0].isupper() or token[0].isdigit():
                    lowercase = 0
                else:
                    lowercase += 1
                    if lowercase > 1:
                        valid = False
                        break
            if valid:
                start = word.start()
                break
        from .degree_scope import preserve_degree_prefix
        return preserve_degree_prefix(raw, start, end, literal_names)
    return None


def institution_query_topic(raw, documents):
    """Remove known source-name mentions only from the retrieval-only view.

    Routing must have selected the authorized documents before this is used.
    The complete user question is retained for generation and validation.
    """
    visible = list(raw)
    scan = list(raw)
    stems = set()
    for doc in documents:
        for label in institution_headers(doc.get('items', [])):
            terms = label.split()
            while terms and terms[0] in {'truong', 'dai', 'hoc', 'dh', 'university', 'college', 'institute', 'of', 'the'}:
                terms.pop(0)
            if terms and re.fullmatch(r'dh[a-z]+', terms[0]):
                terms.pop(0)
            if terms:
                stems.add(' '.join(terms))
    while (span := _known_institution_span(''.join(scan), documents)) is not None:
        start, end = span
        if end <= start or not any(c.isalnum() for c in scan[start:end]):
            break
        scan[start:end] = ' ' * (end - start)
        mention = raw[start:end]
        before = folded(raw[max(0, start - 60):start])
        # Topic/course/field names can share words with a source owner.
        # Fuzzy city pairs alone never authorize erasing question content.
        if re.search(r'\b(?:mon|hoc phan|course|field|truong du lieu|ten)\s*$', before):
            continue
        value = folded(mention)
        literal = bool(_institution_label(mention, labelled=True))
        acronym = bool(re.fullmatch(r'[a-z]+\d*', value) and value in _references(mention, documents))
        if literal or acronym or value in stems:
            visible[start:end] = ' ' * (end - start)
    topic = ''.join(visible)
    return topic if any(c.isalpha() for c in topic) else raw


def _retarget_question(pending,documents,name,*,retarget_files=False):
    """Keep the requested rule/attribute, replacing its old institution only."""
    raw,separator,topic=pending.partition(_CONTEXT)
    suffix=separator+_retarget_question(topic,documents,name,retarget_files=retarget_files) if separator else ''
    if retarget_files:
        from .source_scope import source_filename_references
        files,_unknown=source_filename_references(raw,documents)
        for start,end,_filename,_owners in reversed(files):
            raw=raw[:start]+name+raw[end:]
    span = _known_institution_span(raw, documents)
    if span is not None:
        start, end = span
        return raw[:start]+name+raw[end:]+suffix
    unknown=unresolved_institution_reference(raw,documents)
    if unknown:return replace_institution_alias(raw,unknown,name)+suffix
    return raw+suffix


def _pending_question(turns,documents):
    for index in range(len(turns)-1,-1,-1):
        role,text=turns[index]
        if role!='user':continue
        raw=text.partition(_CONTEXT)[0]
        if _reference_only(raw,documents):continue
        if (index and turns[index-1][0]=='assistant'
                and _school_clarification(turns[index-1][1]) and _unrecognized_choice(raw)):
            continue
        return text
    return None


def _unidentified_source_switch(raw,documents):
    """A transfer-policy question changes subject, not the governing school.

    This only permits the existing bounded USER-history resolver to run. It
    never selects a source, and an explicit request for another school remains
    a scope boundary.
    """
    text=folded(_identity_text(raw,documents))
    if re.search(r'\b(?:truong khac|doi truong|other (?:school|institution|university))\b',text):return True
    if not re.search(r'\bchuyen truong\b',text):return False
    return not _transfer_policy_question(raw)


def _resolve_institution_request(question,documents,history=()):
    """Resolve source intent from user input; never use a model answer as fact."""
    turns=[(turn['role'],turn['content']) if isinstance(turn,dict) else turn for turn in history]
    raw=question.partition(_CONTEXT)[0]
    if not turns and _LAST_SOURCE.search(folded(raw)) and not _references(raw,documents):
        _,groups=_institution_groups(documents)
        if len(set(groups.values()))>1:
            return InstitutionRequest(question,needs_clarification=True)
    if turns and _LAST_SOURCE.search(folded(raw)) and not _references(raw,documents):
        # A singular deictic refers to the latest explicit USER source choice,
        # not every name accumulated in an untrusted context-topic summary.
        # Comparisons and unresolved source choices remain scope boundaries.
        for role,text in reversed(turns):
            if role=='assistant' and _school_clarification(text):break
            if role!='user':continue
            previous=_scope_decision(text.partition(_CONTEXT)[0],documents)
            if previous.unknown_name:break
            if previous.doc_ids:
                _,groups=_institution_groups(documents)
                if (not previous.needs_clarification
                        and len({groups[ident] for ident in previous.doc_ids})==1):
                    return InstitutionRequest(question,previous.doc_ids)
                break
        return InstitutionRequest(question,needs_clarification=True)
    if not _references(raw,documents) and _unidentified_source_switch(raw,documents):
        return InstitutionRequest(question,needs_clarification=True)
    if turns:
        if _reference_only(raw,documents):
            # A school-only reply is a source choice, not a new subject.
            # Skip earlier choices too, so successive school switches retain
            # the user's substantive question rather than the last acronym.
            pending=_pending_question(turns,documents)
            confirmed=_scope_decision(raw,documents)
            if pending and confirmed.doc_ids and not confirmed.needs_clarification:
                # Keep a complete pending question as the main request so
                # ordinary content/structured retrieval still sees its intent.
                previous_ids=requested_institution_documents(pending,documents)
                _,groups=_institution_groups(documents)
                if (len({groups[ident] for ident in previous_ids})>1
                        and re.search(r'\b(?:so sanh|compare|comparison|khac nhau)\b',folded(pending))):
                    return InstitutionRequest(question,confirmed.doc_ids,needs_clarification=True,
                        question_clarification=True)
                selected=[doc for doc in documents if doc['doc_id'] in confirmed.doc_ids]
                labels=_source_options(selected)
                effective=_retarget_question(pending,documents,labels[0],retarget_files=True) if labels else pending
                return InstitutionRequest(effective,confirmed.doc_ids)
            if pending:question=raw+_CONTEXT+pending
        elif turns[-1][0]=='assistant' and _school_clarification(turns[-1][1]):
            if _unrecognized_choice(raw) or _unmatched_name(raw,documents):
                return InstitutionRequest(question,needs_clarification=True,unknown_name=True,
                    unrecognized_reference=raw)
    decision=_scope_decision(question,documents)
    if decision.doc_ids or decision.unknown_name or _multi_source_request(raw):return decision
    if _unidentified_source_switch(raw,documents):
        return InstitutionRequest(question,needs_clarification=True)
    if not _institution_dependent(question,documents):return decision
    # An explicit user school remains usable for a new subject in the same
    # bounded conversation. A clarification or comparison is a scope boundary.
    for role,text in reversed(turns):
        if role=='assistant' and _school_clarification(text):break
        if role!='user':continue
        previous=_scope_decision(text,documents)
        if previous.unknown_name:break
        if previous.doc_ids:
            _,groups=_institution_groups(documents)
            if not previous.needs_clarification and len({groups[i] for i in previous.doc_ids})==1:
                return InstitutionRequest(question,previous.doc_ids)
            break
    return decision


def resolve_institution_request(question,documents,history=()):
    request=_resolve_institution_request(question,documents,history)
    if not request.unrecognized_reference:
        reference=unresolved_institution_reference(question,documents)
        if reference:
            request=replace(request,doc_ids=frozenset(),needs_clarification=True,
                unknown_name=True,unrecognized_reference=reference)
    raw,separator,topic=request.question.partition(_CONTEXT)
    if (separator and request.doc_ids and not request.needs_clarification
            and re.search(r'\b(?:giong|khac|same|different|compare)\b',folded(raw))):
        previous=requested_institution_documents(topic,documents)
        if previous and not previous<=request.doc_ids:
            # A source switch asking "is that threshold the same?" requires
            # both source-owned rules; do not rewrite the old source into the
            # new one or trust the previous model answer as comparison proof.
            request=replace(request,doc_ids=frozenset(previous|set(request.doc_ids)))
    if request.doc_ids and not request.needs_clarification:
        _,groups=_institution_groups(documents)
        if len({groups[ident] for ident in request.doc_ids})==1:
            labels=_source_options([doc for doc in documents if doc['doc_id'] in request.doc_ids])
            if labels:request=replace(request,question=_retarget_question(request.question,documents,labels[0]),source_options=labels)
    if request.needs_clarification:
        request=replace(request,source_options=_source_options(documents))
    return request
