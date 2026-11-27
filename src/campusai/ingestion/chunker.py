"""Create structure-aware, page-grounded text and table chunks."""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

from ..schemas import Chunk
from .table_rows import indexed_numeric_row, numeric_table_lines

CHUNKER_VERSION = "structure-v16-duration-values"
_MAX_CHARS = 2400
_OVERLAP_CHARS = 240
_NUMBERED_HEADING = re.compile(r"^(?:\d+(?:\.\d+){0,4}|[IVXLC]+)[.)]?\s+\S+")
_DURATION_VALUE = re.compile(r'^\d+(?:[.,]\d+)?\s+(?:năm|nam|tháng|thang|tuần|tuan|ngày|ngay|years?|months?|weeks?|days?)\b[^\n:;.!?]{0,100}$',re.I)
_SENTENCE_SPLIT = re.compile(r"\n{2,}|(?<=[.!?])\s+(?=[A-ZÀ-ỸĐ])")
_ARTICLE_HEADING = re.compile(r"^(?:điều|article|chương|chapter|mục|section)\s+[\w.-]+(?:\s*[:.-].*)?$", re.IGNORECASE)
_CLOCK = r'(?:[01]?\d|2[0-3]):[0-5]\d'
_CLOCK_ROW = re.compile(
    r'^(?:(?:[^\W\d_][\w.]*|§)\s+){0,3}(?:\d{1,3}\s+)?'
    + _CLOCK + r'\s*[-–—~]\s*' + _CLOCK + r'(?:\s+.*)?$')


def _clock_row_lines(lines: list[str]) -> set[int]:
    """Keep literal clock-range rows together, without reconstructing cells.

    An isolated bare-number note is body only when immediately between two
    clock rows. Explicit article or punctuated section headings never qualify.
    Neither missing session labels nor corrupt row numbers are filled in.
    """
    rows = {i for i, line in enumerate(lines)
            if len(line.split()) <= 12 and _CLOCK_ROW.fullmatch(line)}
    bridges = {i for i in range(1, len(lines)-1)
               if i-1 in rows and i+1 in rows
               and re.fullmatch(r'\d{1,3}\s+[^\W\d_][\w ]{0,48}', lines[i])
               and len(lines[i].split()) <= 5}
    return rows | bridges


class HeadingPath(list[str]):
    """Heading path with compatibility-aware membership.

    Stored values remain lossless (including numbering), while membership checks
    also accept the human-readable title without a numeric/article prefix. This
    keeps old callers useful without weakening the persisted provenance value.
    """

    @staticmethod
    def _title(value: str) -> str:
        value = re.sub(
            r"^(?:(?:\d+(?:\.\d+){0,4}|[IVXLC]+)[.)]?\s+)",
            "",
            value.strip(),
            flags=re.IGNORECASE,
        )
        return re.sub(r"\s+", " ", value).casefold()

    def __contains__(self, value: object) -> bool:
        if super().__contains__(value):
            return True
        if not isinstance(value, str):
            return False
        wanted = self._title(value)
        return any(self._title(item) == wanted for item in self)


def _context_header(metadata: dict, headings: list[str], page: int, page_range: tuple[int, int] | None = None) -> str:
    """Inject searchable academic context without requiring a new framework."""
    if metadata.get('context_header_policy')=='coordinates-only-v1':
        start,end=page_range or (page,page)
        return f'[Page: {start}]' if start==end else f'[Page: {start}-{end}]'
    parts = []
    document_type = metadata.get("document_type")
    if document_type and document_type != "unknown":
        parts.append(f"Document type: {document_type}")
    years = metadata.get("academic_years") or metadata.get("years") or []
    if years:
        parts.append("Academic years: " + ", ".join(str(year) for year in years))
    semesters = metadata.get("semesters") or []
    if semesters:
        parts.append("Semester: " + ", ".join(str(value) for value in semesters))
    if metadata.get("institution"):
        parts.append(f"Institution: {metadata['institution']}")
    if metadata.get("program"):
        parts.append(f"Program: {metadata['program']}")
    if headings:
        parts.append("Section: " + " > ".join(headings))
    start, end = page_range or (page, page)
    parts.append(f"Page: {start}" if start == end else f"Pages: {start}-{end}")
    return "[" + " | ".join(parts) + "]"


def _looks_like_heading(line: str, layout: dict[str, Any] | None = None) -> tuple[bool, int, str]:
    """Recognize headings commonly emitted by PDF text extraction."""
    stripped = line.strip()
    if not stripped:
        return False, 0, ""
    if indexed_numeric_row(stripped):
        return False, 0, ""
    if stripped.startswith("#"):
        level = len(stripped) - len(stripped.lstrip("#"))
        return True, max(1, min(level, 6)), stripped.lstrip("#").strip()
    # Numeric arrays and simple variable assignments are body data, even
    # when PDF layout marks them bold/large. Splitting on such a row can
    # detach a console result from the example that defines its meaning.
    if (not any(char.isalpha() for char in stripped)
            or re.fullmatch(r'[A-Za-z]\s*(?:=|<=|>=|<|>|≤|≥)\s*[-+]?\d+(?:[.,]\d+)?', stripped)):
        return False, 0, ''
    # A short uppercase course identifier is a table/body value, not evidence
    # of a section boundary. Keep spaced codes and dotted namespaces intact.
    if re.fullmatch(r'(?:(?:[A-Z]{2,5})\.)?[A-Z]{2,5}\s*\d{3,5}[A-Z]?',stripped,re.I):
        return False,0,''
    if (re.fullmatch(r'[^\W\d_]\w*(?:[./_-]\w+)+',stripped)
            and any(char.isdigit() for char in stripped)):
        return False,0,''
    if _DURATION_VALUE.fullmatch(stripped):return False,0,''
    # A standalone credit quantity belongs to the preceding label, even when
    # bold or printed in a larger font. Treating it as a numbered heading
    # attaches that value to the next curriculum block instead.
    if re.fullmatch(r'\d+(?:[.,]\d+)?(?:/\d+(?:[.,]\d+)?)?\s*'
                    r'(?:credits?|tín\s+chỉ|tin\s+chi|ects|tc)[.!]?',
                    unicodedata.normalize('NFC', stripped), re.I):
        return False,0,''
    legal=re.fullmatch(r'(?:điều|article|chương|chapter|mục|section)\s+'
        r'(?:\d+[a-z]?|[ivxlc]+)[.:]\s+(?P<title>\S.*)',stripped,re.I)
    if legal:
        # Contents leaders point to a section; they do not establish it here.
        if re.search(r'\.{3,}|…',legal['title']):return False,0,''
        title=legal['title']
        structured=(title[0].isupper() and len(stripped)<=240 and len(stripped.split())<=40
            and not stripped.endswith((';',',','?','!'))
            and not re.search(r'\.\s+\S',title))
        if structured:
            if layout is not None and not (layout.get('is_larger_font') or layout.get('bold')):
                return False,0,''
            return True,1,stripped
    numbered_or_article = bool(_ARTICLE_HEADING.match(stripped) or _NUMBERED_HEADING.match(stripped))
    ends_with_sentence_punct = stripped.endswith((".", ";", ",", "?", "!")) and not stripped.endswith("...")
    if numbered_or_article:
        if layout is not None:
            if not ((layout.get("is_larger_font") or layout.get("bold")) and len(stripped.split()) <= 12):
                return False, 0, ""
        elif len(stripped.split()) > 12 or ends_with_sentence_punct:
            return False, 0, ""
        prefix = re.match(r"^(\d+(?:\.\d+)*|[IVXLC]+|(?:điều|article|chương|chapter|mục|section))", stripped, re.IGNORECASE)
        depth = prefix.group(1).count(".") + 1 if prefix and prefix.group(1)[0].isdigit() else 1
        return True, min(depth, 6), stripped
    words = stripped.split()
    letters = [char for char in stripped if char.isalpha()]
    upper_ratio = sum(char.isupper() for char in letters) / max(1, len(letters))
    # Uppercase titles are reliable when short and not sentence-like.  A
    # minimum length avoids classifying navigation labels as sections.
    if (len(words) <= 12 and len(stripped) >= 4 and upper_ratio >= 0.82
            and stripped.casefold() not in {"home", "menu", "next", "previous", "contents", "index"}
            and not stripped.endswith((".", ";", ","))):
        return True, 1, stripped
    return False, 0, ""


def _numbered_list_run_lines(lines: list[str]) -> set[int]:
    """Return lines belonging to consecutive numeric list runs.

    A consecutive run is stronger evidence of a list item than the surface
    ``1.`` prefix is evidence of a heading.  The caller keeps article-style
    headings (``Article 1``/``Điều 1``) separate because those are structural
    headings rather than list items.
    """
    run_indexes: set[int] = set()
    sequence: list[tuple[int, int]] = []

    def flush() -> None:
        if len(sequence) >= 2:
            run_indexes.update(index for index, _number in sequence)
        sequence.clear()

    for index, line in enumerate(lines):
        match = re.match(r"^(\d+)[.)]\s+\S", line.strip())
        if not match:
            flush()
            continue
        number = int(match.group(1))
        if sequence and number == sequence[-1][1] + 1:
            sequence.append((index, number))
        else:
            flush()
            sequence.append((index, number))
    flush()
    return run_indexes


def _text_sections(text: str) -> list[tuple[str, list[str]]]:
    """Backwards-compatible helper for callers that provide one text page."""
    sections, _diagnostics = _sectionize([{"page": 1, "text": text}])
    return [(content, headings) for content, headings, _start, _end in sections]


def _sectionize(pages: list[dict[str, Any]], *, page_spans=None) -> tuple[list[tuple[str, list[str], int, int]], dict[str, Any]]:
    sections: list[tuple[str, list[str], int, int]] = []
    heading_path: list[str] = []
    buffer: list[str] = []
    buffer_pages: list[int] = []
    empty_pages: list[int] = []
    heading_warnings: list[str] = []

    def flush() -> None:
        if not buffer:
            return
        content = "\n".join(buffer).strip()
        if content:
            sections.append((content, list(heading_path), min(buffer_pages), max(buffer_pages)))
            if page_spans is not None:
                # Offsets refer to whitespace-normalized section text, while
                # each span retains its original physical source page.
                spans = []
                offset = 0
                for line, number in zip(buffer, buffer_pages):
                    size = len(' '.join(line.split()))
                    if size:
                        spans.append((offset, offset + size, number))
                        offset += size + 1
                page_spans.append(spans)
        buffer.clear()
        buffer_pages.clear()

    normalized_pages: list[tuple[int, list[str], list[dict[str, Any] | None]]] = []
    for page in pages:
        page_number = int(page["page"])
        lines = [line.strip() for line in str(page.get("text", "")).splitlines() if line.strip()]
        raw_meta = page.get("lines_meta")
        metas = list(raw_meta) if isinstance(raw_meta, list) and len(raw_meta) == len(lines) else [None] * len(lines)
        normalized_pages.append((page_number, lines, metas))

    # A repeated running header is page furniture, not a new section. Keep
    # its literal text and page provenance, but do not let it replace the
    # article/programme heading governing a continuation on the next page.
    # Require the same leading position on at least three pages and broad
    # document coverage. The first occurrence still establishes the title.
    header_pages: dict[tuple[int, str], set[int]] = {}
    for number, lines, metas in normalized_pages:
        for position, line in enumerate(lines[:2]):
            if _looks_like_heading(line, metas[position])[0]:
                header_pages.setdefault((position, line), set()).add(number)
    minimum = max(3, (len(normalized_pages) + 1) // 2)
    running_headers = {key for key, numbers in header_pages.items() if len(numbers) >= minimum}
    first_headers = {key: min(header_pages[key]) for key in running_headers}

    # PDF text extraction can split a short heading over two visual lines or a
    # page boundary. Join only an obvious numbered heading fragment followed by
    # a title-like continuation; ordinary prose remains untouched.
    for index, (_page_number, lines, metas) in enumerate(normalized_pages):
        next_lines = normalized_pages[index + 1][1] if index + 1 < len(normalized_pages) else []
        next_metas = normalized_pages[index + 1][2] if index + 1 < len(normalized_pages) else []
        position = 0
        numeric_table_indexes=numeric_table_lines(lines)
        while position + 1 < len(lines):
            first, continuation = lines[position], lines[position + 1]
            numbered = re.match(r"^(?:\d+(?:\.\d+){0,4}|[IVXLC]+)[.)]?\s+\S+$", first)
            continuation_is_title = continuation.isupper() or (
                len(continuation.split()) <= 2 and not continuation.endswith((".", ";", ","))
            )
            if (numbered and position not in numeric_table_indexes and position+1 not in numeric_table_indexes
                    and not _DURATION_VALUE.fullmatch(first)
                    and not _NUMBERED_HEADING.match(continuation) and not _ARTICLE_HEADING.match(continuation)
                    and not _CLOCK_ROW.fullmatch(first) and len(first.split()) <= 5
                    and len(continuation.split()) <= 8 and continuation_is_title):
                lines[position:position + 2] = [f"{first} {continuation}"]
                merged = [metas[position], metas[position + 1]]
                metas[position:position + 2] = [None if all(item is None for item in merged) else {
                    "is_larger_font": any(bool(item and item.get("is_larger_font")) for item in merged),
                    "bold": any(bool(item and item.get("bold")) for item in merged),
                }]
                numeric_table_indexes=numeric_table_lines(lines)
            else:
                position += 1
        while lines:
            first = lines[-1]
            is_heading, _level, _heading = _looks_like_heading(first)
            numbered = re.match(r"^(?:\d+(?:\.\d+){0,4}|[IVXLC]+)[.)]?\s+\S+$", first)
            if not (is_heading and numbered and len(first.split()) <= 5) or len(lines)-1 in numeric_table_indexes:
                break
            continuation = next_lines[0] if next_lines else ""
            if not continuation or len(continuation.split()) > 8:
                break
            if _NUMBERED_HEADING.match(continuation) or _ARTICLE_HEADING.match(continuation):break
            continuation_is_title = continuation.isupper() or (
                len(continuation.split()) <= 2 and not continuation.endswith((".", ";", ","))
            )
            if continuation_is_title:
                lines[-1] = f"{first} {continuation}".strip()
                if next_lines and continuation == next_lines[0]:
                    next_lines.pop(0)
                    next_metas.pop(0)
                break
            # No continuation was consumed. Repeating the same last heading
            # forever prevents ingestion from reaching its cancellation checkpoint.
            break

    for page_number, lines, metas in normalized_pages:
        if not lines:
            empty_pages.append(page_number)
            continue
        list_run_indexes = _numbered_list_run_lines(lines)
        clock_row_indexes = _clock_row_lines(lines)
        numeric_table_indexes=numeric_table_lines(lines)
        for line_index, line in enumerate(lines):
            is_heading, level, heading = _looks_like_heading(line, metas[line_index])
            if line_index in clock_row_indexes or line_index in numeric_table_indexes:
                is_heading = False
            header_key = (line_index, line)
            if (header_key in running_headers
                    and page_number != first_headers[header_key]):
                flush()  # Keep the new page's furniture out of the prior page's citation.
                is_heading = False
            if (is_heading and line_index in list_run_indexes
                    and not _ARTICLE_HEADING.match(line.strip())):
                is_heading = False
            if is_heading:
                flush()
                # A numbered clause inside a legal article is subordinate to
                # that article. Cached text has no font hints; treating its
                # short clause title as another level-one article loses the
                # actual governing parent even when the grid is aligned.
                if re.match(r'^\d+(?:\.\d+)*[.)]?\s+',heading):
                    parents=[i for i,title in enumerate(heading_path)
                             if re.match(r'^(?:điều|article)\s+\d+',title,re.I)]
                    if parents:level=parents[-1]+1+level
                if level > len(heading_path) + 1:
                    heading_warnings.append(f"heading_level_jump:p{page_number}:{heading}")
                heading_path[:] = heading_path[: max(0, level - 1)]
                heading_path.append(heading)
                # Preserve the title in the next section for retrieval and
                # citation while keeping it out of the preceding section.
                buffer.extend([heading])
                buffer_pages.append(page_number)
            else:
                buffer.append(line)
                buffer_pages.append(page_number)
    flush()
    return sections, {
        "empty_pages": empty_pages,
        "heading_warnings": heading_warnings,
        "section_count": len(sections),
    }


def _split_with_overlap(content: str, max_chars: int = _MAX_CHARS, overlap_chars: int = _OVERLAP_CHARS) -> list[str]:
    """Split long content with deterministic overlap and hard size bounds."""
    max_chars = max(1, int(max_chars))
    overlap_chars = max(0, min(int(overlap_chars), max_chars // 4))
    if len(content) <= max_chars:
        return [content]
    paragraphs = [part.strip() for part in _SENTENCE_SPLIT.split(content) if part.strip()]
    if not paragraphs:
        paragraphs = [content]
    pieces: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if len(paragraph) > max_chars:
            if current:
                pieces.append(current)
                current = ""
            start = 0
            step = max(1, max_chars - overlap_chars)
            while start < len(paragraph):
                pieces.append(paragraph[start : start + max_chars])
                start += step
            continue
        candidate = f"{current}\n\n{paragraph}".strip()
        if current and len(candidate) > max_chars:
            pieces.append(current)
            overlap = current[-overlap_chars:] if overlap_chars else ""
            current = (overlap + "\n\n" + paragraph).strip()
            if len(current) > max_chars:
                current = current[-max_chars:]
        else:
            current = candidate
    if current:
        pieces.append(current)
    return pieces


def _table_row_batches(headers: list[str], rows: list[list[str]], budget: int) -> list[list[list[str]]]:
    """Pack complete table rows into bounded payloads without changing values."""
    batches: list[list[list[str]]] = []
    current: list[list[str]] = []
    scope_marker = None
    closed_scope = False
    for row in rows:
        cells = [cell for cell in row if isinstance(cell, str) and cell.strip()]
        marker = len(cells) == 1 and re.fullmatch(r'semester\s*\d+', cells[0], re.I)
        if closed_scope and not marker and current:
            batches.append(current)
            current = []
        closed_scope = False
        if marker:
            scope_marker = row
        elif any(re.match(r'^semester(?:\s|\d|$)', cell, re.I) for cell in cells):
            scope_marker = None
        candidate = current + [row]
        encoded = json.dumps({"headers": headers, "rows": candidate}, ensure_ascii=False)
        if current and len(encoded) > budget:
            batches.append(current)
            current = [row]
            if scope_marker is not None and scope_marker is not row:
                scoped = [scope_marker, row]
                if len(json.dumps({"headers": headers, "rows": scoped}, ensure_ascii=False)) <= budget:
                    # Repeat only an actual original marker as context; never
                    # invent a section or duplicate a course/credit row.
                    current = scoped
        else:
            current = candidate
        if scope_marker is not None and any(re.fullmatch(r'credits?\s*per\s+semester', cell, re.I)
                                            for cell in cells):
            scope_marker = None
            closed_scope = True
    if current or not batches:
        batches.append(current)
    return batches


def _truncate_table_payload_safely(
    headers: list[str], rows: list[list[str]], max_chars: int
) -> str:
    """Return a bounded, valid JSON representation of a table payload.

    A row is never cut in the middle of serialized JSON.  If one cell is
    larger than the complete chunk budget, its value is shortened and the
    payload records that fact for downstream consumers.
    """
    original_columns = len(headers)
    columns = list(range(original_columns))
    selected_rows = [list(row) for row in rows[:1]]
    marker = {"truncated": True, "original_columns": original_columns}

    def encode(values: list[list[str]], indexes: list[int]) -> str:
        payload = {
            "headers": [headers[i] for i in indexes],
            "rows": [[row[i] if i < len(row) else "" for i in indexes] for row in values],
            **marker,
        }
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

    # Prefer preserving the complete first row and remove display columns.
    while len(columns) > 1 and len(encode(selected_rows, columns)) > max_chars:
        columns.pop()
    if len(encode(selected_rows, columns)) <= max_chars:
        return encode(selected_rows, columns)

    # The first cell may itself be huge. Binary-search its safe prefix.
    row = selected_rows[0] if selected_rows else [""]
    if not row:
        row = [""]
        selected_rows = [row]
    columns = [0]
    value = str(row[0])
    low, high, best = 0, len(value), ""
    while low <= high:
        middle = (low + high) // 2
        row[0] = value[:middle] + ("…" if middle < len(value) else "")
        if len(encode(selected_rows, columns)) <= max_chars:
            best = row[0]
            low = middle + 1
        else:
            high = middle - 1
    row[0] = best
    result = encode(selected_rows, columns)
    # This only occurs when the fixed JSON envelope itself is too large.
    return result[:max_chars] if len(result) > max_chars else result


def _diagram_scopes_for_piece(pages, start_page, end_page, piece):
    """Bind geometry-derived semester scopes only to chunks containing that group."""
    normalized = unicodedata.normalize('NFKD', str(piece).casefold().replace('đ', 'd'))
    compact = " ".join(''.join(c for c in normalized if not unicodedata.combining(c)).split())
    attached = []
    for source_page in pages:
        page_number = int(source_page.get('page', 0))
        if not start_page <= page_number <= end_page:
            continue
        scopes = source_page.get('diagram_semester_groups')
        if not isinstance(scopes, list):
            continue
        for scope in scopes:
            if (not isinstance(scope, dict) or type(scope.get('semester')) is not int
                    or type(scope.get('selection_need')) is not int
                    or type(scope.get('selection_total')) is not int):
                continue
            codes = scope.get('course_codes')
            if (not isinstance(codes, list) or not codes
                    or any(not isinstance(code, str) or not re.fullmatch(r'[A-Z]{2,5}\d{3,10}', code, re.I)
                           for code in codes)):
                continue
            heading = re.search(rf'(?<!\w)(?:chon|choose)\s*{scope["selection_need"]}\s*/\s*'
                                rf'{scope["selection_total"]}\s*(?:tin\s*chi|tc|credits?)\b', compact)
            if heading and all(re.search(rf'(?<![a-z0-9]){re.escape(code.casefold())}(?![a-z0-9])', compact)
                               for code in codes):
                attached.append({key: scope[key] for key in (
                    'semester', 'selection_need', 'selection_total', 'course_codes',
                    'bbox', 'semester_label_bbox') if key in scope})
    return attached


def _table_section_headings(table,sections):
    """Use one literal grid witness, never the first overlapping page section.

    Repeated/unalignable tables on a multi-section page keep an unknown parent.
    No values, cells or section names are reconstructed.
    """
    first=table.pages[0]
    candidates=[(content,list(headings)) for content,headings,start,end in sections if start<=first<=end]
    compact=lambda text:' '.join(unicodedata.normalize('NFC',str(text)).split())
    grid=compact(' '.join([*table.headers,*(cell for row in table.rows for cell in row)]))
    matched=[headings for content,headings in candidates if grid and grid in compact(content)]
    if len(matched)==1:return matched[0]
    if matched:return []
    paths={tuple(headings) for _content,headings in candidates}
    return list(next(iter(paths))) if len(paths)==1 else []


def make_chunks(pages, doc_id, metadata, tables=None, diagnostics: dict[str, Any] | None = None):
    """Build text/table units and return diagnostics for acceptance reports."""
    chunks: list[Chunk] = []
    pages = list(pages)
    section_spans = []
    sections, report = _sectionize(pages, page_spans=section_spans)
    for section_index, (content, headings, start_page, end_page) in enumerate(sections, start=1):
        page_range = (start_page, end_page)
        # The context header is part of the persisted chunk and therefore part
        # of the hard size invariant. Reserve its budget before splitting body.
        provisional_header = _context_header(metadata, headings, start_page, page_range)
        # A later piece can begin on a page with more digits than the section
        # start (e.g. 4-16 becomes 10-11). Reserve that coordinate growth too.
        coordinate_growth = max(0, len(str(end_page)) - len(str(start_page)))
        body_budget = max(1, _MAX_CHARS - len(provisional_header) - 2 - coordinate_growth)
        pieces = _split_with_overlap(content, body_budget)
        normalized_content = ' '.join(content.split())
        previous_start = -1
        for position, piece in enumerate(pieces, start=1):
            normalized_piece = ' '.join(piece.split())
            offset = normalized_content.find(normalized_piece, previous_start + 1)
            # Splitting changes whitespace and adds source overlap, not words.
            # If alignment cannot be proved, retain the conservative section
            # range rather than inventing a more precise locator.
            piece_range = page_range
            if offset >= 0 and normalized_piece:
                end = offset + len(normalized_piece)
                owners = [number for low, high, number in section_spans[section_index - 1]
                          if low < end and high > offset]
                if owners:
                    piece_range = (min(owners), max(owners))
                    previous_start = offset
            page = piece_range[0]
            chunk_id = f"{doc_id}_p{page}_s{section_index}_c{position}"
            contextual_content = f"{_context_header(metadata, headings, page, piece_range)}\n\n{piece}"
            chunk_metadata = {
                **metadata,
                "doc_id": doc_id,
                "page": page,
                "page_range": list(piece_range),
                "content_type": "text",
                "heading_path": HeadingPath(headings),
                "section_index": section_index,
                "citation": {
                    "chunk_id": chunk_id,
                    "doc_id": doc_id,
                    "page": page,
                    "page_range": list(piece_range),
                    "content_type": "text",
                },
            }
            diagram_scopes = _diagram_scopes_for_piece(pages, *piece_range, piece)
            if diagram_scopes:
                chunk_metadata['diagram_semester_groups'] = diagram_scopes
            chunks.append(Chunk(chunk_id, doc_id, page, contextual_content, "text", HeadingPath(headings), chunk_metadata, piece_range))

    for table in tables or []:
        first_page = table.pages[0]
        page_range = (min(table.pages), max(table.pages))
        table_headings = _table_section_headings(table,sections)
        table_header = _context_header(metadata, table_headings, first_page, page_range)
        # Keep a human-readable header line in addition to the lossless JSON
        # payload. JSON escapes embedded newlines, which makes multi-line PDF
        # headers hard to search and impossible for strict provenance checks
        # to verify by plain substring matching.
        readable_headers = " | ".join(str(header) for header in table.headers if str(header).strip())
        table_header_line = f"Table headers: {readable_headers}" if readable_headers else "Table headers:"
        table_scope = str(table.schema.get("section") or "").strip()
        table_scope_line = (f"Table scope: {table_scope}"
                            if table_scope and table.schema.get("section_provenance") == "explicit_pdf_marker"
                            else "")
        table_prefix = "\n".join(part for part in
            (table_header, table_scope_line, table_header_line) if part)
        table_budget = max(1, _MAX_CHARS - len(table_prefix) - 3)
        batches = _table_row_batches(table.headers, table.rows, table_budget)
        row_indices = {id(row): index for index, row in enumerate(table.rows)}
        for part, rows in enumerate(batches, start=1):
            table_chunk_id = table.table_id if len(batches) == 1 else f"{table.table_id}_part{part}"
            payload = json.dumps({"headers": table.headers, "rows": rows}, ensure_ascii=False)
            content = f"{table_prefix}\n\n{payload}"
            if len(content) > _MAX_CHARS:
                report.setdefault("oversized_table_cells", []).append(table_chunk_id)
                payload_budget = max(1, _MAX_CHARS - len(table_prefix) - 3)
                payload = _truncate_table_payload_safely(table.headers, rows, payload_budget)
                content = f"{table_prefix}\n\n{payload}"
            chunk_metadata = {
                **metadata,
                "doc_id": doc_id,
                "page": first_page,
                "page_range": list(page_range),
                "pages": table.pages,
                "content_type": "table",
                "table_id": table.table_id,
                "table_part": part,
                "heading_path": HeadingPath(table_headings),
                "table_scope": table_scope if table_scope_line else None,
                "table_scope_provenance": ("explicit_pdf_marker" if table_scope_line else None),
                "table_row_indices": [row_indices[id(row)] for row in rows],
                **({'numeric_cell_policy': table.schema['parser']}
                   if table.schema.get('parser') == 'ruled-ocr-numeric-v1' else {}),
                **({"table_header_source": table.schema['header_source']}
                   if table.schema.get('header_source') else {}),
                "citation": {
                    "chunk_id": table_chunk_id,
                    "doc_id": doc_id,
                    "page": first_page,
                    "page_range": list(page_range),
                    "content_type": "table",
                    "table_id": table.table_id,
                },
            }
            from ..table_cells import owners
            lineage=table.schema.get('table_cell_lineage')
            if (len(batches)==1 and json.loads(payload)==dict(headers=table.headers,rows=table.rows)
                    and owners(dict(headers=table.headers,rows=table.rows),lineage) is not None):
                chunk_metadata['table_cell_lineage']=lineage
            chunks.append(Chunk(table_chunk_id, doc_id, first_page, content, "table", HeadingPath(table_headings), chunk_metadata, page_range))
    report["chunks_over_limit"] = [chunk.chunk_id for chunk in chunks if len(chunk.content) > _MAX_CHARS]
    report["chunk_count"] = len(chunks)
    if diagnostics is not None:
        diagnostics.update(report)
    return chunks
