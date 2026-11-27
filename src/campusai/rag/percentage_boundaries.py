"""Detect explicit equality conclusions that contradict a cited percentage rule.

This is a contradiction guard, not a proof of eligibility. It does not mask
numbers, manufacture a replacement answer, or relax ordinary claim validation.
Only an explicit causal application with the same event, denominator, outcome
and boundary as an already supported, individually cited claim is inspected.
"""
import re

from .course_credits import folded
from .typed_numeric import N, number

_INCLUSIVE = r'khong vuot qua|khong qua|khong duoi|it nhat|toi thieu|toi da'
_STRICT = r'vuot qua|qua|tren|duoi|it hon'
_BOUND = re.compile(r'\b(?P<operator>'+_INCLUSIVE+'|'+_STRICT+r')\s+'
                    r'(?P<value>'+N+r')\s*%')
_EXACT = re.compile(r'\b(?:dung|chinh xac)\s+(?P<value>'+N+r')\s*%')
_OUTCOME = re.compile(r'\b(?:bi|duoc)\s+([a-z]+\s+[a-z]+)\b')
_CAUSAL = re.compile(r'^(?P<quantity>[^.!?;]{1,160}?)\s+'
    r'(?P<mode>(?:(?:se|khong|chua)\s+){0,2})(?:khien|lam cho)\s+'
    r'(?:(?:sinh vien|nguoi hoc|ban|minh)\s+)?'
    r'(?P<outcome>(?:bi|duoc)\s+[a-z]+\s+[a-z]+)'
    r'(?:\s+[a-z]+){0,4}\s*$')
_FILLER = frozenset('do do viec voi muc ty le sinh vien nguoi hoc ban minh nay la'.split())


def _view(text):
    return folded(re.sub(r'[*`]', '', str(text)))


def _sentences(text):
    return re.split(r'[.!?;](?!\d)', text)


def _quantity(text):
    text=re.sub(r'\bmon hoc\b', 'mon', text)
    text=re.sub(r'\bnam hoc\b', 'nam', text)
    return ' '.join(re.findall(r'[a-z]+',text))


def _event(text):
    return set(re.findall(r'[a-z]+',text))-_FILLER


def boundary_contradiction(answer, claims, citations, *, diagnostics=None):
    """Return True only for a source-bound, explicit equality contradiction.

    Negative conclusions about an inclusive sufficient condition are checked
    too. Noncausal statements, uncertain scope, other consequences, additional
    causes and unrecognised constructions remain with the existing validators.
    """
    quotes={citation.chunk_id:_view(citation.quote) for citation in citations}
    rules=[]
    for claim in claims:
        if claim.status!='supported':continue
        for sentence in _sentences(_view(claim.text)):
            bounds=list(_BOUND.finditer(sentence))
            if len(bounds)!=1:continue
            bound=bounds[0];head=sentence[:bound.start()]
            # A stated sufficient condition, not merely a necessary limit.
            condition=re.search(r'\bneu\b',head)
            if condition is None:continue
            outcome=_OUTCOME.search(head[:condition.start()])
            if outcome is None or re.search(r'\b(?:khong|chua)\s*$',head[:outcome.start()]):continue
            quantity=_quantity(sentence[bound.end():])
            event=_event(head[condition.end():])
            if not quantity or len(event)<2:continue
            # The exact bound and denominator must occur in this claim's own
            # visible citation; another PDF's policy cannot supply the guard.
            bound_in_source=False
            for identity in claim.citation_ids:
                for part in _sentences(quotes.get(identity,'')):
                    for source in _BOUND.finditer(part):
                        if (source['operator']==bound['operator'] and
                            number(source['value'])==number(bound['value']) and
                            _quantity(part[source.end():])==quantity):
                            bound_in_source=True
            if bound_in_source:
                rules.append((number(bound['value']),bound['operator'],
                              quantity,event,outcome[0]))
    for sentence in _sentences(_view(answer)):
        exacts=list(_EXACT.finditer(sentence))
        if len(exacts)!=1:continue
        exact=exacts[0];application=_CAUSAL.fullmatch(sentence[exact.end():].strip())
        if application is None:continue
        event=_event(sentence[:exact.start()])
        if len(event)<2:continue
        operators={operator for value,operator,quantity,source_event,outcome in rules
            if value==number(exact['value']) and quantity==_quantity(application['quantity'])
            and event<=source_event and ('khong' in event)==('khong' in source_event)
            and application['outcome']==outcome}
        candidates={operator in _INCLUSIVE.split('|') for operator in operators}
        if len(candidates)!=1:continue
        included=next(iter(candidates))
        asserted=not any(word in application['mode'].split() for word in ('khong','chua'))
        if included!=asserted:
            if diagnostics is not None:
                diagnostics.append(dict(code='percentage_boundary_contradiction',
                    boundary_percent=str(number(exact['value'])),source_operators=sorted(operators),
                    equality_satisfies_condition=included))
            return True
    return False
