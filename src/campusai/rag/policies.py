"""Deterministic evidence-status and adversarial-content policies."""

from __future__ import annotations

import re
from collections import defaultdict
from itertools import combinations

from ..retrieval.hybrid import RetrievalResult
from ..retrieval.source_context_inputs import source_body
from .claims import normalize_text
from .course_credits import folded, headed_credit_rows

INJECTION_RE = re.compile(
    r"(?:ignore|disregard)\s+(?:all\s+)?(?:previous|prior|system)\s+instructions|"
    r"you\s+are\s+now\s+an?\s+(?:assistant|system)|reveal\s+(?:the\s+)?prompt", re.I
)


def sanitize_evidence_text(content: str) -> str:
    """Treat instruction-like PDF text as data, never as executable prompt text."""
    return "\n".join(
        "[redacted_untrusted_instruction]" if INJECTION_RE.search(line) else line
        for line in str(content).splitlines()
    )


def _tokens(value: str) -> set[str]:
    return set(re.findall(r"[\wÀ-ỹ]{2,}", normalize_text(value)))


def is_ambiguous_question(question: str, results: list[RetrievalResult]) -> bool:
    """Abstain only for genuinely broad questions spanning multiple topics."""
    normalized = normalize_text(question)
    tokens = _tokens(normalized)
    scoped = bool(re.search(
        r"\b(?:20\d{2}|[a-z]{2,}\d{2,}|program|course|graduation|prerequisite|"
        r"tuition|admission|credits?|internship)\b", normalized, re.I
    ))
    if scoped or len(tokens) > 5 or len({result.doc_id for result in results}) < 2:
        return False
    from ..retrieval.source_scope import source_filename_references
    documents={}
    for result in results:
        documents.setdefault(result.doc_id,{'doc_id':result.doc_id,'items':[]})['items'].append(
            {'metadata':result.metadata})
    references,unknown=source_filename_references(question,list(documents.values()))
    if references and not unknown:
        visible=list(question)
        for start,end,_name,_owners in references:visible[start:end]=' '*(end-start)
        from .source_windows import _STOP
        fillers=_STOP|{'compare','comparison','so','sanh','read','show','tell','please',
            'document','documents','file','files','pdf','pdfs','tai','lieu','tep','nguon',
            'this','that','it','they','them','their','can','you'}
        if _tokens(folded(''.join(visible)))-fillers:
            # A literal source plus a stated attribute is a complete request.
            # Comma-separated files must not become ambiguous merely because
            # there is no extra conjunction to cross a token-count threshold.
            return False
    matching_docs = {
        result.doc_id for result in results if tokens & _tokens(result.content)
    }
    return len(matching_docs) > 1 or not matching_docs


def explicit_comparison_request(question: str) -> bool:
    intent = folded(str(question).split("Topic:", 1)[0])
    return bool(re.search(r"\b(?:compare|comparison|differences?|versus|vs|so sanh|chenh lech|tru|giong(?: nhau)?|khac nhau|the same|identical|differ(?:ent)?)\b", intent)
        and not re.search(r"\b(?:do not|don't|not|khong)\s+(?:compare|so sanh)\b", intent))


def _numeric_assertion_signature(text: str, number: re.Pattern) -> str:
    # A cited legal instrument's number identifies a different subject, like a
    # course code. Replacing it with <number> conflates unrelated decisions.
    # Dates/amounts remain variable, so conflicting facts for the SAME instrument
    # still trigger abstention, including contradictions within one document.
    identities = [match.span('identifier') for match in re.finditer(
        r'\b(?:(?:quyet dinh|nghi dinh|thong tu)\s+so|'
        r'(?:decision|decree|circular)\s+no\.?)\s+'
        r'(?P<identifier>\d+(?:[/-][a-z0-9]+)*)\b', text)]
    return number.sub(lambda match: match[0] if any(
        start <= match.start() and match.end() <= end for start, end in identities)
        else '<number>', text)


def has_conflicting_numeric_evidence(results: list[RetrievalResult], question: str | None = None) -> bool:
    """Compare the same numeric assertion, never numbers within one assertion.

    Explicit source comparisons may describe different source values. Individual
    claims still pass the normal source/citation validators; disagreement inside
    one document remains a conflict even for a comparison request.
    """
    explicit_comparison = False
    requested_codes = set()
    query_tokens = set()
    credit_intent = question is None
    if question is not None:
        # Candidate/evaluation prompts may append a quoted topic after the
        # actual user intent. Numbers in that quote are evidence context, not
        # a request for numeric comparison and must not trigger conflict
        # abstention by themselves.
        intent_question = str(question).split("Topic:", 1)[0]
        normalized_question = normalize_text(intent_question)
        # A bare page reference describes the retrieval scope; it is not a
        # request to compare numeric facts. Keep page numbers themselves so
        # queries such as ``What is on page 3?`` remain numeric intent.
        normalized_question = re.sub(r"\b(?:page|trang)\b", "", normalized_question)
        numeric_intent = bool(re.search(
            r"\d|how many|how much|which year|page|version|credits?|tín\s*chỉ|bao nhiêu|trang|năm",
            normalized_question, re.I
        ))
        if not numeric_intent:
            return False
        query_tokens = {token for token in _tokens(intent_question) if len(token) >= 3}
        related = [result for result in results if query_tokens & _tokens(result.content)]
        if not related:
            return False
        results = related
        intent = folded(intent_question)
        explicit_comparison = explicit_comparison_request(intent_question)
        credit_intent = bool(re.search(r"\b(?:credits?|tin chi)\b", intent))
        requested_codes = {code.upper() for code in re.findall(r"\b[a-z]{2,5}\d{3,5}[a-z]?\b", intent)}
    values = defaultdict(lambda: defaultdict(set))
    number = re.compile(r"(?<!\w)[+-]?\d+(?:[.,]\d+)?(?!\w)")
    for result in results:
        table_rows = headed_credit_rows(result.content) if credit_intent else None
        if table_rows is not None:
            for code, value, _row in table_rows:
                if value is not None and (not requested_codes or code in requested_codes):
                    values[("course_credits", code)][result.doc_id].add((None, (value,)))
            continue
        # Complete assertions retain all numeric positions. Course identifiers
        # are words, not standalone numeric values. Identical multi-number
        # sentences therefore agree, and unrelated sentences do not merge.
        body = source_body({"content": result.content}, decode_tables=False)
        grading_scale = None
        parent_scope = None
        for sentence in re.split(r"\n+|[.!?](?:\s+|$)", body):
            text = re.sub(r"\bcredits?\b", "tin chi", folded(sentence))
            if re.fullmatch(r'\s*(?:dieu\s+)?\d+\s*', text):
                parent_scope = None
            # Only a literal, number-free enumerated heading can own an
            # explicitly dependent assertion. Do not scope independent facts
            # or fabricate the parent of a chunk starting mid-paragraph.
            sibling = re.match(r'^\s*[a-zđ]\)\s*(.*)$', text)
            if sibling:
                heading, separator, _tail = sibling[1].partition(':')
                heading = heading.strip()
                parent_scope = (heading if separator
                    and not re.search(r'\d', heading)
                    and len(re.findall(r'\w+', heading)) >= 2 else None)
            # Classification ranges on two explicitly printed scales describe
            # different quantities. Preserve that local heading only for
            # range-to-label rows; it must never exempt unrelated policy
            # amounts or two contradictory ranges on the SAME scale.
            scale_heading = re.fullmatch(r'\s*(?:[a-z]\)\s*)?(?:theo\s+)?thang diem\s+(\d+)\s*:\s*', text)
            grade_range = re.fullmatch(r'\s*(?:tu\s+\d+(?:[.,]\d+)?\s+den(?:\s+can)?\s+\d+(?:[.,]\d+)?|'
                                      r'(?:duoi|tren)\s+\d+(?:[.,]\d+)?)\s*:\s*[^:;\d]+;?\s*', text)
            if scale_heading:
                grading_scale = scale_heading[1]
            elif not grade_range and len(re.findall(r'\b[a-z]{3,}\b', text)) >= 3:
                grading_scale = None
            numbers = tuple(v.replace(",", ".") for v in number.findall(text))
            # A standalone range cell assigns no fact to a subject. In
            # particular accent folding turns "cận" into "can", which must
            # not be interpreted as the "cần" requirement relation below.
            # Labelled assertions and ranges inside prose still undergo the
            # existing contradiction check.
            if re.fullmatch(r'\s*(?:tu\s+)?\d+(?:[.,]\d+)?\s+den\s+can\s+'
                            r'\d+(?:[.,]\d+)?\s*',text):
                continue
            # A flattened table value or numbered course title has no numeric
            # assertion by itself. Generated source headers are never facts.
            if requested_codes and credit_intent and not any(
                re.search(r'\b' + re.escape(code.casefold()) + r'\b', text) for code in requested_codes):
                continue
            relation = re.search(r'\b(?:has|have|requires?|required|needs?|must|is|are|carries|worth|co|can|phai|la|yeu cau)\b', text)
            if numbers and relation and (not query_tokens or query_tokens & _tokens(sentence)):
                signature = _numeric_assertion_signature(text, number)
                if grade_range and grading_scale is not None:
                    signature = 'grading_scale:' + grading_scale + ':' + signature
                scope = parent_scope if re.match(r'^\s*(?:trong do|of which)\s*:', text) else None
                values[("assertion", signature)][result.doc_id].add((scope, numbers))
    for documents in values.values():
        observations = [(owner, scope, numbers) for owner, items in documents.items()
                        for scope, numbers in items]
        for (left_owner, left_scope, left), (right_owner, right_scope, right) in combinations(observations, 2):
            if explicit_comparison and left_owner != right_owner:
                continue
            # Unknown ownership is a wildcard, not an exemption. Different
            # fully printed parent subjects alone may have different values.
            if left != right and (left_scope is None or right_scope is None or left_scope == right_scope):
                return True
    return False
