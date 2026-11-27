"""Bounded request/source roles for two-hop evidence composition.

No model, network, gold, or source-fact inference occurs in request planning.
The caller supplies already authorized document descriptors. Actual premises
and bridge keys must subsequently be proved from retrieved evidence.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import re

from .course_credits import COURSE_CODE, course_code_key, folded

POLICY_VERSION = 'multi-source-v1'
CODE = re.compile(r'(?<![\w.])(' + COURSE_CODE + r')(?!\w)', re.I)
PDF = re.compile(r'(?<![\w.])([\w.-]+\.pdf)\b', re.I)


@dataclass(frozen=True)
class SourceRole:
    doc_id: str
    source_name: str
    code: str | None = None


@dataclass(frozen=True)
class MultiHopRequest:
    kind: str = 'single'
    roles: tuple[SourceRole, ...] = ()
    target_code: str | None = None
    lookup_name: str | None = None
    claimed_bridge: str | None = None
    problem: str | None = None
    policy_version: str = POLICY_VERSION


def _names(documents):
    result = {}
    for doc in documents:
        items = doc.get('items') or []
        name = str(items[0].get('metadata', {}).get('source_name', '')) if items else ''
        if name:
            result.setdefault(name.casefold(), []).append(SourceRole(doc['doc_id'], name))
    return result


def _prerequisite_eligibility_policy(text):
    """Generic pass/enrol sequencing has no concrete course-graph subject.

    A subsequent course is a policy role here. Keep named prerequisite
    targets, requested chains/lists, and source ambiguity on their proof path.
    The caller must already have a single source and no course IDs/credit hop.
    """
    if re.search(r'\b(?:cac|tat ca|chuoi|lien tiep|mon nao|hoc phan nao|ma mon|ma hoc phan|'
                 r'all|which|chain|links|consecutive|dependents)\b', text):
        return False
    generic = re.search(r'\b(?:(?:mon|hoc phan)\s+tien quyet(?!\s+(?:cua|cho)\b)|'
                        r'prerequisite(?!\s+(?:course\s+)?(?:of|for)\b)(?:\s+course)?)\b', text)
    next_course = re.search(r'\b(?:(?:mon|hoc phan)\s+(?:sau|tiep theo|ke tiep)|'
                           r'(?:next|subsequent|following)\s+course)\b', text)
    registration = re.search(r'\b(?:dang ky|hoc tiep|enroll?|register|study|take)\b', text)
    completion = re.search(r'\b(?:chua dat|khong dat|chua qua|chua dau|hoc xong|'
                          r'passed|pass|completed)\b', text)
    return bool(generic and next_course and registration and completion)


def plan_request(question, documents):
    """Resolve explicit sources first; never substitute an unavailable source.

    Simple source-free queries keep their existing path. Filenames identify
    selected documents, never effective dates, program equivalence, or facts.
    """
    raw = str(question)
    text = folded(raw)
    names = _names(documents)
    from ..retrieval.source_scope import source_filename_references
    refs,unknown = source_filename_references(raw,documents)
    if unknown:
        return MultiHopRequest('unresolved', problem='source_not_in_selected_scope')
    roles = []
    spans = []
    for start,end,filename,_owners in refs:
        if len(_owners)!=1:
            return MultiHopRequest('unresolved', problem='source_identity_ambiguous')
        name = filename.casefold()
        matching = names.get(name, [])
        if len(matching) != 1:
            problem = 'source_not_in_selected_scope' if not matching else 'source_identity_ambiguous'
            return MultiHopRequest('unresolved', problem=problem)
        role = matching[0]
        if role.doc_id not in {r.doc_id for r in roles}:
            roles.append(role)
            spans.append((start,end))
    # Filenames can contain numeric fragments that are not course codes.
    clean=list(raw)
    for start,end,_filename,_owners in refs:
        clean[start:end]=' '*(end-start)
    role_clean=''.join(clean)
    # Calendar/section labels with spaces are not course identifiers. Keep
    # contiguous identifiers (including such prefixes) unchanged.
    clean = re.sub(r'\b(?:in|on|year|cohort|article|page|semester)\s+\d{1,4}\b', ' ', role_clean, flags=re.I)
    text=folded(clean)
    codes = tuple(dict.fromkeys(course_code_key(m[1]) for m in CODE.finditer(clean)))
    credit = bool(re.search(r'\b(?:tin chi|credits?)\b', text))
    prerequisite = bool(re.search(r'\b(?:tien quyet|prerequisites?)\b', text)
        and (codes or credit or re.search(r'\b(?:course|courses|hoc phan|mon)\b',text)))
    comparison = bool(re.search(r'\b(?:so sanh|compare|comparison)\b', text))
    if len(roles)>2 and (credit or prerequisite):
        # The typed arithmetic/prerequisite proof engine remains two-source.
        # Ordinary descriptive questions can name more documents; their facts
        # still need independent source/citation coverage in the service.
        return MultiHopRequest('unresolved',problem='more_than_two_source_groups')
    # A comparison of one code in exactly two selected documents identifies
    # both sides without requiring the user to type filenames. Document order
    # is kept; it will be part of the request fingerprint, never sorted away.
    selected = [r for values in names.values() for r in values]
    if not refs and comparison and credit and len(codes) == 1 and len(selected) == 2:
        return MultiHopRequest('compare', tuple(SourceRole(r.doc_id,r.source_name,codes[0]) for r in selected))
    if not refs and prerequisite and len(selected) == 1:
        roles = selected
    if len(roles) >= 2 and re.search(r'\b(?:cong nhan thay the|tu dong duoc cong nhan|transferable|automatic equivalence)\b', text):
        return MultiHopRequest('unsupported_relation', tuple(roles), problem='recognition_rule_not_established')
    if prerequisite and roles:
        if len(roles) == 1 and not codes and not credit and _prerequisite_eligibility_policy(text):
            return MultiHopRequest()
        if (len(roles) == 1 and not codes and not credit
                and re.search(r'\b(?:hoc phan|mon)\s+[a-z]\s+(?:la\s+)?(?:hoc phan\s+)?tien quyet\s+cho\s+[a-z]\b', text)):
            # Single-letter placeholders describe a policy, not graph nodes.
            return MultiHopRequest()
        if (len(roles) == 1 and not codes and not credit
                and (re.search(r'\b(?:what does .{0,50}prerequisite mean|tien quyet la gi)\b', text)
                     or (re.search(r'\b(?:neu|if)\s+[a-z]\s+(?:la|is)\b', text)
                         and re.search(r'\b(?:dieu kien|condition|requirement)\b', text)))):
            # A rule explaining generic A/B placeholders does not request a
            # concrete course-graph lookup or an inferred prerequisite chain.
            return MultiHopRequest()
        if (len(roles) == 1 and len(codes) == 1 and not credit
                and not re.search(r'\b(?:courses|all|links|chain|follow|consecutive|dependents|cac|tat ca)\b', text)):
            # A direct prerequisite question is one fact, not a dependent
            # prerequisite -> credits hop. Keep the ordinary grounded path.
            return MultiHopRequest()
        if credit and len(codes) == 1:
            return MultiHopRequest('prerequisite_lookup', (roles[0],), target_code=codes[0])
        if len(codes) == 2 and re.search(r'\b(?:chung minh|prove|confirm)\b', text):
            return MultiHopRequest('prerequisite_assertion', (roles[0],), target_code=codes[1], claimed_bridge=codes[0])
        return MultiHopRequest('unresolved', tuple(roles), problem='prerequisite_subject_ambiguous')
    if len(roles) == 2 and credit:
        # Named lookup is a user-requested identifier lookup across sources;
        # it does not assert those sources describe interchangeable programs.
        name = re.search(r'\b(?:tim ma mon|find (?:the )?(?:course )?code (?:for|of))\s+(.+?)\s+(?:trong|in)\s+', text)
        if name and not codes:
            original = re.search(r'\b(?:tìm mã môn|find (?:the )?(?:course )?code (?:for|of))\s+(.+?)\s+(?:trong|in)\s+', raw, re.I)
            return MultiHopRequest('name_code_lookup', tuple(roles),
                                   lookup_name=(original[1] if original else name[1]).strip())
        operation = ('difference' if re.search(r'\b(?:tru|minus|chenh lech|difference)\b', text)
                     else 'sum' if re.search(r'\b(?:tong|total|sum)\b', text) else None)
        if operation:
            assigned = []
            previous = 0
            for role, (start, end) in zip(roles, spans):
                preceding = list(CODE.finditer(role_clean[previous:start]))
                if len(preceding) != 1:
                    return MultiHopRequest('unresolved', tuple(roles), problem='operand_source_assignment_ambiguous')
                assigned.append(SourceRole(role.doc_id, role.source_name, course_code_key(preceding[0][1])))
                previous = end
            return MultiHopRequest(operation, tuple(assigned))
        if comparison and len(codes) == 1:
            return MultiHopRequest('compare', tuple(SourceRole(r.doc_id, r.source_name, codes[0]) for r in roles))
    return MultiHopRequest()


def request_fingerprint(plan):
    return hashlib.sha256(json.dumps(asdict(plan),sort_keys=True,ensure_ascii=False).encode()).hexdigest()
