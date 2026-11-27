"""Deterministic claim extraction and evidence alignment primitives."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
import unicodedata
from typing import Iterable

from .evidence import EvidenceRecord, EvidenceRegistry
from .course_credits import course_credit_support
from .credit_sum import credit_sum_claim_support, credit_difference_claim_support
from .multi_hop_evidence import prerequisite_claim_support, scoped_calculation_support, name_code_claim_support
from ..retrieval.tokenizer_vi import repair_mojibake

CLAIM_STATUSES = {"supported", "partial", "partially_supported", "unsupported", "contradicted", "ambiguous"}


STOPWORDS = {"the", "and", "are", "is", "of", "to", "a", "an", "what", "how", "là", "và", "của", "là", "cần", "phải"}
CODE_RE = re.compile(r"\b[A-Z]{2,}[A-Z0-9]*\d{2,}\b", re.I)
NUMBER_RE = re.compile(r"(?<!\w)\d+(?:[.,]\d+)?\s*(?:%|credits?|t[ií]n\s*ch[iỉ]|tc\b|ngày|năm)?", re.I)
YEAR_RE = re.compile(r"\b(?:19|20)\d{2}\b")
DATE_RE = re.compile(r"\b(?:\d{4}[-/]\d{1,2}[-/]\d{1,2}|\d{1,2}[-/]\d{1,2}[-/]\d{4})\b")
POSITIVE_POLARITY_RE = re.compile(
    r"\b(?:require(?:s|d)?|must|is\s+required|bắt\s+buộc|bat\s+buoc|phải|cần)\b", re.I
)
NEGATIVE_POLARITY_RE = re.compile(
    r"\b(?:not\s+(?:require(?:d|s)?|mandatory|required)|không\s+(?:bắt\s+buộc|bat\s+buoc|cần)|khong\s+(?:bat\s+buoc|can))\b",
    re.I,
)


def _mixed_diacritic_words(phrase: str) -> str:
    """Canonical words or their ASCII spelling, without guessing other accents."""
    patterns = []
    for word in phrase.split():
        plain = ''.join(c for c in unicodedata.normalize('NFD', word.replace('đ', 'd'))
                        if not unicodedata.combining(c))
        variants = tuple(dict.fromkeys((word, plain)))
        patterns.append('(?:' + '|'.join(map(re.escape, variants)) + ')')
    return r'\s+'.join(patterns)


MINIMUM_QUALIFIER_RE = re.compile(
    r"\b(?:at\s+least|minimum|min\.?|" + _mixed_diacritic_words('tối thiểu') + '|' +
    _mixed_diacritic_words('ít nhất') + '|' +
    r"từ\s+\d+(?:[.,]\d+)?\s*%(?:\s+[^\W\d_]+){0,6}\s+trở\s+lên)\b", re.I
)
MAXIMUM_QUALIFIER_RE = re.compile(r"\b(?:at\s+most|maximum|max\.?|không\s+quá|khong\s+qua|no\s+more\s+than)\b", re.I)
EXACT_QUALIFIER_RE = re.compile(r"\b(?:exactly|precisely|chính\s+xác|đúng|dung)\b", re.I)
PAGE_LOCATOR_RE = re.compile(r'\b(?:page|trang)\s+(\d+)\b', re.I)
_LOCATION_ONLY_WORDS = frozenset(
    'requirement requirements rule rules information answer document source evidence '
    'it this that on in at located found appears see shown stated '
    'thông tin quy định yêu cầu tài liệu nguồn bằng chứng câu trả lời '
    'này đó ở tại trên nằm được nêu xem'.split())


def semester_spacing(value: str) -> str:
    """Canonicalize an explicit numeric label without changing source quotes."""
    return re.sub(r'\b(semester|học\s+kỳ|hoc\s+ky)\s*(\d{1,2})\b',r'\1 \2',value,flags=re.I)


def normalize_text(value: str) -> str:
    value = unicodedata.normalize("NFC", repair_mojibake(value)).casefold()
    value = semester_spacing(value)
    # Small, auditable academic-domain bilingual aliases. This is not a
    # generative synonym model; numeric/code fidelity remains exact.
    value = re.sub(r"\bcredits?\b", "tín chỉ", value)
    value = re.sub(r"\binternship\b", "thực tập", value)
    value = re.sub(r"\bprerequisite[s]?\b", "tiên quyết", value)
    # Metadata often uses machine-readable separators (for example
    # ``course_catalog``). Treat them like whitespace during grounding.
    value = re.sub(r"[_/\\-]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


_UNIVERSITY_ROLE_ALIASES = {
    "lecturer": ("lecturer", "university teaching", "giang vien"),
    "teaching_assistant": ("teaching assistant", "tro giang"),
    "researcher": ("researcher", "nghien cuu vien"),
}


def trim_unrequested_university_roles(text: str, question: str, answer: str) -> str:
    """Drop an adjacent university-job list item the user did not request.

    This only applies when a source-faithful claim explicitly enumerates known
    university roles in comma-separated clauses. The public answer and question
    determine requested roles; unknown clauses and unrecognized text are kept.
    """
    from .course_credits import folded

    def roles(value: str) -> set[str]:
        normalized = re.sub(r"[^\w\s]", " ", folded(value))
        return {role for role, aliases in _UNIVERSITY_ROLE_ALIASES.items()
                if any(re.search(r"(?<!\w)" + re.escape(folded(alias)) + r"(?!\w)", normalized)
                       for alias in aliases)}

    requested = roles(question)
    parts = re.split(r"\s*,\s*|\s+\band\b\s+|\s+\bor\b\s+", text, flags=re.I)
    if not requested or len(parts) < 2:
        return text
    detected = [roles(part) for part in parts]
    if sum(bool(value) for value in detected) < 2:
        return text
    if not any(found and not (found & requested) for found in detected):
        return text
    kept = [part for part, found in zip(parts, detected)
            if not found or found & requested]
    if not kept:
        return text
    joined = ", ".join(kept).rstrip(" ,;:")
    terminal = text.rstrip()[-1:]
    if terminal in {".", "!", "?"} and joined[-1:] not in {".", "!", "?"}:
        joined += terminal
    return joined


def _tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[\wÀ-ỹ]+", normalize_text(value)) if token not in STOPWORDS and len(token) > 1}


@dataclass(frozen=True)
class Claim:
    claim_id: str
    text: str
    claim_type: str = "fact"
    required_citations: int = 1
    citation_ids: tuple[str, ...] = ()
    status: str = "unsupported"
    support_score: float = 0.0
    evidence_ids: tuple[str, ...] = ()
    numeric_conflict: bool = False


def extract_claims(answer: str, supplied: Iterable[dict] | None = None) -> list[Claim]:
    """Prefer structured provider claims, otherwise split answer sentences."""
    if supplied:
        claims: list[Claim] = []
        for index, raw in enumerate(supplied, 1):
            if not isinstance(raw, dict) or not str(raw.get("text", "")).strip():
                continue
            claims.append(Claim(str(raw.get("claim_id", f"claim-{index}")), str(raw["text"]).strip(),
                                str(raw.get("type", "fact")), int(raw.get("required_citations", 1)),
                                tuple(str(item) for item in raw.get("citation_ids", raw.get("citation_chunk_ids", [])))))
        if claims:
            return claims
    sentences = [part.strip() for part in re.split(r"(?<=[.!?。！？])\s+|\n+", answer.strip()) if part.strip()]
    parts = []
    for sentence in sentences:
        # Split simple conjunctions into atomic claims. This prevents a valid
        # two-fact answer from being rejected merely because each fact is
        # supported by a different evidence span.
        parts.extend(part.strip() for part in re.split(r"\s*(?:;|；)\s*|\s+(?:and|và)\s+", sentence, flags=re.I) if part.strip())
    result = []
    for index, part in enumerate(parts, 1):
        normalized = normalize_text(part)
        claim_type = "numeric_fact" if NUMBER_RE.search(part) else "fact"
        if re.search(r"course\s+(?:code|name)|table\s+headers?", normalized, re.I):
            claim_type = "table_header"
        elif re.search(r"one\s+.*relation", normalized, re.I):
            claim_type = "count_fact"
        result.append(Claim(f"claim-{index}", part, claim_type))
    return result


def _exact_markers(text: str, *, include_numeric_quantities=False) -> set[str]:
    from .quantity_tokens import bound_spacing
    normalized = normalize_text(text)
    def quantity_marker(item):
        value=normalize_text(item)
        return re.sub(r'\s*(?:tc|t[ií]n\s*ch[iỉ])$',' tín chỉ',value)
    markers = (
        {f"code:{normalize_text(item)}" for item in CODE_RE.findall(text)}
        | {f"value:{quantity_marker(item)}" for item in NUMBER_RE.findall(bound_spacing(semester_spacing(text)))}
        | {f"year:{item}" for item in YEAR_RE.findall(text)}
        | {f"date:{normalize_text(item)}" for item in DATE_RE.findall(text)}
    )
    from .word_quantities import quantity_markers,spelled_quantity_markers
    typed=quantity_markers(text) if include_numeric_quantities else spelled_quantity_markers(text)
    markers |= {f'quantity:{value}:{unit}' for value,unit in typed}
    markers |= {'grade:' + match.casefold() for match in re.findall(
        r'\b(?:grade|điểm)\s+([ABCDF][+-]?)(?!\w)', text, re.I)}
    if NEGATIVE_POLARITY_RE.search(normalized):
        markers.add("polarity:negative")
    elif POSITIVE_POLARITY_RE.search(normalized):
        markers.add("polarity:positive")
    if MINIMUM_QUALIFIER_RE.search(normalized):
        markers.add("qualifier:minimum")
    if MAXIMUM_QUALIFIER_RE.search(normalized):
        markers.add("qualifier:maximum")
    if EXACT_QUALIFIER_RE.search(normalized):
        markers.add("qualifier:exact")
    return markers


def _markers_match(claim_markers: set[str], evidence_markers: set[str]) -> bool:
    """Terse evidence may imply a requirement, never an unprinted waiver."""
    required = set(claim_markers)
    claim_polarity = {item for item in claim_markers if item.startswith("polarity:")}
    evidence_polarity = {item for item in evidence_markers if item.startswith("polarity:")}
    if claim_polarity == {"polarity:positive"} and not evidence_polarity:
        required -= claim_polarity
    return required <= evidence_markers


def _metadata_markers(text: str) -> set[str]:
    """Metadata facts cannot supply an unprinted numeric rule's operator."""
    return {m for m in _exact_markers(text, include_numeric_quantities=True)
            if not m.startswith('qualifier:')}


def _requirement_clauses(value: str) -> list[str]:
    return [part.strip() for part in re.split(
        r'(?<=[.!?。！？])\s+|[;；\n]+|,(?!\d)|\s+(?:but|whereas|nhưng)\s+', value, flags=re.I)
        if part.strip()]


def _requirement_support_clauses(claim: str, evidence: str) -> list[str]:
    """Find local candidates before a modal word can affect another rule.

    This is a conservative lexical/marker check, not general entailment.
    Metadata and an unrelated clause cannot supply a waiver or its values.
    """
    modal_words = {'not', 'required', 'requires', 'require', 'mandatory', 'must',
                   'is', 'không', 'khong', 'cần', 'can', 'bắt', 'bat', 'buộc', 'buoc', 'phải'}
    tokens = _tokens(claim) - modal_words
    markers = {m for m in _exact_markers(claim) if not m.startswith('polarity:')}
    return [part for part in _requirement_clauses(evidence)
            if tokens and len(tokens & (_tokens(part) - modal_words)) / len(tokens) >= 0.55
            and markers <= _exact_markers(part, include_numeric_quantities=True)]


def _negative_requirements_bound(claim: str, evidence: Iterable[str]) -> bool:
    sources = tuple(evidence)
    return all(any(NEGATIVE_POLARITY_RE.search(normalize_text(part))
                   for source in sources for part in _requirement_support_clauses(clause, source))
               for clause in _requirement_clauses(claim)
               if NEGATIVE_POLARITY_RE.search(normalize_text(clause)))


def _literal_polarity(value: str) -> tuple[tuple[str, ...], int]:
    """A narrow literal contrast, not a general semantic entailment model."""
    value = normalize_text(value).replace('’', "'")
    for short, expanded in (("can't", 'can not'), ("won't", 'will not'), ("shan't", 'shall not')):
        value = re.sub(r'(?<!\w)' + re.escape(short) + r'(?!\w)', expanded, value)
    value = re.sub(r"\b([a-z]+)n't\b", r'\1 not', value)
    tokens = re.findall(r'[^\W_]+', value)
    negatives = {'not', 'never', 'không', 'chẳng', 'chưa'}
    return tuple(t for t in tokens if t not in negatives), sum(t in negatives for t in tokens) % 2


def _literal_negation_conflict(claim: str, evidence: str) -> bool:
    core, polarity = _literal_polarity(claim)
    if len(core) < 2:
        return False
    # Compare complete clauses; an unrelated negative sentence elsewhere in
    # the chunk must not reverse the assertion currently being verified.
    for sentence in re.split(r'(?<=[.!?。！？])\s+|\n+', evidence):
        other, opposite = _literal_polarity(sentence)
        if core == other and polarity != opposite:
            return True
    return False


def align_claims(claims: Iterable[Claim], registry: EvidenceRegistry, citation_map: dict[str, tuple[str, ...]],
                 *, question: str = '', original_registry: EvidenceRegistry | None = None) -> list[Claim]:
    aligned: list[Claim] = []
    for claim in claims:
        ids = tuple(citation_map.get(claim.claim_id, claim.citation_ids))
        evidence = [registry.get(item) for item in ids]
        evidence = [item for item in evidence if item is not None]
        missing_requested_evidence = bool(ids) and len(evidence) != len(set(ids))
        if not ids:
            # No provider mapping: search the registry and retain only the
            # evidence that actually supports this claim. Never attach every
            # retrieved citation to every claim by default.
            evidence = list(registry.values())
        if not evidence:
            aligned.append(claim)
            continue
        if claim.claim_type=='table_category':
            from .table_category import claim_support as category_support
            supported=bool(ids) and not missing_requested_evidence and all(
                item.content_type=='table' and original_registry is not None
                and (original:=original_registry.get(item.chunk_id)) is not None
                and category_support(claim.text,item.content,original.content,original.table_cell_lineage,question)
                for item in evidence)
            aligned.append(Claim(claim.claim_id,claim.text,claim.claim_type,claim.required_citations,
                ids,'supported' if supported else 'contradicted',1.0 if supported else 0.0,
                tuple(item.chunk_id for item in evidence),not supported))
            continue
        from .symbolic_relations import relations_bound,comparison_view,single_chain_conflict
        if (not relations_bound(claim.text,[item.content for item in evidence])
                or ids and any(single_chain_conflict(claim.text,item.content) for item in evidence)):
            aligned.append(Claim(claim.claim_id,claim.text,claim.claim_type,claim.required_citations,
                ids,'unsupported',0.0,tuple(item.chunk_id for item in evidence),True))
            continue
        from .year_cells import binding
        invalid_cell = False
        typed_cells = []
        for item in evidence:
            if item.content_type != 'table':
                continue
            original = original_registry.get(item.chunk_id) if original_registry is not None else item
            numeric = item.numeric_cell_policy == 'ruled-ocr-numeric-v1'
            visible = binding(claim.text, item.content, question, numeric_cells=numeric)
            full = binding(claim.text, original.content, question,
                           numeric_cells=numeric) if original is not None else None
            if visible is not None or full is not None:
                invalid_cell |= visible is None or full is None or not visible.supported or not full.supported
                if numeric and visible is not None and full is not None and visible.supported and full.supported:
                    typed_cells.append(item.chunk_id)
        if invalid_cell:
            aligned.append(Claim(claim.claim_id, claim.text, claim.claim_type, claim.required_citations,
                ids, 'contradicted', 0.0, tuple(item.chunk_id for item in evidence), True))
            continue
        if typed_cells and len(typed_cells) == len(evidence):
            # A literal scalar proof includes the original row, column and
            # explicit unit header. It can establish '%' printed in a header
            # even when the body cell contains only the numeric value.
            supported = not missing_requested_evidence
            aligned.append(Claim(claim.claim_id, claim.text, claim.claim_type, claim.required_citations,
                tuple(typed_cells), 'supported' if supported else 'unsupported',
                1.0 if supported else 0.0, tuple(typed_cells), False))
            continue
        from .grade_ranges import column_quote
        from .table_projection import claim_support as projection_support
        from .vertical_table_projection import claim_support as vertical_support
        projections=[]
        for item in evidence:
            original=original_registry.get(item.chunk_id) if original_registry is not None else item
            vertical=(vertical_support(claim.text,item.content,original.content,question,original.table_cell_lineage)
                      if item.content_type=='table' and original is not None else None)
            verdict=(vertical if vertical is not None else projection_support(claim.text,item.content,original.content if original is not None else '',question)
                     if item.content_type=='table' else None)
            projections.append(verdict)
        if any(verdict is not None for verdict in projections):
            supported=not missing_requested_evidence and all(v is True for v in projections)
            aligned.append(Claim(claim.claim_id,claim.text,claim.claim_type,claim.required_citations,
                ids,'supported' if supported else 'contradicted',1.0 if supported else 0.0,
                tuple(item.chunk_id for item in evidence),not supported))
            continue
        columns = [item.chunk_id for item in evidence if item.content_type=='table'
                   and column_quote(item.content,[claim.text],question) is not None
                   and (original_registry is None or (original_registry.get(item.chunk_id) is not None
                        and column_quote(original_registry.get(item.chunk_id).content,[claim.text],question) is not None))]
        if columns and len(columns)==len(evidence) and not missing_requested_evidence:
            # Exact interval/category cells in the same physical column prove
            # this relation; escaped line breaks in JSON are not missing values.
            aligned.append(Claim(claim.claim_id,claim.text,claim.claim_type,claim.required_citations,
                tuple(columns),'supported',1.0,tuple(columns),False))
            continue
        relation = prerequisite_claim_support(claim.text, evidence)
        if relation is None:
            relation = name_code_claim_support(claim.text, evidence)
        if relation is not None:
            correct, used_ids = relation
            supported = correct and not missing_requested_evidence
            aligned.append(Claim(claim.claim_id, claim.text, claim.claim_type, claim.required_citations,
                used_ids if supported else ids, 'supported' if supported else 'unsupported',
                1.0 if supported else 0.0, tuple(item.chunk_id for item in evidence), False))
            continue
        from .registration_totals import claim_support as registration_total_support
        annual = registration_total_support(claim.text,evidence,question)
        if annual is not None:
            correct,used_ids=annual
            supported=correct and not missing_requested_evidence
            aligned.append(Claim(claim.claim_id,claim.text,'calculation',claim.required_citations,
                used_ids if supported else ids,'supported' if supported else 'unsupported',
                1.0 if supported else 0.0,tuple(item.chunk_id for item in evidence),False))
            continue
        calculation = scoped_calculation_support(claim.text, evidence)
        scoped = calculation is not None
        if calculation is None:
            calculation = credit_difference_claim_support(claim.text, evidence)
        difference = calculation is not None
        if calculation is None:
            calculation = credit_sum_claim_support(claim.text, evidence)
        if calculation is not None:
            correct, used_ids = calculation
            supported = correct and not missing_requested_evidence
            aligned.append(Claim(claim.claim_id, claim.text, claim.claim_type,
                max(2, claim.required_citations) if difference or scoped else claim.required_citations,
                used_ids if supported else ids, 'supported' if supported else 'contradicted',
                1.0 if supported else 0.0, tuple(item.chunk_id for item in evidence), not supported))
            continue
        credit_proofs = [(item, course_credit_support(claim.text, item.content)) for item in evidence]
        typed_proofs = [(item, verdict) for item, verdict in credit_proofs if verdict is not None]
        if typed_proofs:
            supporting = [item for item, verdict in typed_proofs if verdict]
            conflict = any(not verdict for _item, verdict in typed_proofs)
            supported = bool(supporting) and not conflict and not missing_requested_evidence
            # A headed credit-column proof has a precise support set. Bare
            # numeric fragments must not become redundant published citations
            # for its unit. Conflicting headed rows cannot be silently pruned.
            aligned.append(Claim(claim.claim_id, claim.text, claim.claim_type, claim.required_citations,
                tuple(item.chunk_id for item in supporting) if supported else ids,
                'supported' if supported else 'contradicted', 1.0 if supported else 0.0,
                tuple(item.chunk_id for item in evidence), not supported))
            continue
        from .grade_clauses import assignment_support
        original_evidence=[original_registry.get(item.chunk_id) for item in evidence] if original_registry is not None else []
        original_evidence=[item for item in original_evidence if item is not None]
        assigned=assignment_support(claim.text,evidence,original_evidence=original_evidence)
        if assigned is not None:
            correct,used_ids=assigned
            supported=correct and not missing_requested_evidence
            aligned.append(Claim(claim.claim_id,claim.text,claim.claim_type,claim.required_citations,
                used_ids if supported else ids,'supported' if supported else 'unsupported',
                1.0 if supported else 0.0,tuple(item.chunk_id for item in evidence),False))
            continue
        from .word_quantities import word_quantities_bound
        if any(not word_quantities_bound(claim.text,item.content) for item in evidence):
            aligned.append(Claim(claim.claim_id,claim.text,claim.claim_type,claim.required_citations,
                ids,'unsupported',0.0,tuple(item.chunk_id for item in evidence),False))
            continue
        normalized_claim = normalize_text(claim.text)
        page_markers = {int(match[1]) for match in PAGE_LOCATOR_RE.finditer(normalized_claim)}
        # Physical coordinates prove a locator, not the assertion next to it.
        # Strip ONLY the locator span before checking the remaining factual
        # text; a second occurrence of that number is still a factual marker.
        fact_text = PAGE_LOCATOR_RE.sub(' ', normalized_claim) if page_markers else claim.text
        claim_tokens = _tokens(comparison_view(fact_text))
        markers = _exact_markers(comparison_view(fact_text))
        if not _negative_requirements_bound(fact_text, (item.content for item in evidence)):
            aligned.append(Claim(claim.claim_id, claim.text, claim.claim_type, claim.required_citations,
                ids, 'unsupported', 0.0, tuple(item.chunk_id for item in evidence), False))
            continue
        location_only = bool(page_markers and not markers
                             and claim_tokens <= _LOCATION_ONLY_WORDS)
        if any(_literal_negation_conflict(fact_text, item.content) for item in evidence):
            aligned.append(Claim(claim.claim_id, claim.text, claim.claim_type, claim.required_citations,
                ids, 'contradicted', 0.0, tuple(item.chunk_id for item in evidence), False))
            continue
        best = 0.0
        best_records = []
        contradicted = False
        numeric_mismatch = False
        for item in evidence:
            credit_verdict = course_credit_support(claim.text, item.content)
            if credit_verdict is not None:
                if credit_verdict:
                    best = 1.0
                    best_records = [item]
                else:
                    numeric_mismatch = True
                    contradicted = True
                # A number elsewhere in this table cannot override the exact
                # credit-column verdict for the asserted course code.
                continue
            # Citation metadata itself is valid support for page/source claims;
            # content-only matching would incorrectly reject answers such as
            # "the requirement is on page 1".
            if location_only and page_markers <= {item.page}:
                best = max(best, 1.0)
                best_records = [item]
                continue
            if page_markers and not all(item.page_range[0] <= p <= item.page_range[1] for p in page_markers):
                continue
            evidence_tokens = _tokens(" ".join((comparison_view(item.content), item.doc_id, item.source_name,
                                                  *item.heading_path, *item.metadata_tokens)))
            overlap = len(claim_tokens & evidence_tokens) / max(1, len(claim_tokens))
            evidence_markers = _exact_markers(comparison_view(item.content),include_numeric_quantities=True)
            metadata_text = normalize_text(" ".join(item.metadata_tokens))
            evidence_markers |= _metadata_markers(metadata_text)
            if any(marker.startswith('polarity:') for marker in markers):
                scoped = _requirement_support_clauses(fact_text, item.content)
                if scoped:
                    evidence_markers = {m for m in evidence_markers if not m.startswith('polarity:')}
                    evidence_markers |= {m for part in scoped for m in _exact_markers(part)
                                         if m.startswith('polarity:')}
            marker_ok = not markers or _markers_match(markers, evidence_markers)
            if markers and evidence_markers and not marker_ok and overlap >= 0.35:
                if claim.claim_type == "numeric_fact":
                    numeric_mismatch = True
                else:
                    contradicted = True
            candidate = overlap if marker_ok else 0.0
            # Metadata-backed claims (document version/type) are valid
            # evidence even when the value is not repeated in page text.
            if markers and marker_ok and any(marker in metadata_text for marker in markers):
                candidate = max(candidate, 1.0)
            if markers and marker_ok:
                # Exact course/code/number markers are stronger than lexical
                # overlap (e.g. "complete MATH101" vs "prerequisite: MATH101").
                candidate = max(candidate, 0.8)
            if claim.claim_type == "table_header" and "course_catalog" in metadata_text:
                candidate = max(candidate, 0.75)
            if claim.claim_type == "count_fact" and "relation" in normalize_text(claim.text):
                relation_rows = [line for line in item.content.splitlines() if len(CODE_RE.findall(line)) >= 2]
                if len(relation_rows) == 1 and "one" in normalize_text(claim.text):
                    candidate = max(candidate, 0.9)
            if candidate > best:
                best = candidate
                best_records = [item]
            elif candidate == best and candidate > 0:
                best_records.append(item)
        # A proposition can be split across multiple chunks.  Recombine
        # independently useful evidence before classifying the claim so a
        # multi-evidence claim is not incorrectly marked partial merely
        # because no single chunk contains every marker.
        if len(evidence) > 1:
            ranked_support = []
            for item in evidence:
                if page_markers and not all(item.page_range[0] <= p <= item.page_range[1] for p in page_markers):
                    continue
                item_tokens = _tokens(" ".join((item.content, item.doc_id, item.source_name,
                                                  *item.heading_path, *item.metadata_tokens)))
                overlap = len(claim_tokens & item_tokens) / max(1, len(claim_tokens))
                item_markers = _exact_markers(item.content,include_numeric_quantities=True) | _metadata_markers(" ".join(item.metadata_tokens))
                if overlap >= 0.2 or (markers & item_markers):
                    ranked_support.append((overlap, item))
            ranked_support.sort(key=lambda value: (-value[0], value[1].chunk_id))
            combined: list[EvidenceRecord] = []
            covered_tokens: set[str] = set()
            covered_markers: set[str] = set()
            for _overlap, item in ranked_support:
                item_tokens = _tokens(item.content)
                item_markers = _exact_markers(item.content,include_numeric_quantities=True) | _metadata_markers(" ".join(item.metadata_tokens))
                if (item_tokens - covered_tokens) or (item_markers & markers - covered_markers):
                    combined.append(item)
                    covered_tokens |= item_tokens
                    covered_markers |= item_markers
                if len(covered_tokens & claim_tokens) / max(1, len(claim_tokens)) >= 0.55 and markers <= covered_markers:
                    break
            token_coverage = len(covered_tokens & claim_tokens) / max(1, len(claim_tokens))
            marker_coverage = not markers or _markers_match(markers, covered_markers)
            if combined and token_coverage >= 0.55 and marker_coverage:
                best = max(best, min(1.0, token_coverage))
                best_records = combined
        if missing_requested_evidence:
            best = 0.0
            best_records = []
        if not ids:
            ids = tuple(item.chunk_id for item in best_records if best > 0)
        if best >= 0.55:
            status = "supported"
        elif best >= 0.25:
            status = "partial"
        elif contradicted:
            status = "contradicted"
        elif len(best_records) > 1 and best > 0 and claim_tokens:
            status = "ambiguous"
        else:
            status = "unsupported"
        # A single unrelated retrieved chunk must not turn a supported page or
        # version claim into a conflict. Numeric mismatch is safety-critical
        # only when no evidence actually supports the asserted value.
        numeric_conflict = numeric_mismatch and best < 0.55
        if (status == "supported" and best >= 0.999 and best_records
                and len(best_records) >= claim.required_citations):
            # Keep only chunks that actually prove this claim. Extra retrieved
            # context should not become an irrelevant public citation.
            ids = tuple(dict.fromkeys(item.chunk_id for item in best_records))
        aligned.append(Claim(claim.claim_id, claim.text, claim.claim_type, claim.required_citations, ids,
                             status, round(best, 6), tuple(item.chunk_id for item in evidence), numeric_conflict))
    return aligned
