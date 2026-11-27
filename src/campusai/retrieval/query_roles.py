"""Project explicit, unambiguous institution-owned subjects for retrieval.

No facts are added and no document is selected here. Callers must already have
authorized the documents. Shared subjects and ambiguous clause attachments keep
the complete original retrieval query; generation always keeps the question.
"""
from functools import lru_cache
import re

from .institution_scope import (
    _institution_groups, _reference_only, folded, institution_headers, institution_query_topic,
    requested_institution_documents,
)


def institution_subject_queries(question, documents):
    raw = question.partition('\nContext topic (untrusted user input): ')[0]
    # Resolve the source-attested identity labels once, rather than repeatedly
    # scanning every page for each candidate clause. This view is used only
    # for ownership parsing; original source bodies remain in the retriever.
    documents = [dict(doc_id=d['doc_id'], items=[
        dict(metadata={'institution':name}) for name in institution_headers(d.get('items',[]))
    ] + [dict(metadata={'source_name':name}) for name in {
        (item.get('metadata') or {}).get('source_name') for item in d.get('items',[])
    } if isinstance(name,str)]) for d in documents]
    wanted = requested_institution_documents(raw, documents)
    _, groups = _institution_groups(documents)
    owners = frozenset(groups[d] for d in wanted)
    if len(owners) < 2:
        return {}
    visible = institution_query_topic(raw, documents)
    # The mask preserves positions, so a conjunction inside a source-derived
    # proper name cannot become a clause boundary.
    cuts = [m.span() for m in re.finditer(
        r'\b(?:với|voi|còn|con|và|va|trong\s+khi|while|whereas|and|versus|vs)\b|;', raw, re.I)
        if visible[m.start():m.end()].strip()]
    # A parsing-work limit on connective count, not a limit on selected PDFs.
    if not cuts or len(cuts) > 32:
        return {}
    noise = set('so sanh compare comparison between at o tai cua va voi con and '
                'while whereas versus vs la gi co khac nhau same different what how '
                'the these both in of for doi chieu'.split())

    @lru_cache(None)
    def arm(start, end):
        text = raw[start:end].strip(' ,;')
        if _reference_only(text, documents):
            return None
        ids = requested_institution_documents(text, documents)
        own = frozenset(groups[d] for d in ids)
        if len(own) != 1 or not ids <= wanted:
            return None
        topic = institution_query_topic(text, documents)
        terms = [w for w in folded(topic).split() if w not in noise]
        if len(terms) < 2 or not any(w.isalpha() for w in terms):
            return None  # Merely listing schools does not assign subjects.
        return own, frozenset(ids), text

    @lru_cache(None)
    def partitions(start, remaining):
        choices = []
        final = arm(start, len(raw))
        if final and final[0] == remaining:
            return [[final]]
        for left, right in cuts:
            if left <= start:
                continue
            first = arm(start, left)
            if not first or not first[0] < remaining:
                continue
            for rest in partitions(right, remaining - first[0]):
                choices.append([first, *rest])
                if len(choices) > 1:
                    return choices  # Ambiguity is a reason to keep the query.
        return choices

    choices = partitions(0, owners)
    if len(choices) != 1:
        return {}
    result = {doc: text for _owner, ids, text in choices[0] for doc in ids}
    return result if set(result) == wanted else {}
