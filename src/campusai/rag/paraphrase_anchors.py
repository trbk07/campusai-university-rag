"""Read-only material-page anchors for already quoted paraphrased claims.

This selects a primary page, never verifies the final answer or shortens its
public quote. Full ordinary grounding still uses that original wide quote.
"""
from dataclasses import replace
import re
from .citation_pages import compact,quote_page


def material_page_anchor(result,claims,quote):
    """Return a literal in-quote fragment only for one fully supported page."""
    if result.content_type!='text' or result.page_range[0]==result.page_range[1]:return None
    proof=result.metadata.get('citation_page_windows')
    if not isinstance(proof,dict) or quote_page(result,quote) is None:return None
    own=[c for c in claims if isinstance(c,dict) and isinstance(c.get('text'),str)
         and result.chunk_id in c.get('citation_ids',[])]
    if not own or any(set(c.get('citation_ids',[]))!={result.chunk_id} for c in own):return None
    from .claims import extract_claims,align_claims,_tokens,_exact_markers
    from .course_credits import folded
    from .evidence import EvidenceRegistry
    try:requested=extract_claims('',own)
    except (ValueError,TypeError):return None
    if len(requested)!=len(own) or any(c.required_citations!=1 for c in requested):return None
    pieces=[compact(page['text']) for page in proof['pages']]
    source=' '.join(pieces);target=compact(quote)
    positions=list(re.finditer(re.escape(target),source))
    if len(positions)!=1:return None
    begin,end=positions[0].span();offset=0;candidates=[]
    for page,piece in zip(proof['pages'],pieces):
        left=max(offset,begin);right=min(offset+len(piece),end)
        offset+=len(piece)+1
        if left>=right:continue
        fragment=source[left:right].strip()
        if len(fragment)<20:continue
        # Use only the literal part of this physical page inside the public
        # quote, without inherited headings/metadata as factual support.
        candidate=replace(result,page=page['page'],content=fragment,metadata={
            'page_range':[page['page'],page['page']],
            'source_name':result.metadata.get('source_name',''),
            'source_hash':result.metadata.get('source_hash','')})
        registry=EvidenceRegistry([candidate])
        aligned=align_claims(requested,registry,{c.claim_id:(result.chunk_id,) for c in requested},
                             original_registry=registry)
        if len(aligned)!=len(requested) or any(c.status!='supported' or c.numeric_conflict or c.support_score<.8 for c in aligned):continue
        printed=_exact_markers(fragment,include_numeric_quantities=True)
        if any(not _exact_markers(c.text)<=printed for c in requested):continue
        terms=_tokens(folded(fragment))
        # Numeric marker agreement alone cannot choose a page whose actual
        # subject words do not support the paraphrased proposition.
        if any(not (words:=_tokens(folded(c.text))) or len(words & terms)/len(words)<.6 for c in requested):continue
        if quote_page(result,fragment)!=page['page']:continue
        candidates.append((page['page'],fragment))
    if len(candidates)!=1 or candidates[0][0]==quote_page(result,quote):return None
    from .observation import emit
    emit('citation_coordinate_resolution',component='unique_material_page',chunk_id=result.chunk_id,
         before_page=quote_page(result,quote),after_page=candidates[0][0])
    return candidates[0][1]
