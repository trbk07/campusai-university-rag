"""Detect deterministic metadata from source labels and literal names."""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime

METADATA_VERSION = 'source-labelled-v6-wrapped-issuer'

_FIELD_LABELS = {
    'institution': r'institution|university|school|trường(?:[ \t]+đại[ \t]+học)?|đơn vị',
    'faculty': r'faculty|school|khoa|viện',
    'program': r'program|programme|chương trình(?: đào tạo)?|ngành|major',
    'course': r'course code|course|mã học phần|học phần',
    'course_code': r'course code|course|mã học phần|học phần',
    'version': r'version|revision|phiên bản|lần ban hành',
}


def _labelled_value(labels: str, text: str, value_pattern: str = r'[^\n,;]+', *, numeric=False) -> str | None:
    """Accept a complete field label, never a substring inside ordinary prose.

    A document containing several different labelled values has no single
    document-wide value. Form placeholders are not entities either.
    """
    pattern = (r'^[ \t]*(?i:' + labels + r')[ \t]*(?::|[ \t]+-[ \t]+)[ \t]*('
               + value_pattern + r')[ \t]*$')
    values = [' '.join(m[1].split()).strip(' -:;,.\t')
              for m in re.finditer(pattern, text, re.M)]
    values = [v for v in values if any(c.isalpha() for c in v)
              or numeric and any(c.isdigit() for c in v)]
    distinct = {v.casefold() for v in values}
    return values[0] if len(distinct) == 1 else None


def _institution_name(text: str) -> str | None:
    # OCR may join the school's left-hand header and the opposing civil motto
    # into one line. Only the complete dashed motto establishes this boundary;
    # a university legitimately named "Độc Lập" must keep its name intact.
    motto=(r'\b(?:độc|doc)[ \t]+(?:lập|lap)[ \t]*[-–—][ \t]*'
           r'(?:tự|tu)[ \t]+do[ \t]*[-–—][ \t]*(?:hạnh|hanh)[ \t]+(?:phúc|phuc)\b[^\r\n]*')
    text=re.sub(motto,lambda m:' '*len(m[0]),text,flags=re.I)
    text=re.sub(
        r'^[ \t]*(?:đơn vị(?: tính)?|don vi(?: tinh)?)[ \t]*:[ \t]*'
        r'(?:(?:nghìn|ngàn|triệu|tỷ|nghin|ngan|trieu|ty)[ \t]+)?'
        r'(?:đồng|dong|vnđ|vnd|usd|eur)(?:[ \t]*/[ \t]*[^\r\n]+)?[ \t]*$',
        lambda m:' '*len(m[0]),text,flags=re.I|re.M)
    labelled = _labelled_value(
        r'institution|university|school|trường(?:[ \t]+đại[ \t]+học)?|đơn vị', text)
    if labelled:
        return labelled
    from ..retrieval.institution_scope import wrapped_member_issuer
    handled,issuer=wrapped_member_issuer(text.splitlines())
    if handled:return issuer[1] if issuer is not None else None
    # Prefer a literal header name. Capitalized name words stop before a
    # lowercase prose predicate; no acronym-to-school dictionary is used.
    word = r'[A-ZÀ-ỸĐ][\wÀ-ỹ.-]*'
    prefix = (r'(?i:(?:trường|truong)[ \t]+(?:(?:đại|dai)[ \t]+(?:học|hoc)|[đd]h[A-ZĐ]*)'
              r'|(?:đại|dai)[ \t]+(?:học|hoc)|(?:học|hoc)[ \t]+(?:viện|vien))')
    pattern = r'(?<!\w)(' + prefix + r'(?:[ \t]+' + word + r'){1,14}(?:[ \t]+\d+(?!\w))?)'
    matches = list(re.finditer(pattern, text))
    headers = [m[1] for m in matches if not text[text.rfind('\n', 0, m.start())+1:m.start()].strip()]
    if headers:
        first=headers[0].strip();base=_fold(first)
        # Never reconstruct a wrapped location from prose or a filename. A
        # complete owner heading can supply its own literal longer name, but
        # competing extensions or names mentioned in prose cannot choose one.
        owners={}
        for match in matches:
            line_start=text.rfind('\n',0,match.start())+1
            line_end=text.find('\n',match.end())
            before=text[line_start:match.start()]
            after=text[match.end():line_end if line_end>=0 else len(text)]
            if (_fold(match[1]).startswith(base+' ') and _fold(before).strip()=='hieu truong'
                    and not after.strip(' \t\r.:;')):
                owners.setdefault(_fold(match[1]),match[1].strip())
        return next(iter(owners.values())) if len(owners)==1 else first
    if matches:
        return matches[0][1].strip()
    english = re.search(r'^([A-Z][\w.-]*(?:[ \t]+[A-Z][\w.-]*){0,6}[ \t]+'
                        r'(?:University|College|Institute))[ \t]*$', text, re.M)
    return english[1] if english else None


def _repair_mojibake(value: str) -> str:
    """Repair common UTF-8-as-Latin-1 display errors before matching."""
    if not any(marker in value for marker in ("Ãƒ", "Ã‚", "Ã¢", "Ã„", "Ã¡")):
        return value
    try:
        repaired = value.encode("latin1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return value
    return repaired if repaired.count("ï¿½") <= value.count("ï¿½") else value


def _fold(value: str) -> str:
    value = _repair_mojibake(value)
    normalized = unicodedata.normalize("NFKD", value.casefold())
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    return normalized.replace("đ", "d").replace("Ä‘", "d")


def _evidence_for(text: str, value: object, field: str) -> tuple[str | None, int | None]:
    """Return a short source excerpt and physical page for a detected value."""

    if value is None:
        return None, None
    if field in _FIELD_LABELS:
        pattern=r'^[ \t]*(?i:'+_FIELD_LABELS[field]+r')[ \t]*(?::|[ \t]+-[ \t]+)[ \t]*([^\n,;]+)[ \t]*$'
        normalized=lambda s:' '.join(unicodedata.normalize('NFC',str(s)).casefold().split()).strip(' -:;,.\t')
        for labelled in re.finditer(pattern,text,re.M):
            if normalized(labelled[1])==normalized(value):
                markers=list(re.finditer(r'(?:^|\n)##\s*Page\s+(\d+)\b',text[:labelled.start()]))
                return labelled[0].strip(),int(markers[-1][1]) if markers else 1
    candidates = [str(value)]
    if field in {"academic_year", "semester"}:
        candidates = [str(value)]
    if field == "document_type":
        candidates = [
            {"regulation": "quy chế", "curriculum": "chương trình đào tạo",
             "syllabus": "đề cương", "handbook": "sổ tay",
             "course_catalog": "danh mục học phần", "academic_notice": "thông báo"}.get(str(value), str(value))
        ]
    match = None
    for candidate in candidates:
        match = re.search(re.escape(candidate), text, re.IGNORECASE)
        if match:
            break
    if match is None:
        # Inferred language has no single label; retain a bounded source sample.
        first_line = next((line for line in re.finditer(r'(?m)^[ \t]*\S[^\r\n]*$',text)
                           if not re.match(r'[ \t]*##\s*Page\s+\d+\b',line[0])),None)
        if first_line is None:
            return None, None
        match_start,match_end=first_line.start(),min(first_line.end(),first_line.start()+160)
        snippet=text[match_start:match_end].strip()
    else:
        match_start, match_end = match.start(), match.end()
        snippet = text[max(0, match_start - 80) : min(len(text), match_end + 80)].strip()
    page_markers = list(re.finditer(r"(?:^|\n)##\s*Page\s+(\d+)\b", text[:match_start]))
    source_page = int(page_markers[-1].group(1)) if page_markers else (1 if text.strip() else None)
    return snippet, source_page


def _iso_date(value: str | None) -> str | None:
    if not value:
        return None
    match = re.search(
        r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b|\b(\d{4})[/-](\d{1,2})[/-](\d{1,2})\b",
        value,
    )
    if not match:
        month_names = {
            "january": 1, "jan": 1, "february": 2, "feb": 2,
            "march": 3, "mar": 3, "april": 4, "apr": 4,
            "may": 5, "june": 6, "jun": 6, "july": 7, "jul": 7,
            "august": 8, "aug": 8, "september": 9, "sep": 9,
            "october": 10, "oct": 10, "november": 11, "nov": 11,
            "december": 12, "dec": 12,
        }
        named = re.search(r"\b(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\b", value)
        vietnamese = re.search(r"\bngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})\s+năm\s+(\d{4})\b", value, re.IGNORECASE)
        if vietnamese:
            try:
                return datetime.strptime(
                    f"{vietnamese.group(1)}/{vietnamese.group(2)}/{vietnamese.group(3)}", "%d/%m/%Y"
                ).date().isoformat()
            except ValueError:
                return None
        if not named or named.group(2).casefold() not in month_names:
            return None
        try:
            return datetime(
                int(named.group(3)), month_names[named.group(2).casefold()], int(named.group(1))
            ).date().isoformat()
        except ValueError:
            return None
    try:
        if match.group(1):
            return datetime.strptime(
                f"{match.group(1)}/{match.group(2)}/{match.group(3)}", "%d/%m/%Y"
            ).date().isoformat()
        return datetime.strptime(
            f"{match.group(4)}-{match.group(5)}-{match.group(6)}", "%Y-%m-%d"
        ).date().isoformat()
    except ValueError:
        return None


def _temporal_date_fields(text: str) -> dict:
    """Bind labelled dates to their own clause; never borrow a nearby year.

    Partial dates retain precision in the optional temporal block. Existing ISO
    fields remain None unless a full physical calendar date is supported.
    """
    fields = {}
    for field, label in (
        ('issue_date', r'issue date|issued(?: on)?|ngày ban hành|ban hành ngày'),
        ('effective_date', r'effective date|effective from|ngày hiệu lực|có hiệu lực(?: kể)? từ'),
    ):
        candidates = []
        for match in re.finditer(r'(?P<label>' + label + r')\s*[:\-]?\s*(?P<value>[^\n;]+)', text, re.I):
            line_start = text.rfind('\n', 0, match.start()) + 1
            prefix = _fold(text[line_start:match.start()])
            if re.search(r'\b(?:khong|chua|du kien|not|another document|van ban khac)\b', prefix):
                continue
            raw = match['value']
            full = _iso_date(raw)
            value, precision = full, 'day' if full else None
            if not full:
                partial = re.search(r'(?:tháng\s+|\b)(\d{1,2})\s*(?:/|năm\s+)(\d{4})\b', raw, re.I)
                year = re.search(r'\b(?:năm\s+)?((?:19|20|21)\d{2})\b', raw, re.I)
                # Malformed full dates do not get downgraded to a valid month.
                malformed = re.search(r'\d{1,2}[/-]\d{1,2}[/-]\d{4}|\d{4}[/-]\d{1,2}[/-]\d{1,2}|ngày\s+\d+\s+tháng\s+\d+\s+năm\s+\d{4}|\b\d{1,2}\s+[A-Za-z]+\s+\d{4}', raw, re.I)
                if not malformed and partial and 1 <= int(partial[1]) <= 12:
                    value, precision = f'{partial[2]}-{int(partial[1]):02d}', 'month'
                elif not malformed and year and not re.search(r'\d[/-]\d', raw):
                    value, precision = year[1], 'year'
            if value:
                markers = list(re.finditer(r'(?:^|\n)##\s*Page\s+(\d+)\b', text[:match.start()]))
                candidates.append(dict(value=value, precision=precision, quote=match[0],
                    source_page=int(markers[-1][1]) if markers else 1))
        distinct = {(c['value'], c['precision']) for c in candidates}
        fields[field] = candidates[0] if len(distinct) == 1 else None
    # Explicit "effective on signing" may refer to the proven issue clause.
    same_day = re.search(r'(?:có hiệu lực kể từ ngày ký|effective (?:on|from) (?:the )?(?:date of )?signing)', text, re.I)
    if not fields['effective_date'] and same_day and fields['issue_date']:
        issue = fields['issue_date']
        fields['effective_date'] = dict(issue, quote=issue['quote'] + '\n' + same_day[0],
            basis='explicit_same_day_as_issue')
    return fields


def _extract_entities(text: str, years: list[int]) -> dict[str, object]:
    """Extract labelled entities; absent evidence is deliberately ``None``."""
    institution = _institution_name(text)
    program = _labelled_value(r'program|programme|chương trình(?: đào tạo)?|ngành|major', text)
    # A law reference, catalog row or incidental code does not identify the
    # whole document as a syllabus for that course. Require its own label and
    # at least one digit, rather than case-insensitively accepting body words.
    course = _labelled_value(r'course code|course|mã học phần|học phần', text,
                            r'[A-Za-zĐđ][A-Za-z0-9._-]*\d[A-Za-z0-9._-]*')
    version = _labelled_value(r'version|revision|phiên bản|lần ban hành', text, numeric=True)
    dates = _temporal_date_fields(text)
    effective_date = dates['effective_date']['value'] if dates['effective_date'] and dates['effective_date']['precision'] == 'day' else None
    issue_date = dates['issue_date']['value'] if dates['issue_date'] and dates['issue_date']['precision'] == 'day' else None
    faculty = _labelled_value(r'faculty|school|khoa|viện', text)
    course_code = course
    return {
        "institution": institution,
        "faculty": faculty,
        "program": program,
        "course": course,
        "course_code": course_code,
        "version": version,
        "effective_date": effective_date,
        "issue_date": issue_date,
        "academic_year": years[0] if len(years) == 1 else None,
    }


def detect_metadata(text: str) -> dict:
    """Infer academic metadata without asking an LLM to guess properties."""
    low = _fold(text)
    years = sorted({int(x) for x in re.findall(r"(?<!\d)(?:19|20)\d{2}(?!\d)", text)})
    vi_words = re.findall(
        r"\b(?:quy|che|dinh|chuong|trinh|hoc|phan|sinh|vien|ky|tin|chi|phi|dieu|kien|dang|ky|mon|nganh|dao|tao)\b",
        low,
    )
    en_words = re.findall(
        r"\b(?:regulation|policy|curriculum|course|student|semester|prerequisite|credit|tuition|academic|enrollment|syllabus|handbook)\b",
        low,
    )
    language = "vi" if len(vi_words) > len(en_words) else "en"
    language_confidence = min(0.99, 0.55 + 0.08 * abs(len(vi_words) - len(en_words)))
    academic_patterns = {
        "regulation": r"\b(quy che|quy dinh|regulation|policy)\b",
        "curriculum": r"\b(chuong trinh dao tao|curriculum|study plan)\b",
        "syllabus": r"\b(de cuong|syllabus|course outline)\b",
        "handbook": r"\b(cam nang|handbook|student guide)\b",
        "course_catalog": r"\b(danh muc hoc phan|course catalog|course catalogue)\b",
        "academic_notice": r"\b(thong bao|announcement|academic notice)\b",
    }
    scores: dict[str, int] = {}
    document_type_evidence: list[str] = []
    for candidate, pattern in academic_patterns.items():
        count = len(re.findall(pattern, low))
        if count:
            scores[candidate] = count
            document_type_evidence.append(candidate)
    document_type = (
        max(scores, key=lambda item: (scores[item], -list(academic_patterns).index(item)))
        if scores
        else "unknown"
    )
    semesters = sorted(
        {
            value
            for value in (
                re.findall(r"\b(?:hk|hoc ky|semester|term)\s*([123])\b", low)
                + re.findall(r"\b(fall|spring|summer|autumn)\b", low)
            )
        }
    )
    semesters.extend(
        str(index)
        for index, roman in enumerate(("i", "ii", "iii"), start=1)
        if re.search(rf"\b(?:hoc ky|semester)\s+{roman}\b", low)
    )
    semesters = sorted(set(semesters))
    academic_years = sorted(
        set(
            years
            + [
                int(start)
                for start in re.findall(r"\b((?:19|20)\d{2})\s*[-/]\s*(?:19|20)?\d{2}\b", text)
            ]
        )
    )
    units: list[str] = []
    unit_evidence: list[str] = []
    if re.search(r"\b(tin chi|credit|credits)\b", low):
        units.append("credit")
        unit_evidence.append("credit/tin chi")
    if re.search(r"\b(trieu|million)\b", low):
        units.append("million")
        unit_evidence.append("million/trieu")
    if re.search(r"\b(ty|billion)\b", low):
        units.append("billion")
        unit_evidence.append("billion/ty")
    currency = None
    currency_evidence: list[str] = []
    if re.search(r"(?:₫|đ|vnd|dong)", low):
        currency, currency_evidence = "VND", ["VND/dong"]
    elif re.search(r"(?:\$|usd|us dollars?)", low):
        currency, currency_evidence = "USD", ["USD/$"]
    is_academic = document_type != "unknown" or bool(semesters) or bool(
        re.search(r"\b(quy che|quy dinh|chuong trinh|hoc phan|sinh vien|hoc ky|regulation|curriculum|course|student|semester|prerequisite|tuition)\b", low)
    )
    entities = _extract_entities(text, academic_years)
    academic_metadata = {
        "institution": entities["institution"],
        "faculty": entities["faculty"],
        "program": entities["program"],
        "course": entities["course"],
        "course_code": entities["course_code"],
        "academic_year": entities["academic_year"],
        "academic_years": academic_years,
        "version": entities["version"],
        "effective_date": entities["effective_date"],
        "issue_date": entities["issue_date"],
    }
    document_type_confidence = min(0.99, 0.55 + 0.12 * max(scores.values(), default=0)) if document_type != "unknown" else 0.0
    field_values = {
        "institution": entities["institution"],
        "faculty": entities["faculty"],
        "program": entities["program"],
        "course": entities["course"],
        "course_code": entities["course_code"],
        "document_type": document_type if document_type != "unknown" else None,
        "academic_year": entities["academic_year"],
        "semester": semesters[0] if len(semesters) == 1 else None,
        "version": entities["version"],
        "effective_date": entities["effective_date"],
        "issue_date": entities["issue_date"],
        "language": language,
    }
    metadata_evidence = {}
    for field, value in field_values.items():
        field_evidence, source_page = _evidence_for(text, value, field)
        confidence = 0.0 if value is None else (
            document_type_confidence if field == "document_type" else
            language_confidence if field == "language" else 0.9
        )
        metadata_evidence[field] = {
            "value": value,
            "confidence": round(float(confidence), 4),
            "evidence": field_evidence,
            "source_page": source_page,
        }
    temporal_dates = _temporal_date_fields(text)
    temporal_block = {"schema_version": 1, "dates": temporal_dates}
    cohorts = re.finditer(r'(?:áp dụng|applies).{0,90}?(?:từ\s+khóa(?:\s+tuyển\s+sinh)?(?:\s+năm)?|(?:các\s+)?khóa\s+tuyển\s+sinh\s+từ\s+năm|from\s+(?:cohorts?|intakes?)|(?:intake\s+)?cohorts?\s+from)\s*(?:QH[-\s]*)?((?:19|20|21)\d{2})', text, re.I | re.S)
    cohort = next((match for match in cohorts if not re.search(
        r'\b(?:khong|chua|not|never)\s+(?:(?:duoc|con)\s+)?$',
        _fold(text[max(0,match.start()-40):match.start()])) and not re.search(
        r'\b(?:vi du|gia su|example|illustration)\b',
        _fold(text[max(0,match.start()-120):match.start()]))), None)
    academic_period = re.search(r'(?:năm học|academic year)\s*[:\-]?\s*((?:19|20|21)\d{2})\s*[-–/]\s*((?:19|20|21)\d{2})', text, re.I)
    for field, match, value in [
        ('cohort_start', cohort, int(cohort[1]) if cohort else None),
        ('academic_period', academic_period, f'{academic_period[1]}-{academic_period[2]}' if academic_period else None),
    ]:
        if match:
            markers = list(re.finditer(r'(?:^|\n)##\s*Page\s+(\d+)\b', text[:match.start()]))
            temporal_block[field] = dict(value=value, quote=match[0], source_page=int(markers[-1][1]) if markers else 1)
    for field, entry in temporal_dates.items():
        if entry and entry['precision'] == 'day':
            metadata_evidence[field]['evidence'] = entry['quote']
            metadata_evidence[field]['source_page'] = entry['source_page']
    return {
        "metadata_detector_version": METADATA_VERSION,
        "temporal": temporal_block,
        "domain": "academic" if is_academic else "general",
        "language": language,
        "language_confidence": language_confidence,
        "document_type": document_type,
        "document_type_confidence": document_type_confidence,
        "document_type_source_page": metadata_evidence["document_type"]["source_page"],
        "academic_years": academic_years,
        "years": years,
        "semesters": semesters,
        "units": sorted(set(units)),
        "units_evidence": unit_evidence,
        "currency": currency,
        "currency_evidence": currency_evidence,
        "institution": entities["institution"],
        "faculty": entities["faculty"],
        "program": entities["program"],
        "course": entities["course"],
        "course_code": entities["course_code"],
        "version": entities["version"],
        "effective_date": entities["effective_date"],
        "issue_date": entities["issue_date"],
        "metadata_evidence": metadata_evidence,
        **{f"{field}_confidence": item["confidence"] for field, item in metadata_evidence.items()},
        **{f"{field}_evidence": item["evidence"] for field, item in metadata_evidence.items()},
        **{f"{field}_source_page": item["source_page"] for field, item in metadata_evidence.items()},
        # Keep this field as the list of matched type labels; the generic
        # field evidence above is the bounded source snippet.
        "document_type_evidence": document_type_evidence,
        "academic_metadata": academic_metadata,
    }
