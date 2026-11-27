"""Literal workload-rate/base signatures: a veto, never a new fact source."""
import re
from fractions import Fraction
from .course_credits import folded


_DECIMAL = r'\d{1,6}(?:[.,]\d{1,3})?'
_QUANTITY = (r'(?:(?P<percent>'+_DECIMAL+r')\s*%|'
             r'(?P<numerator>'+_DECIMAL+r')\s*/\s*(?P<denominator>'+_DECIMAL+r'))')
_PROGRAM = (r'tong\s+(?:khoi luong|so tin chi)\s+(?:cua\s+)?chuong trinh(?: dao tao)?|'
            r'total\s+(?:programme|program|degree)\s+(?:workload|credits)|'
            r'total\s+(?:workload|credits)\s+of\s+(?:the\s+)?(?:programme|program|degree)')
_SEMESTER = (r'khoi luong(?: hoc tap)? trung binh\s+(?:(?:mot|moi)\s+)?hoc k[yi]|'
             r'average\s+(?:semester|term)\s+(?:workload|credits)')
_CAP = re.compile(
    r'\b(?:credits?|tin chi|tc|khoi luong(?: hoc tap)?|workload)\b'
    r'(?P<link>(?:(?![;!?]|\.(?:\s|$)).){0,180}?)'
    r'\b(?:khong (?:duoc )?vuot qua|khong qua|toi da|must not exceed|shall not exceed|'
    r'not exceed|at most|maximum(?: of)?)\s*[:=]?\s*'+_QUANTITY+
    r'\s+(?:of\s+(?:the\s+)?)?(?:(?P<program>'+_PROGRAM+r')|(?P<semester>'+_SEMESTER+r'))\b')


def workload_caps(text):
    """Recognize a literal upper bound and its named academic workload base.

    Numeric normalization compares typed signatures only. It never authorizes
    a percentage/fraction conversion or replaces ordinary source alignment.
    """
    found = set()
    for match in _CAP.finditer(' '.join(folded(text).split())):
        if re.search(r'\b(?:hoc phi|le phi|tuition|fees?)\b', match['link']):
            continue
        if match['percent'] is not None:
            amount = Fraction(match['percent'].replace(',', '.')) / 100
        else:
            divisor = Fraction(match['denominator'].replace(',', '.'))
            if divisor <= 0:
                continue
            amount = Fraction(match['numerator'].replace(',', '.')) / divisor
        found.add((amount, 'programme' if match['program'] is not None else 'semester_average'))
    return frozenset(found)


def workload_scopes_supported(answer, claims, visible_registry):
    """Bind each typed claim to its own validated quote, then visible prose.

    The registry contains only the actual cited passages/rows. A rate in a
    different chunk, owner or uncited part cannot prove this denominator.
    Unknown formats remain subject to the existing source validators.
    """
    verified = set()
    for claim in claims:
        if claim.status != 'supported':
            continue
        required = workload_caps(claim.text)
        if not required:
            continue
        available = set()
        for identity in claim.citation_ids:
            record = visible_registry.get(identity)
            if record is not None:
                available.update(workload_caps(record.content))
        if not required <= available:
            return False
        verified.update(required)
    return workload_caps(answer) <= verified
