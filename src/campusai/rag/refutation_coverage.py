"""A source-proved counterexample may refute one conjunct without proving both.

This never supplies a missing comparison arm. It is limited to an explicit
yes/no accumulation premise contradicted by a higher cited passing minimum.
"""
from dataclasses import fields
import re
from .footnotes import _fold_with_offsets
from .course_credits import folded
from .typed_numeric import N,number
from ..retrieval.institution_scope import requested_institution_documents,_institution_groups
from ..retrieval.hybrid import RetrievalResult

def proved_refutation(answer,question,documents):
    if answer.abstained or not re.match(r'^\s*khong dung[.!]\s',folded(answer.answer)):return False
    raw=str(question).partition('\nContext topic (untrusted user input): ')[0]
    text,offsets=_fold_with_offsets(raw)
    if not re.search(r'\bdung (?:chu|khong)\s*[?!.]*$',text):return False
    if re.search(r'\b(?:so sanh|moi truong|ca hai|bao nhieu|khac nhau|liet ke|compare|each|both)\b',text):return False
    premise=re.search(r'\bchi can\s*('+N+r')\s+diem\s+la\s+duoc tich luy\s+nhu\s+',text)
    if premise is None:return False
    primary=requested_institution_documents(raw[:offsets[premise.end()-1]+1],documents)
    _,groups=_institution_groups(documents)
    owners={groups[d] for d in primary if d in groups}
    cited={c.doc_id for c in answer.citations}
    if len(owners)!=1 or not cited or any(d not in groups or groups[d] not in owners for d in cited):return False
    visible=requested_institution_documents(answer.answer,documents)
    if any(d not in groups or groups[d] not in owners for d in visible):return False
    if not answer.claims or any(c.status!='supported' or not c.citation_ids for c in answer.claims):return False
    originals={i['chunk_id']:i for d in documents for i in d.get('items',[]) if i.get('chunk_id')}
    by_id={c.chunk_id:c for c in answer.citations}
    bound=re.compile(r'(?<![\w.,])('+N+r')\s+diem tro len\b')
    limits=set()
    from .grounding import validate_citation
    keys={f.name for f in fields(RetrievalResult)}
    for claim in answer.claims:
        for identity in claim.citation_ids:
            citation=by_id.get(identity);item=originals.get(identity)
            if citation is None or item is None or item.get('doc_id') not in cited:return False
            if not {'chunk_id','doc_id','page','content','content_type','metadata'}<=item.keys():return False
            if not isinstance(item['metadata'],dict):return False
            result=RetrievalResult(**{k:v for k,v in item.items() if k in keys},
                **{k:v for k,v in dict(score=1.,retriever='coverage').items() if k not in item})
            if not validate_citation(citation,result,require_quote=True).valid:return False
            supported=folded(claim.text);quoted=' '.join(folded(citation.quote).split())
            if not re.search(r'\bchi duoc xep loai dat khi\b',supported):continue
            if not re.search(r'\bchi duoc xep loai dat khi\b',quoted):continue
            left={number(m[1]) for m in bound.finditer(supported)}
            right={number(m[1]) for m in bound.finditer(quoted)}
            if len(left)!=1 or right!=left:return False
            limits.update(left)
    return len(limits)==1 and number(premise[1])<next(iter(limits))
