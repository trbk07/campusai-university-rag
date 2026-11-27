"""Reject conclusively wrong sibling items for an explicitly asked transition.

This does not infer state equivalence, invent a rule, or choose a school. Only
literal source-defined transitions and unambiguous closed-item ownership can
establish a mismatch. Paraphrase/structure ambiguity leaves normal grounding
in control rather than guessing which item the author intended.
"""
import re

from .course_credits import folded
from .policies import explicit_comparison_request
from .policy_context import _closed_items
from ..retrieval.tokenizer_vi import source_body


def transition_branch_conflict(question, claims, citations, results):
    if explicit_comparison_request(question):
        return False
    current = question.partition('\nContext topic (untrusted user input): ')[0]
    normalized = ' '.join(folded(current).split())
    requests = list(re.finditer(
        r'\b(?:tu|from)\s+([^,;:?!\n]{1,70}?)\s+(?:len|thanh|sang|to|into)\s+'
        r'([^,;:?!\n.]{1,70})(?=[,;:?!\n.]|$)', normalized))
    if len(requests) != 1:
        return False
    before, after = requests[0].groups()
    if (not 1 <= len(before.split()) <= 6 or not 1 <= len(after.split()) <= 6
            or before == after):
        return False
    transition = re.compile(r'\b(?:tu|from)\s+' + re.escape(before)
                            + r'\s+(?:len|thanh|sang|to|into)\s+'
                            + re.escape(after) + r'\b')
    sequence = lambda text: ' '.join(re.findall(r'\w+', folded(text)))
    by_id = {r.chunk_id: r for r in results}
    for citation in citations:
        result = by_id.get(citation.chunk_id)
        if result is None or result.content_type != 'text':
            continue
        related = [c for c in claims if c.status == 'supported'
                   and tuple(c.citation_ids) == (citation.chunk_id,)]
        if not related:
            continue
        body = source_body({'content': result.content}, decode_tables=False)
        # Separate literal printed articles so no item borrows a transition
        # from another article in the same physical chunk.
        sections = re.split(r'(?mi)(?=^[ \t]*(?:article|điều|dieu|section)\s+\d+\b)', body)
        for section in sections:
            items = [item for _, item in _closed_items(section)]
            wanted = [i for i, item in enumerate(items)
                      if transition.search(' '.join(folded(item).split()))]
            if len(wanted) != 1:
                continue
            owners = []
            for claim in related:
                anchor = sequence(claim.text)
                if len(anchor.split()) < 4:
                    owners.append([])
                    continue
                owners.append([i for i, item in enumerate(items)
                               if re.search(r'(?<!\w)' + re.escape(anchor) + r'(?!\w)', sequence(item))])
            # Reject only if every relevant accepted claim belongs uniquely
            # to a different sibling. Repeated anchors or paraphrases do not
            # provide that proof. A correct branch plus context is allowed.
            if owners and all(len(ids) == 1 for ids in owners) and all(
                    ids[0] != wanted[0] for ids in owners):
                return True
    return False
