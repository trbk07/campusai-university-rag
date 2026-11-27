"""Orchestrate validation, parsing, metadata detection, and persistence."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import replace
from pathlib import Path
from typing import Callable

from ..schemas import Document
from .chunker import CHUNKER_VERSION, _context_header, make_chunks
from .background.commit import atomic_text
from .docling_parser import TEXT_COVERAGE_VERSION, parse_pdf
from .metadata_detector import METADATA_VERSION, detect_metadata
from .ocr import OCRLimitExceeded, OCRUnavailable, ocr_pdf
from .table_extractor import TABLE_EXTRACTOR_VERSION, extract_tables, table_page_selection
from .validate import ValidationError, validate_pdf
from ..documents.registry import DocumentRegistry


ProgressCallback = Callable[[str, float], None]


def _merge_hybrid_page(native, recognized):
    """Retain exact native text; add OCR lines only outside its known geometry."""
    import fitz
    layout = recognized.get('lines')
    audit = recognized.get('image_audit')
    if audit is not None:
        if not all(any(row.get('outcome') in {'recognized', 'no_detected_text'}
                       and fitz.Rect(row['bbox']).irect == fitz.Rect(region).irect
                       for row in audit) for region in native['ocr_regions']):
            return None
    if not layout and audit is None:
        return None  # A native header alone is not successful body recognition.
    originals = native['hybrid_layout']
    boxes = [fitz.Rect(row['bbox']) + (-2, -2, 2, 2) for row in originals]
    additions = []
    for row in layout or []:
        rect = fitz.Rect(row['bbox'])
        if not rect.get_area() or not row['text'].strip():
            continue
        if any((rect & box).get_area() >= .98 * rect.get_area() for box in boxes):
            continue
        normalized = ' '.join(row['text'].casefold().split())
        if any(' '.join(previous['text'].casefold().split()) == normalized
               and (rect & fitz.Rect(previous['bbox'])).get_area() >= .8 * min(
                   rect.get_area(), fitz.Rect(previous['bbox']).get_area()) for previous in additions):
            continue
        additions.append(row)
    if audit is None and not all(any((fitz.Rect(row['bbox']) & fitz.Rect(region)).get_area() > 0
                   for row in additions) for region in native['ocr_regions']):
        return None
    # Preserve each extractor's reading order. Sorting all lines by y/x would
    # interleave the left and right columns of a scanned body.
    insertions, remaining = {}, list(additions)
    for region in native['ocr_regions']:
        area = fitz.Rect(region)
        group = [row for row in remaining if area.contains(fitz.Rect(row['bbox']).tl
                  + (fitz.Rect(row['bbox']).br - fitz.Rect(row['bbox']).tl) * .5)]
        if not group:
            continue
        remaining = [row for row in remaining if row not in group]
        envelope = fitz.Rect()
        for row in group:
            envelope |= fitz.Rect(row['bbox'])
        preceding, following = [], []
        for index, row in enumerate(originals):
            box = fitz.Rect(row['bbox'])
            overlap = max(0, min(box.x1, envelope.x1) - max(box.x0, envelope.x0))
            if overlap < .3 * min(box.width, envelope.width):
                continue
            if box.y1 <= envelope.y0:
                preceding.append((box.y1, index))
            elif box.y0 >= envelope.y1:
                following.append((box.y0, index))
        position = max(preceding)[1] + 1 if preceding else min(following)[1] if following else len(originals)
        insertions.setdefault(position, []).extend(group)
    insertions.setdefault(len(originals), []).extend(remaining)
    ordered = []
    for index in range(len(originals) + 1):
        ordered.extend(insertions.get(index, []))
        if index < len(originals):
            ordered.append(originals[index])
    styles = {id(row): style for row, style in zip(originals, native.get('lines_meta', []))}
    # A native overlay inside a raster table needs separate mixed-source review;
    # do not publish duplicate/partly-native OCR tables as independently read cells.
    recognized={**recognized,'ocr_tables':[table for table in recognized.get('ocr_tables',[])
        if not any((fitz.Rect(table['bbox']) & fitz.Rect(row['bbox'])).get_area()>0 for row in originals)]}
    return {**recognized, 'text': '\n'.join(row['text'].strip() for row in ordered),
            'lines_meta': [styles.get(id(row), {'text': row['text'], 'is_larger_font': False})
                           for row in ordered]}


def _sha256_file(path: Path) -> str:
    """Return the content hash used as the stable document identifier."""

    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _default_progress(_stage: str, _value: float) -> None:
    """Default callback used when the caller does not need progress updates."""


def _bounded_ocr(path, *, preserve_completed=False, **options):
    try:
        return ocr_pdf(path, **options)
    except OCRLimitExceeded as error:
        if preserve_completed and error.partial is not None and error.partial.pages:
            return error.partial
        raise


def _save_table(table, output_dir: Path) -> None:
    """Save a table when possible and always save its schema."""

    tables_dir = output_dir / "tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    try:
        import pandas as pd
    except ImportError:
        pd = None

    if pd is not None:
        dataframe = pd.DataFrame(table.rows, columns=table.headers)
        parquet_path = tables_dir / f"{table.table_id}.parquet"
        try:
            dataframe.to_parquet(parquet_path, index=False)
        except (ImportError, ValueError):
            # Parquet is optional; the JSON schema remains the durable output.
            pass

    schema_path = tables_dir / f"{table.table_id}.schema.json"
    schema_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(schema_path,
        json.dumps(table.schema, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _refresh_cached_metadata(document: Document, parsed_path: Path) -> Document | None:
    """Upgrade labels without repeating OCR or changing any source/table body.

    Only the known generated context line may be replaced. If its provenance,
    readable page set or size cannot be preserved, use normal ingestion instead.
    The caller still rebuilds indexes from the returned chunk content.
    """
    try:
        text = parsed_path.read_text(encoding='utf-8')
    except (OSError, UnicodeError):
        return None
    pages = [int(m[1]) for m in re.finditer(r'^## Page (\d+)\s*$', text, re.M)]
    expected = document.metadata.get('readable_pages')
    if expected is None:
        expected = list(range(1, document.page_count + 1)) if document.status == 'succeeded' else []
    if (not pages or pages != expected or any(type(p) is not int for p in expected)
            or len(set(pages)) != len(pages)):
        return None
    fresh = detect_metadata(text)
    chunks = []
    for chunk in document.chunks:
        first, separator, body = chunk.content.partition('\n')
        if (not separator or first != _context_header(chunk.metadata, chunk.heading_path,
                                                      chunk.page, chunk.page_range)):
            return None
        chunk_metadata={**chunk.metadata, **fresh}
        content = _context_header(chunk_metadata, chunk.heading_path, chunk.page, chunk.page_range) + separator + body
        if len(content) > 2400:
            # The source body already fitted the previous valid chunk. A longer
            # corrected organization name must not trigger another PDF/OCR pass
            # or truncate that body. Keep full labels in metadata and serialize
            # only coordinates in this generated, non-evidentiary preface.
            chunk_metadata['context_header_policy']='coordinates-only-v1'
            content=_context_header(chunk_metadata,chunk.heading_path,chunk.page,chunk.page_range)+separator+body
            if len(content)>2400:return None
        chunks.append(replace(chunk, content=content, metadata=chunk_metadata))
    return replace(document, metadata={**document.metadata, **fresh}, chunks=chunks)


def _rechunk_cached_source(document: Document, parsed_path: Path) -> Document | None:
    """Apply a chunk-only upgrade to complete cached text, never repeat OCR."""
    # Text-only caches do not retain the original per-page diagram geometry.
    # Rebuilding from them would silently erase course/semester relations.
    # Return to ordinary source ingestion so those proofs are reconstructed
    # from the PDF instead of guessed from an old chunk's page range.
    if any(chunk.metadata.get('diagram_semester_groups') for chunk in document.chunks):
        return None
    try:
        text=parsed_path.read_text(encoding='utf-8')
    except (OSError,UnicodeError):
        return None
    markers=list(re.finditer(r'^## Page (\d+)\s*$',text,re.M))
    expected=list(range(1,document.page_count+1))
    if (document.status!='succeeded' or document.metadata.get('source_hash')!=document.doc_id
            or [int(m[1]) for m in markers]!=expected
            or document.metadata.get('readable_pages',expected)!=expected
            or document.metadata.get('coverage_complete') is False):
        return None
    pages=[{'page':int(m[1]),'text':text[m.end():markers[i+1].start() if i+1<len(markers) else len(text)]}
           for i,m in enumerate(markers)]
    if any(not table.pages or any(page not in expected for page in table.pages)
           for table in document.tables):return None
    metadata={**document.metadata,'chunker_version':CHUNKER_VERSION,
              'rechunked_from':document.metadata.get('chunker_version')}
    diagnostics={}
    chunks=make_chunks(pages,document.doc_id,metadata,document.tables,diagnostics=diagnostics)
    metadata['chunk_diagnostics']=diagnostics
    return replace(document,metadata=metadata,chunks=chunks)


def ingest_document(
    path: str | Path,
    store_dir: str | Path = "data/store",
    max_mb: int = 50,
    max_pages: int = 218,
    progress: ProgressCallback | None = None,
    registry: DocumentRegistry | None = None,
    enable_ocr: bool = False,
    ocr_max_pages: int = 50,
    ocr_timeout_seconds: float = 120.0,
    ocr_backend: str = 'rapidocr',
    ocr_data_dir: str | Path | None = None,
    allow_partial: bool = False,
    preview_page_limit: int | None = None,
) -> Document:
    """Ingest one PDF and reuse its stored result on repeated uploads."""

    if type(allow_partial) is not bool:
        raise ValueError('partial ingestion flag must be boolean')
    if preview_page_limit is not None and (not allow_partial or type(preview_page_limit) is not int or preview_page_limit < 1):
        raise ValueError('preview requires partial ingestion and a positive page limit')
    pdf_path = Path(path)
    registry = registry or DocumentRegistry(Path(store_dir) / "registry.json")
    # Parsing below already reads every page. Deferring validation's text probe
    # avoids a complete second pass over the PDF on first ingestion.
    validation = validate_pdf(
        pdf_path,
        max_mb=max_mb,
        max_pages=max_pages,
        check_text=False,
    )
    document_id = _sha256_file(pdf_path)

    output_dir = Path(store_dir) / document_id
    metadata_path = output_dir / "meta.json"
    if (output_dir/'symbol-upgrade.json').exists():
        from .cached_symbols import recover_upgrade
        recover_upgrade(output_dir,document_id,atomic_text=atomic_text,table_writer=_save_table)
    resumed_pages = {}
    resumed_ocr = None
    resume_identity = {'source': document_id, 'coverage': TEXT_COVERAGE_VERSION,
        'tables': TABLE_EXTRACTOR_VERSION, 'chunker': CHUNKER_VERSION,
        'backend': ocr_backend, 'data_dir': str(Path(ocr_data_dir).resolve()) if ocr_data_dir else None}
    if ocr_backend == 'tesseract':
        from .tesseract_worker import RENDER_POLICY
        resume_identity['render_policy'] = RENDER_POLICY
    if allow_partial:
        from .ocr_numeric_tables import NUMERIC_TABLE_POLICY
        from .ocr_tables import OCR_TABLE_POLICY
        resume_identity.update(numeric=NUMERIC_TABLE_POLICY, course=OCR_TABLE_POLICY)
    if allow_partial and metadata_path.exists():
        try:
            previous = json.loads(metadata_path.read_text(encoding='utf-8'))
            raw = (output_dir/'ocr-pages.json').read_bytes()
            if previous['metadata'].get('ocr_resume_identity') == resume_identity and hashlib.sha256(raw).hexdigest() == previous['metadata'].get('ocr_pages_sha256'):
                saved = json.loads(raw)
                resumed_pages = {page['page']:page for page in saved['pages']}
                resumed_ocr = saved['ocr']
        except (OSError, ValueError, KeyError, TypeError):
            pass

    if metadata_path.exists():
        data = json.loads(metadata_path.read_text(encoding="utf-8"))
        document = Document.from_dict(data)
        parser_version = document.metadata.get("parser_version")
        cache_versions_current = (
            parser_version in {"pymupdf-text-v1", "rapidocr-onnx-v1", "tesseract-vie-eng-v1", "vietocr-vgg-seq2seq-v1"}
            and document.metadata.get("chunker_version") == CHUNKER_VERSION
            and document.metadata.get("table_extractor_version") == TABLE_EXTRACTOR_VERSION
            and document.metadata.get("text_coverage_version") == TEXT_COVERAGE_VERSION
        )
        chunk_only_upgrade = (
            document.status=='succeeded'
            and parser_version in {'pymupdf-text-v1','rapidocr-onnx-v1','tesseract-vie-eng-v1','vietocr-vgg-seq2seq-v1'}
            and document.metadata.get('chunker_version') in {
                'structure-v9-source-body-syntax', 'structure-v10-running-header-continuity',
                'structure-v11-literal-clock-rows','structure-v12-captioned-numeric-rows',
                'structure-v13-literal-section-ownership'}
            and document.metadata.get('table_extractor_version')==TABLE_EXTRACTOR_VERSION
            and document.metadata.get('text_coverage_version')==TEXT_COVERAGE_VERSION)
        cache_versions_current = cache_versions_current or chunk_only_upgrade
        cached_ocr = document.metadata.get('ocr')
        if (document.status == 'succeeded'
                and parser_version in {'rapidocr-onnx-v1', 'tesseract-vie-eng-v1', 'vietocr-vgg-seq2seq-v1'}
                and document.metadata.get('table_extractor_version') in {
                    'table-v4-physical-course-scope', 'table-v5-partial-numeric-grid', 'table-v6-leader-text-grid'}
                and document.metadata.get('chunker_version') == CHUNKER_VERSION
                and document.metadata.get('text_coverage_version') in {3, TEXT_COVERAGE_VERSION}
                and isinstance(cached_ocr, dict)
                and isinstance(cached_ocr.get('page_numbers'), list)
                and all(type(number) is int for number in cached_ocr['page_numbers'])
                and sorted(cached_ocr['page_numbers']) == list(range(1, document.page_count + 1))):
            # v5/v6/v7 only change native grids. Fully recognized pages
            # without visible native text cannot acquire such cells; preserve
            # completed OCR/chunks and record their actual previous producer.
            native_pages = parse_pdf(pdf_path)
            compatible = len(native_pages) == document.page_count and not any(
                str(page.get('text', '')).strip() or (page.get('untrusted_native_mapping')
                    and document.metadata.get('text_coverage_version') != TEXT_COVERAGE_VERSION)
                for page in native_pages)
            if compatible:
                document.metadata.setdefault('table_extractor_reused_from', document.metadata['table_extractor_version'])
                document.metadata['table_extractor_version'] = TABLE_EXTRACTOR_VERSION
                document.metadata['text_coverage_version'] = TEXT_COVERAGE_VERSION
                atomic_text(metadata_path, json.dumps(document.to_dict(), ensure_ascii=False, indent=2), encoding='utf-8')
                cache_versions_current = True
        if (document.metadata.get('text_coverage_version') in {2, 3}
                and parser_version in {'pymupdf-text-v1', 'rapidocr-onnx-v1', 'tesseract-vie-eng-v1', 'vietocr-vgg-seq2seq-v1'}
                and document.metadata.get('chunker_version') == CHUNKER_VERSION
                and document.metadata.get('table_extractor_version') == TABLE_EXTRACTOR_VERSION
                and not any(page.get('untrusted_native_mapping') or (
                    document.metadata.get('text_coverage_version') == 2
                    and page.get('ignored_invisible_spans')) for page in parse_pdf(pdf_path))):
            # Reuse unaffected v2/v3 content and chunks. A newly detected broken
            # font map requires fresh pixels even if older OCR covered an image.
            document.metadata['text_coverage_version'] = TEXT_COVERAGE_VERSION
            atomic_text(metadata_path, json.dumps(document.to_dict(), ensure_ascii=False, indent=2), encoding='utf-8')
            cache_versions_current = True
        if enable_ocr and cached_ocr and cached_ocr.get('backend', 'rapidocr') != ocr_backend:
            cache_versions_current = False
        # The progressive native-only first pass must also reject stale OCR;
        # otherwise its old full-coverage flag would stop the upgrade loop.
        if ocr_backend == 'tesseract' and cached_ocr:
            if (cached_ocr.get('model_identity') or {}).get('render_policy') != RENDER_POLICY:
                cache_versions_current = False
        if enable_ocr and ocr_backend=='vietocr' and cached_ocr:
            from .ocr_tables import OCR_TABLE_POLICY
            if document.metadata.get('ocr_table_policy')!=OCR_TABLE_POLICY:cache_versions_current=False
        if enable_ocr and ocr_backend in {'rapidocr','vietocr'} and cached_ocr:
            from .ocr_numeric_tables import NUMERIC_TABLE_POLICY
            if document.metadata.get('ocr_numeric_policy') != NUMERIC_TABLE_POLICY:
                cache_versions_current = False
        if cache_versions_current and chunk_only_upgrade:
            refreshed=_rechunk_cached_source(document,output_dir/'parsed.md')
            if refreshed is None:
                cache_versions_current=False
            else:
                document=refreshed
                atomic_text(metadata_path,json.dumps(document.to_dict(),ensure_ascii=False,indent=2),encoding='utf-8')
        if cache_versions_current and document.metadata.get('metadata_detector_version') != METADATA_VERSION:
            refreshed = _refresh_cached_metadata(document, output_dir / 'parsed.md')
            if refreshed is None:
                cache_versions_current = False
            else:
                document = refreshed
                atomic_text(metadata_path, json.dumps(document.to_dict(), ensure_ascii=False, indent=2), encoding='utf-8')
        if (cache_versions_current and enable_ocr and ocr_backend=='tesseract'
                and document.status=='succeeded' and cached_ocr and cached_ocr.get('backend')=='tesseract'):
            from .cached_symbols import upgrade_cached_symbols
            document=upgrade_cached_symbols(document,pdf_path,output_dir,reader=_bounded_ocr,
                max_pages=ocr_max_pages,timeout_seconds=ocr_timeout_seconds,data_dir=ocr_data_dir,
                atomic_text=atomic_text,table_writer=_save_table,progress=progress or _default_progress)
        if preview_page_limit is not None and cache_versions_current and document.chunks:
            # Never downgrade an existing useful snapshot to a small preview.
            document.cached = True
            registry.add(document)
            return document
        if allow_partial and document.status in {'partial', 'review_required'}:
            # Keep already recognized pages and the last published snapshot.
            # A later bounded OCR pass resumes; it must not erase useful work.
            pass
        elif enable_ocr and document.status == "review_required" and document.review_reason in {
            "ocr_required",
            "ocr_unavailable",
        }:
            # An earlier default ingestion may have persisted a fail-closed
            # scan review. Explicit OCR opt-in must be allowed to reprocess it.
            shutil.rmtree(output_dir, ignore_errors=True)
        elif cache_versions_current:
            document.cached = True
            registry.add(document)
            return document
        else:
            # A stable PDF hash does not imply that its parsed chunks remain
            # current after parser, chunker or table-extractor upgrades.
            shutil.rmtree(output_dir)

    output_dir.mkdir(parents=True, exist_ok=True)
    report_progress = progress or _default_progress
    report_progress("validating", 1.0)
    report_progress("parsing", 0.0)

    pages = parse_pdf(
        pdf_path,
        progress=lambda value: report_progress("parsing", value),
    )
    report_progress("parsing", 1.0)
    deferred_pages = []
    if preview_page_limit is not None:
        native = [page for page in pages if not page.get('requires_ocr') and str(page.get('text', '')).strip()]
        selected = (native or [page for page in pages if page.get('requires_ocr')] or pages)[:preview_page_limit]
        selected_numbers = {page['page'] for page in selected}
        deferred_pages = [page['page'] for page in pages if page['page'] not in selected_numbers]
        pages = selected
    ocr_info = None
    untrusted_pages = [int(page['page']) for page in pages if page.get('untrusted_native_mapping')]
    unread_pages = [int(page['page']) for page in pages if page.get('requires_ocr')]
    if not unread_pages and not any(str(page.get('text', '')).strip() for page in pages):
        unread_pages = [int(page['page']) for page in pages]
    review_reason, review_warning = 'ocr_required', None
    if resumed_pages:
        pages = [resumed_pages[page['page']] if page['page'] in unread_pages and page['page'] in resumed_pages else page
                 for page in pages]
        unread_pages = [number for number in unread_pages if number not in resumed_pages]
        ocr_info = resumed_ocr
    if unread_pages and enable_ocr:
        report_progress('ocr', 0.0)
        try:
            ocr_result = _bounded_ocr(pdf_path, preserve_completed=allow_partial, max_pages=ocr_max_pages,
                timeout_seconds=ocr_timeout_seconds, page_numbers=unread_pages[:ocr_max_pages] if allow_partial else unread_pages,
                progress=lambda completed,total:report_progress('ocr',completed/total),
                backend=ocr_backend, data_dir=ocr_data_dir,
                include_layout=any(page.get('hybrid_layout') for page in pages),
                hybrid_regions={page['page']: page['ocr_regions'] for page in pages if page.get('hybrid_layout')})
            recognized = {page['page']: page for page in ocr_result.pages
                          if page.get('page') in unread_pages and (str(page.get('text', '')).strip()
                              or page.get('image_audit'))}
            for page in pages:
                if page.get('hybrid_layout') and page['page'] in recognized:
                    merged = _merge_hybrid_page(page, recognized[page['page']])
                    if merged is None:
                        del recognized[page['page']]
                    else:
                        recognized[page['page']] = merged
            pages = [{**recognized[page['page']], 'lines_meta': recognized[page['page']].get('lines_meta', []), 'requires_ocr': False,
                      **({key:page[key] for key in ('ignored_invisible_spans','visible_characters','untrusted_native_mapping')
                         if key in page} if page.get('ignored_invisible_spans')
                            or page.get('untrusted_native_mapping') else {})}
                     if page['page'] in recognized else page for page in pages]
            ocr_info = {'engine': ocr_result.engine, 'average_confidence': ocr_result.average_confidence,
                'elapsed_seconds': ocr_result.elapsed_seconds, 'pages': len(recognized),
                'page_numbers': sorted(recognized), 'backend': ocr_backend,
                'model_identity': ocr_result.model_identity}
            if ocr_backend=='tesseract':
                from .ocr_symbols import SYMBOL_POLICY
                ocr_info['symbol_policy']=(SYMBOL_POLICY if not resumed_ocr or resumed_ocr.get('symbol_policy')==SYMBOL_POLICY else 'legacy-mixed')
            if allow_partial:
                resumed_pages.update({page['page']:page for page in pages
                    if page['page'] in recognized})
                ocr_info['page_numbers'] = sorted(resumed_pages)
                ocr_info['pages'] = len(resumed_pages)
                ocr_info['elapsed_seconds'] += (resumed_ocr or {}).get('elapsed_seconds', 0)
                ocr_info['average_confidence'] = round(sum(float(page.get('confidence', 0))
                    for page in resumed_pages.values()) / len(resumed_pages), 6)
            image_audits = [{'page': page['page'], 'regions': page['image_audit']}
                            for page in ocr_result.pages if page.get('image_audit')]
            previous_audits = (resumed_ocr or {}).get('image_audits', []) if allow_partial else []
            if image_audits or previous_audits:
                by_page = {audit['page']:audit for audit in [*previous_audits, *image_audits]}
                ocr_info['image_audits'] = [by_page[number] for number in sorted(by_page)]
            symbol_reviews = [{'page':page['page'],'review':page['symbol_review']}
                              for page in ocr_result.pages if page.get('symbol_review')]
            previous_symbols = (resumed_ocr or {}).get('symbol_reviews',[]) if allow_partial else []
            if symbol_reviews or previous_symbols:
                by_page = {audit['page']:audit for audit in [*previous_symbols,*symbol_reviews]}
                ocr_info['symbol_reviews'] = [by_page[number] for number in sorted(by_page)]
            relation_reviews = [{'page':page['page'],'review':page['relation_review']}
                                for page in ocr_result.pages if page.get('relation_review')]
            previous_relations = (resumed_ocr or {}).get('relation_reviews',[]) if allow_partial else []
            if relation_reviews or previous_relations:
                by_page = {audit['page']:audit for audit in [*previous_relations,*relation_reviews]}
                ocr_info['relation_reviews'] = [by_page[number] for number in sorted(by_page)]
            cell_reviews = [{'page':page['page'],'review':page['grade_cell_review']}
                            for page in ocr_result.pages if page.get('grade_cell_review')]
            previous_cells = (resumed_ocr or {}).get('grade_cell_reviews',[]) if allow_partial else []
            if cell_reviews or previous_cells:
                by_page = {audit['page']:audit for audit in [*previous_cells,*cell_reviews]}
                ocr_info['grade_cell_reviews'] = [by_page[number] for number in sorted(by_page)]
            unread_pages = [number for number in unread_pages if number not in recognized]
            report_progress('ocr', 1.0)
        except (OCRLimitExceeded, OCRUnavailable) as error:
            review_reason, review_warning = 'ocr_unavailable', str(error)
    if deferred_pages:
        unread_pages = sorted(set(unread_pages + deferred_pages))
        if set(unread_pages) == set(deferred_pages):
            review_reason = 'processing_pending'
    if unread_pages and (not allow_partial or not any(
            page['page'] not in unread_pages and str(page.get('text', '')).strip() for page in pages)):
        metadata = detect_metadata('')
        warnings = ['unread_pages', review_reason]
        if not any(str(page.get('text', '')).strip() for page in pages):
            warnings.append('no_extractable_text')
        if review_warning:
            warnings.append(review_warning)
        metadata.update({'source_name': pdf_path.name, 'source_hash': document_id,
            'parser_version': 'pymupdf-text-v1', 'chunker_version': CHUNKER_VERSION,
            'table_extractor_version': TABLE_EXTRACTOR_VERSION, 'text_coverage_version': TEXT_COVERAGE_VERSION,
            **({'untrusted_native_pages': untrusted_pages} if untrusted_pages else {}),
            'schema_version': 1, 'status': 'review_required', 'review_reason': review_reason,
            'warnings': warnings, 'unread_pages': unread_pages})
        if allow_partial:
            metadata.update(coverage_complete=False, readable_pages=[])
            if deferred_pages:
                metadata['deferred_pages'] = deferred_pages
        if ocr_info is not None:
            metadata['ocr'] = ocr_info
        document = Document(doc_id=document_id, source_path=str(pdf_path.resolve()),
            page_count=validation.pages, language=None, metadata=metadata, chunks=[], tables=[],
            status='review_required', review_reason=review_reason)
        atomic_text(metadata_path, json.dumps(document.to_dict(), ensure_ascii=False, indent=2), encoding='utf-8')
        registry.add(document)
        report_progress('review_required', 1.0)
        return document
    # Unknown/unfinished image pages cannot contribute even their native
    # headers to a partial answer. Physical page numbers remain unchanged.
    pages = [page for page in pages if page['page'] not in unread_pages]
    full_text = "\n\n".join(
        f"## Page {page['page']}\n{page['text']}" for page in pages
    )
    report_progress("detecting_metadata", 0.0)
    metadata = detect_metadata(full_text)
    metadata["source_name"] = pdf_path.name
    metadata["source_hash"] = document_id
    metadata["parser_version"] = "pymupdf-text-v1"
    metadata["chunker_version"] = CHUNKER_VERSION
    metadata["table_extractor_version"] = TABLE_EXTRACTOR_VERSION
    metadata["schema_version"] = 1
    metadata["text_coverage_version"] = TEXT_COVERAGE_VERSION
    if allow_partial:
        metadata.update(unread_pages=unread_pages,
            readable_pages=[page['page'] for page in pages],
            coverage_complete=not bool(unread_pages))
        if deferred_pages:
            metadata['deferred_pages'] = deferred_pages
        if unread_pages:
            metadata.update(status='partial', review_reason=review_reason)
        if resumed_pages:
            raw = json.dumps({'pages':list(resumed_pages.values()), 'ocr':ocr_info},
                             ensure_ascii=False, allow_nan=False)
            atomic_text(output_dir/'ocr-pages.json', raw, encoding='utf-8')
            metadata.update(ocr_resume_identity=resume_identity,
                ocr_pages_sha256=hashlib.sha256(raw.encode('utf-8')).hexdigest())
    if untrusted_pages:
        metadata['untrusted_native_pages'] = untrusted_pages
    if ocr_info is not None:
        metadata["ocr"] = ocr_info
        if ocr_backend=='tesseract':
            from .ocr_symbols import SYMBOL_POLICY
            if ocr_info.get('symbol_policy')==SYMBOL_POLICY:
                metadata.update(ocr_symbol_policy=SYMBOL_POLICY,
                    ocr_symbol_text_sha256=hashlib.sha256(full_text.encode('utf-8')).hexdigest())
        metadata["parser_version"] = ({'tesseract':'tesseract-vie-eng-v1',
            'vietocr':'vietocr-vgg-seq2seq-v1'}.get(ocr_backend,'rapidocr-onnx-v1'))
        metadata["warnings"] = ["ocr_used"]
        if ocr_backend=='vietocr':
            from .ocr_tables import OCR_TABLE_POLICY
            metadata['ocr_table_policy']=OCR_TABLE_POLICY
        if ocr_backend in {'rapidocr','vietocr'}:
            from .ocr_numeric_tables import NUMERIC_TABLE_POLICY
            metadata['ocr_numeric_policy']=NUMERIC_TABLE_POLICY
    report_progress("detecting_metadata", 1.0)
    report_progress("extracting_tables", 0.0)
    with table_page_selection(page['page'] for page in pages):
        tables = extract_tables(pages, document_id, pdf_path=pdf_path)
    for table in tables:
        table.schema.update(
            {
                "domain": metadata.get("domain", "general"),
                "document_type": metadata.get("document_type", "unknown"),
                "academic_years": metadata.get("academic_years", []),
                "years": metadata.get("years", []),
                "semesters": metadata.get("semesters", []),
                "language": metadata.get("language"),
                "units": metadata.get("units", []),
                "currency": metadata.get("currency"),
            }
        )
    report_progress("extracting_tables", 1.0)
    report_progress("chunking", 0.0)
    chunk_diagnostics: dict = {}
    chunks = make_chunks(pages, document_id, metadata, tables, diagnostics=chunk_diagnostics)
    metadata["chunk_diagnostics"] = chunk_diagnostics
    metadata["warnings"] = list(dict.fromkeys([*metadata.get("warnings", []), *validation.warnings]))
    report_progress("chunking", 1.0)

    document = Document(
        doc_id=document_id,
        source_path=str(pdf_path.resolve()),
        page_count=validation.pages,
        language=metadata.get("language"),
        metadata=metadata,
        chunks=chunks,
        tables=tables,
        status="partial" if unread_pages else "succeeded",
        review_reason=review_reason if unread_pages else None,
    )

    report_progress("persisting", 0.0)
    parsed_path = output_dir / "parsed.md"
    atomic_text(parsed_path,full_text, encoding="utf-8")

    for table in tables:
        _save_table(table, output_dir)

    atomic_text(metadata_path,
        json.dumps(document.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report_progress("persisting", 1.0)

    registry.add(document)

    report_progress("done", 1.0)
    return document


def delete_document(
    doc_id: str,
    *,
    store_dir: str | Path = "data/store",
    registry: DocumentRegistry | None = None,
) -> bool:
    """Delete every persisted artifact for a document idempotently.

    ``doc_id`` is a SHA-256 identifier, so accepting any other shape would make
    path construction needlessly risky. Index/cache backends can additionally
    remove their own records before or after this storage-level operation.
    """

    if not re.fullmatch(r"[0-9a-f]{64}", str(doc_id)):
        raise ValueError("doc_id phải là SHA-256 hex")
    root = Path(store_dir).resolve()
    registry = registry or DocumentRegistry(root / "registry.json")
    removed = registry.remove(doc_id)
    artifact_dir = (root / doc_id).resolve()
    try:
        artifact_dir.relative_to(root)
    except ValueError as error:
        raise ValueError("artifact path nằm ngoài store root") from error
    if artifact_dir.exists():
        shutil.rmtree(artifact_dir)
    return removed is not None or not artifact_dir.exists()


def delete_document_full(
    doc_id: str,
    *,
    store_dir: str | Path = "data/store",
    index_dir: str | Path | None = None,
    llm_cache=None,
    registry: DocumentRegistry | None = None,
) -> dict[str, bool]:
    """Delete storage artifacts and any per-document retrieval artifacts."""
    result = {"store": delete_document(doc_id, store_dir=store_dir, registry=registry)}
    if index_dir is not None:
        from ..retrieval.index_builder import remove_document_from_index

        result["index"] = remove_document_from_index(doc_id, index_dir)
    if llm_cache is not None:
        # LLM cache keys are provider/query hashes and intentionally contain no
        # doc_id, so there is no safe document-scoped purge operation.
        result["cache"] = bool(getattr(llm_cache, "purge_by_doc_id", lambda _doc_id: False)(doc_id))
    return result
