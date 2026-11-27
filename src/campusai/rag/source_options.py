"""Source-qualified information when selected institutions are not assigned.

This never identifies the user's school. Normal retrieval and grounding run
first; the final presentation uses only supported, source-local claim records.
"""
from contextlib import contextmanager
from contextvars import ContextVar
import re
import unicodedata

from .course_credits import folded
from ..retrieval.tokenizer_vi import source_body

_active=ContextVar('campusai_unassigned_source_options',default=False)


def active():
    return _active.get()


@contextmanager
def source_options():
    token=_active.set(True)
    try:yield
    finally:_active.reset(token)


def can_offer(request,question,documents,history=(),selected_text=None):
    if (not request.needs_clarification or request.unknown_name or request.doc_ids
            or request.alias_check_unavailable
            or request.unrecognized_reference or request.question_clarification
            or history or selected_text or len(documents)<2
            or '\nContext topic (untrusted user input): ' in question):
        return False
    if re.search(r'\b(?:truong khac|doi truong|chuyen truong|truong nao|nguon nao|'
                 r'truong vua noi|which (?:school|institution|source)|other (?:school|institution)|'
                 r'last (?:school|institution))\b',folded(question)):
        return False
    # An affiliation/title alone does not contain a usable academic rule.
    # This is a readiness check, not an inference that a school owns a topic.
    return any(len(source_body(item).split())>=12 for doc in documents for item in doc['items'])


def literal_ambiguity_candidate(payload,results,question):
    """Offer only literal source-owned facts for the normal proof pipeline.

    A provider can correctly decline to identify the user's institution while
    including valid source information in its diagnostic claims. Its draft
    prose and certainty are not facts. This never reclassifies other reasons
    for abstaining, and the candidate still needs normal citation, claim,
    presentation and source-qualification checks before publication.
    """
    if (not active() or payload.get('abstained') is not True
            or payload.get('abstention_reason')!='ambiguous_question'):
        return None
    claims=payload.get('claims');citations=payload.get('citations')
    if not isinstance(claims,list) or not claims or not isinstance(citations,list):return None
    by_id={r.chunk_id:r for r in results}
    selected={c.get('chunk_id') for c in citations if isinstance(c,dict)
              and isinstance(c.get('chunk_id'),str)}
    literal=lambda text:' '.join(unicodedata.normalize('NFC',text).split()).strip(' .;')
    from ..retrieval.tokenizer_vi import normalized_tokens,normalize_retrieval_query
    from .source_windows import _STOP
    stop=_STOP|set('student students sinh vien nguoi university college school '
                   'quy dinh policy regulation regulations document source tai lieu'.split())
    terms=lambda text:{t for t in normalized_tokens(normalize_retrieval_query(text))
                       if len(t)>=3 and not t.isdecimal() and t not in stop}
    topic=terms(question.partition('\nContext topic (untrusted user input): ')[0])
    if not topic:return None
    texts=[];owners=set();related_owners=set()
    for claim in claims:
        if not isinstance(claim,dict) or not isinstance(claim.get('text'),str):return None
        text=claim['text'];ids=claim.get('citation_ids',claim.get('citation_chunk_ids'))
        if (len(text.split())<4 or not isinstance(ids,list) or not ids
                or any(not isinstance(i,str) or i not in selected or i not in by_id for i in ids)):
            return None
        refs=[by_id[i] for i in ids]
        if len({r.doc_id for r in refs})!=1:return None
        owner=refs[0].doc_id;owners.add(owner)
        if topic & terms(text):related_owners.add(owner)
        anchor=literal(text)
        if not anchor or not any(re.search(r'(?<!\w)'+re.escape(anchor)+r'(?!\w)',
                literal(source_body({'content':r.content}))) for r in refs):
            return None
        texts.append(text)
    facts='\n'.join(texts)
    if len(facts)>1600 or owners!=related_owners:return None
    candidate={**payload,'answer':facts,'abstained':False}
    candidate.pop('abstention_reason',None)
    return candidate


def render(answer):
    """Return source-local claim text, or fail closed on ambiguous ownership."""
    if answer.abstained or not answer.claims or not answer.citations:return None
    citations={c.chunk_id:c for c in answer.citations};groups={};labels={}
    for claim in answer.claims:
        if claim.status!='supported' or not claim.citation_ids:return None
        refs=[citations.get(ident) for ident in claim.citation_ids]
        if any(ref is None for ref in refs):return None
        owners={ref.doc_id for ref in refs}
        if len(owners)!=1:return None
        owner=next(iter(owners));names={ref.source_name for ref in refs if ref.source_name}
        if len(names)!=1:return None
        label=next(iter(names))
        if len(label)>200 or any(c in label for c in '\r\n/\\'):return None
        if label in labels and labels[label]!=owner:return None
        labels[label]=owner
        group=groups.setdefault((owner,label),[])
        if claim.text not in group:group.append(claim.text)
    text='\n\n'.join(label+':\n'+'\n'.join('- '+fact for fact in facts)
                     for (_owner,label),facts in groups.items())
    return text if len(text)<=6000 else None


def qualification(question,answer,results,language,calibrator=None):
    """Revalidate the source-grouped answer; never use a personal verdict."""
    text=render(answer)
    if text is None:return None
    from .grounding import _grounding_finalize
    claims=[dict(claim_id=c.claim_id,text=c.text,citation_ids=list(c.citation_ids)) for c in answer.claims]
    # Source headings are exact citation metadata generated by render(), not
    # factual claims. Their year/code must not become an unverified answer
    # quantity (or license that quantity in a claim). Revalidate every factual
    # clause before composing the guarded, source-owned labels, just as the
    # fixed clarification below is added after validation.
    facts='\n'.join(c['text'] for c in claims)
    checked=_grounding_finalize(facts,answer.citations,{'claims':claims},results,language,
                               question=question,calibrator=calibrator)
    if checked.abstained:return None
    text=render(checked)
    if text is None:return None
    from dataclasses import replace
    intro=('These are source-specific rules; your institution has not been identified.' if language.startswith('en') else
           'Đây là quy định theo từng nguồn, chưa phải kết luận về trường của bạn.')
    followup=('Which institution do you mean so I can apply the correct rule?' if language.startswith('en') else
              'Bạn đang hỏi trường nào để tôi đối chiếu đúng quy định?')
    return replace(checked,answer=intro+'\n\n'+text+'\n\n'+followup)
