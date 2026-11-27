"""Resolve legal clause coordinates from the actual quoted source passage.

No claim truth, source text, quote, page or retrieved rank is changed here.
Unknown legacy/nonlegal structures keep their existing coordinate contract.
"""
import re
import unicodedata
from ..retrieval.tokenizer_vi import source_body
from .source_citations import _claim_spans

_ARTICLE=re.compile(r'(?mi)^[ \t]*(?:(?:trích|trich|excerpt from)[ \t]+)?'
                    r'((?:điều|dieu|article)\s+\d+[a-z]?[.:][ \t]*'
                    r'(?:(?:(?:\r?\n[ \t]*){1,3}(?!\d+[.)]|[a-zđ][.)]|'
                    r'(?:(?:trích|trich|excerpt from)[ \t]+)?(?:điều|dieu|article)\s+\d+))?[^\r\n]+)?)')
_ARTICLE_ID=re.compile(r'^(?:điều|dieu|article)\s+(\d+[a-z]?)(?!\w)',re.I)
_CLAUSE=re.compile(r'(?m)^[ \t]*(?P<label>(?P<number>\d{1,3})(?:\.{1,3}|\)))'
                   r'(?![\d.])[ \t]*(?:\r?\n|(?=\S))')


def source_section_path(result,claims,quote):
    """Prefer a unique literal clause over a stale whole-chunk leaf heading."""
    path=[str(h) for h in result.metadata.get('heading_path',[]) if isinstance(h,str)]
    legacy=' > '.join(path)
    if result.content_type!='text' or not isinstance(quote,str) or not quote:return legacy
    source=unicodedata.normalize('NFC',source_body({'content':result.content},decode_tables=False))
    quote=unicodedata.normalize('NFC',quote)
    from .citation_pages import quote_page
    proof=result.metadata.get('citation_page_windows')
    if isinstance(proof,dict) and quote_page(result,quote) is not None:
        # This bounded read-only proof is already bound to the same document,
        # chunk/content hash and physical pages. It may retain the governing
        # clause just before the retrieved chunk begins; no facts are added.
        complete=unicodedata.normalize('NFC','\n'.join(p['text'] for p in proof['pages']))
        if len(_claim_spans(complete,quote))==1:source=complete
    quoted=_claim_spans(source,quote)
    if len(quoted)!=1:return legacy
    qstart,qend=quoted[0]
    inherited=[i for i,h in enumerate(path) if _ARTICLE_ID.match(h)]
    inherited_base=path[:inherited[-1]+1] if inherited else []
    articles=[m for m in _ARTICLE.finditer(source) if not re.search(r'\.{3,}|…',m[1])]
    if not articles and not inherited_base:return legacy
    parents=[]
    for marker in _CLAUSE.finditer(source):
        line_end=source.find('\n',marker.start())
        line=source[marker.start():line_end if line_end>=0 else len(source)]
        # A literal pipe grid index is data, not an article's numbered clause.
        if re.match(r'\s*\d+[.)]?\s*\|',line):continue
        parents.append(marker)
    texts=[c['text'] for c in claims if isinstance(c,dict) and isinstance(c.get('text'),str)
           and result.chunk_id in c.get('citation_ids',[])]
    spans=[]
    for text in texts:
        matched=_claim_spans(source[qstart:qend],text)
        if len(matched)!=1 and re.search(r'\.{3,}|…',text):
            fragments=[piece.strip() for piece in re.split(r'\.{3,}|…',text)]
            parts=[_claim_spans(source[qstart:qend],piece) for piece in fragments]
            if (len(parts)>1 and all(len(re.findall(r'[^\W\d_]+',piece))>=3 for piece in fragments)
                    and all(len(part)==1 for part in parts)
                    and all(left[0][1]<=right[0][0] for left,right in zip(parts,parts[1:]))):
                spans.extend((qstart+part[0][0],qstart+part[0][1]) for part in parts)
                continue
        if len(matched)!=1:spans=[];break
        spans.append((qstart+matched[0][0],qstart+matched[0][1]))
    if not spans:spans=[(qstart,qend)]
    resolved=[]
    for start,end in spans:
        preceding=[m for m in articles if m.start()<=start]
        if preceding:
            article=preceding[-1];base=[' '.join(article[1].split())];boundary=article.end()
        else:
            base=inherited_base;boundary=0
        if not base:return legacy
        if any(start<m.start()<end for m in articles):
            resolved.append(([],None));continue
        applicable=[m for m in parents if boundary<=m.start()<=start]
        parent=applicable[-1] if applicable else None
        if parent is None and not preceding:return legacy
        if parent is not None and any(start<m.start()<end for m in parents):parent=None
        resolved.append((base,parent))
    bases={tuple(base) for base,parent in resolved}
    if len(bases)!=1:return ''  # No single legal article owns this whole citation.
    base=list(next(iter(bases)))
    if not base:return ''
    if inherited_base and path==inherited_base and _ARTICLE_ID.match(path[-1])[1].casefold()==_ARTICLE_ID.match(base[-1])[1].casefold():
        return legacy  # A correct broad coordinate need not gain a new leaf.
    identities={parent.start() if parent is not None else None for _,parent in resolved}
    if len(identities)!=1 or None in identities:return ' > '.join(base)
    parent=resolved[0][1]
    next_start=min([m.start() for m in parents if m.start()>parent.start()]+
                   [m.start() for m in articles if m.start()>parent.start()]+[len(source)])
    # Preserve a correct existing literal heading rather than replacing its
    # useful title with a bare number. Its scope must actually contain anchors.
    if inherited_base and _ARTICLE_ID.match(inherited_base[-1])[1].casefold()==_ARTICLE_ID.match(base[-1])[1].casefold():
        leaf=path[len(inherited_base):]
        if len(leaf)==1 and re.match(r'^'+re.escape(parent['number'])+r'[.)](?!\d)',leaf[0]):
            if _claim_spans(source[parent.start():next_start],leaf[0]):return ' > '.join(base+leaf)
    return ' > '.join(base+[parent['label']])
